import difflib
import json
import math
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
from html import escape

from flask import (Flask, Response, abort, jsonify, redirect, render_template,
                   request, send_from_directory, url_for)

import db
import scraper
from vocab import AUTOMATION, INVEST, INVEST_ORDER, TYPES

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
PAGE_SIZE = 24
ROOT = os.path.dirname(os.path.abspath(__file__))

ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".pdf",
               ".txt", ".md", ".csv", ".json", ".doc", ".docx", ".xls",
               ".xlsx", ".zip"}
TAG_COLORS = ["#7aa2f7", "#7bc98f", "#e0b25e", "#c792ea", "#f07178", "#5ec8d8", "#e8c07d"]

SORTS = {
    "new": "i.created_at DESC, i.id DESC",
    "old": "i.created_at ASC, i.id ASC",
    "title": "i.title COLLATE NOCASE ASC",
    "invest": "CASE i.investment " + " ".join(
        f"WHEN '{k}' THEN {n}" for n, k in enumerate(INVEST_ORDER)) + " ELSE 99 END ASC, i.id DESC",
}


@app.route("/health")
def health():
    return Response("ok", mimetype="text/plain")


@app.context_processor
def inject_nav():
    conn = db.get_db()
    nav_labels = conn.execute("SELECT * FROM labels ORDER BY name COLLATE NOCASE").fetchall()
    nav_tags = conn.execute(
        "SELECT t.id, t.name, t.color, COUNT(it.idea_id) c FROM tags t "
        "LEFT JOIN idea_tags it ON it.tag_id = t.id GROUP BY t.id "
        "ORDER BY c DESC, t.name COLLATE NOCASE LIMIT 14").fetchall()
    conn.close()
    args_items = [(k, v) for k, vals in request.args.lists() for v in vals
                  if k not in ("q", "page", "sel")]
    ensure_upd_thread()
    ensure_orders_thread()
    upd = update_status()
    return {"nav_labels": nav_labels, "nav_tags": nav_tags,
            "args_items": args_items, "cur_q": request.args.get("q", ""),
            "upd_behind": upd["behind"], "upd_ahead": upd["ahead"],
            "upd_local": upd["local"], "upd_remote": upd["remote"], "upd_last": upd["last"],
            "upd_error": upd["error"]}


def get_or_create_tag(conn, name):
    name = name.strip()
    if not name:
        return None
    row = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    color = TAG_COLORS[hash(name) % len(TAG_COLORS)]
    return conn.execute("INSERT INTO tags(name, color) VALUES(?, ?)", (name, color)).lastrowid


def get_or_create_label(conn, name):
    name = name.strip()
    if not name:
        return None
    row = conn.execute("SELECT id FROM labels WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    return conn.execute(
        "INSERT INTO labels(name, color, is_archived) VALUES(?, ?, 0)", (name, "#7aa2f7")).lastrowid


def touch(conn, idea_id):
    conn.execute("UPDATE ideas SET updated_at = datetime('now') WHERE id = ?", (idea_id,))


def idea_exists(conn, idea_id):
    return conn.execute("SELECT 1 FROM ideas WHERE id = ?", (idea_id,)).fetchone() is not None


def idea_or_404(conn, idea_id):
    row = conn.execute("SELECT * FROM ideas WHERE id = ?", (idea_id,)).fetchone()
    if not row:
        abort(404)
    return row


def archived_label_id(conn):
    row = conn.execute("SELECT id FROM labels WHERE is_archived = 1 ORDER BY id LIMIT 1").fetchone()
    if row:
        return row["id"]
    return get_or_create_label(conn, "В архиве")


def preview_data(conn, idea_id):
    row = conn.execute("SELECT * FROM ideas WHERE id = ?", (idea_id,)).fetchone()
    if not row:
        return None
    item = dict(row)
    item["risks"] = json.loads(item.get("risks") or "[]")
    steps = conn.execute("SELECT * FROM steps WHERE idea_id = ? ORDER BY ord, id", (idea_id,)).fetchall()
    tags = conn.execute(
        "SELECT t.id, t.name, t.color FROM tags t JOIN idea_tags it ON it.tag_id = t.id "
        "WHERE it.idea_id = ? ORDER BY t.name", (idea_id,)).fetchall()
    labels_hist = conn.execute(
        "SELECT il.id AS il_id, il.comment, il.created_at, l.name, l.color, l.is_archived "
        "FROM idea_labels il JOIN labels l ON l.id = il.label_id "
        "WHERE il.idea_id = ? ORDER BY il.created_at DESC, il.id DESC LIMIT 5", (idea_id,)).fetchall()
    comments_n = conn.execute("SELECT COUNT(*) c FROM comments WHERE idea_id = ?", (idea_id,)).fetchone()["c"]
    attachments = conn.execute(
        "SELECT * FROM attachments WHERE idea_id = ? AND mime LIKE 'image/%' "
        "ORDER BY created_at DESC, id DESC LIMIT 6", (idea_id,)).fetchall()
    is_archived = any(l["is_archived"] for l in labels_hist)
    done = sum(1 for s in steps if s["done"])
    return {"idea": item, "steps": steps, "tags": tags, "labels_hist": labels_hist,
            "comments_n": comments_n, "attachments": attachments,
            "is_archived": is_archived, "done": done, "total_steps": len(steps)}


@app.route("/")
def index():
    conn = db.get_db()
    args = request.args
    q = args.get("q", "").strip()
    f_types = [v for v in args.getlist("type") if v in TYPES]
    f_cats = [v for v in args.getlist("category") if v]
    f_invs = [v for v in args.getlist("invest") if v in INVEST]
    f_autos = [v for v in args.getlist("automation") if v in AUTOMATION]
    f_label = args.get("label", "")
    show_arch = args.get("show_archived") == "1"
    sort_key = args.get("sort", "new")
    tag_ids = [int(t) for t in args.getlist("tag") if t.isdigit()]
    try:
        page = max(1, int(args.get("page", "1")))
    except ValueError:
        page = 1

    where, params = [], []
    if q:
        where.append("""(ulower(i.title) LIKE ulower(?) OR ulower(i.summary) LIKE ulower(?)
            OR ulower(i.investment_note) LIKE ulower(?) OR EXISTS (
                SELECT 1 FROM steps s WHERE s.idea_id = i.id AND
                (ulower(s.title) LIKE ulower(?) OR ulower(s.content) LIKE ulower(?))))""")
        params += [f"%{q}%"] * 5
    if f_types:
        where.append("i.type IN (%s)" % ",".join("?" * len(f_types)))
        params += f_types
    if f_cats:
        where.append("i.category IN (%s)" % ",".join("?" * len(f_cats)))
        params += f_cats
    if f_invs:
        where.append("i.investment IN (%s)" % ",".join("?" * len(f_invs)))
        params += f_invs
    if f_autos:
        where.append("i.automation IN (%s)" % ",".join("?" * len(f_autos)))
        params += f_autos
    if f_label == "archived":
        where.append("EXISTS (SELECT 1 FROM idea_labels il JOIN labels l ON l.id = il.label_id "
                     "WHERE il.idea_id = i.id AND l.is_archived = 1)")
    elif f_label.isdigit():
        where.append("EXISTS (SELECT 1 FROM idea_labels il WHERE il.idea_id = i.id AND il.label_id = ?)")
        params.append(int(f_label))
    elif not show_arch:
        where.append("NOT EXISTS (SELECT 1 FROM idea_labels il JOIN labels l ON l.id = il.label_id "
                     "WHERE il.idea_id = i.id AND l.is_archived = 1)")

    join_params = []
    from_sql = "FROM ideas i"
    group = ""
    if tag_ids:
        from_sql += " JOIN idea_tags it ON it.idea_id = i.id AND it.tag_id IN (%s)" % ",".join("?" * len(tag_ids))
        join_params += tag_ids
        group = f" GROUP BY i.id HAVING COUNT(DISTINCT it.tag_id) = {len(tag_ids)}"
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    inner = "SELECT i.id " + from_sql + where_sql + group
    total = conn.execute("SELECT COUNT(*) c FROM (" + inner + ")",
                         join_params + params).fetchone()["c"]
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = min(page, pages)

    sql = ("SELECT i.* " + from_sql + where_sql + group + " ORDER BY "
           + SORTS.get(sort_key, SORTS["new"]) + " LIMIT ? OFFSET ?")
    ideas = conn.execute(sql, join_params + params + [PAGE_SIZE, (page - 1) * PAGE_SIZE]).fetchall()

    enriched = []
    for row in ideas:
        tags = conn.execute(
            "SELECT t.id, t.name, t.color FROM tags t JOIN idea_tags it ON it.tag_id = t.id "
            "WHERE it.idea_id = ? ORDER BY t.name", (row["id"],)).fetchall()
        labels = conn.execute(
            "SELECT l.id, l.name, l.color, l.is_archived FROM labels l "
            "JOIN idea_labels il ON il.label_id = l.id WHERE il.idea_id = ? ORDER BY l.name",
            (row["id"],)).fetchall()
        sc = conn.execute("SELECT COUNT(*) c, COALESCE(SUM(done), 0) d FROM steps WHERE idea_id = ?",
                          (row["id"],)).fetchone()
        enriched.append((row, tags, labels, sc["c"], sc["d"]))

    sel_arg = args.get("sel", "")
    page_ids = [r[0]["id"] for r in enriched]
    sel_id = int(sel_arg) if sel_arg.isdigit() and int(sel_arg) in page_ids else (page_ids[0] if page_ids else None)
    preview = preview_data(conn, sel_id) if sel_id else None

    def sel_url(iid):
        items = [(k, v) for k, vals in args.lists() for v in vals if k != "sel"]
        items.append(("sel", iid))
        return url_for("index") + "?" + urllib.parse.urlencode(items)

    def chip_url_without(key, val=None):
        items = []
        for k, vals in args.lists():
            if k == key:
                if val is None:
                    continue
                for v in vals:
                    if v != val:
                        items.append((k, v))
            elif k in ("page", "sel"):
                continue
            else:
                for v in vals:
                    items.append((k, v))
        return url_for("index") + ("?" + urllib.parse.urlencode(items) if items else "")

    def flt_url(**overrides):
        out = []
        for k, vals in args.lists():
            if k in ("page", "sel") or k in overrides:
                continue
            for v in vals:
                out.append((k, v))
        for k, v in overrides.items():
            if v is None:
                continue
            if isinstance(v, (list, tuple)):
                for vv in v:
                    out.append((k, vv))
            else:
                out.append((k, v))
        return url_for("index") + ("?" + urllib.parse.urlencode(out) if out else "")

    categories = [r["category"] for r in conn.execute(
        "SELECT DISTINCT category FROM ideas WHERE category <> '' ORDER BY category COLLATE NOCASE")]
    tags_all = conn.execute("SELECT * FROM tags ORDER BY name COLLATE NOCASE").fetchall()
    labels_all = conn.execute("SELECT * FROM labels ORDER BY name COLLATE NOCASE").fetchall()
    stats = {
        "total": conn.execute("SELECT COUNT(*) c FROM ideas").fetchone()["c"],
        "archived": conn.execute(
            "SELECT COUNT(DISTINCT il.idea_id) c FROM idea_labels il "
            "JOIN labels l ON l.id = il.label_id WHERE l.is_archived = 1").fetchone()["c"],
        "by_type": conn.execute("SELECT type, COUNT(*) c FROM ideas GROUP BY type ORDER BY c DESC").fetchall(),
        "by_invest": conn.execute(
            "SELECT investment, COUNT(*) c FROM ideas GROUP BY investment "
            "ORDER BY CASE investment " + " ".join(f"WHEN '{k}' THEN {n}" for n, k in enumerate(INVEST_ORDER))
            + " ELSE 99 END").fetchall(),
        "by_category": conn.execute(
            "SELECT category, COUNT(*) c FROM ideas WHERE category <> '' GROUP BY category ORDER BY c DESC, category"
        ).fetchall(),
    }
    conn.close()

    def page_url(n):
        items = []
        for k, vals in args.lists():
            if k == "page":
                continue
            for v in vals:
                items.append((k, v))
        items.append(("page", n))
        return url_for("index") + "?" + urllib.parse.urlencode(items)

    return render_template(
        "index.html", ideas=enriched, q=q, f_types=f_types, f_cats=f_cats, f_invs=f_invs,
        f_autos=f_autos, f_label=f_label, show_arch=show_arch, sort=sort_key, tag_ids=set(tag_ids),
        categories=categories, tags_all=tags_all, labels_all=labels_all,
        types=TYPES, invest=INVEST, automation=AUTOMATION, stats=stats, page=page, pages=pages,
        total=total, page_url=page_url, preview=preview, sel_id=sel_id, sel_url=sel_url,
        chip_url_without=chip_url_without, flt_url=flt_url)


@app.route("/idea/<int:idea_id>")
def idea(idea_id):
    conn = db.get_db()
    row = idea_or_404(conn, idea_id)
    item = dict(row)
    item["risks"] = json.loads(item.get("risks") or "[]")
    steps = conn.execute("SELECT * FROM steps WHERE idea_id = ? ORDER BY ord, id", (idea_id,)).fetchall()
    tags = conn.execute(
        "SELECT t.id, t.name, t.color FROM tags t JOIN idea_tags it ON it.tag_id = t.id "
        "WHERE it.idea_id = ? ORDER BY t.name", (idea_id,)).fetchall()
    labels_hist = conn.execute(
        "SELECT il.id AS il_id, il.comment, il.created_at, l.name, l.color, l.is_archived "
        "FROM idea_labels il JOIN labels l ON l.id = il.label_id "
        "WHERE il.idea_id = ? ORDER BY il.created_at DESC, il.id DESC", (idea_id,)).fetchall()
    current_labels = conn.execute(
        "SELECT DISTINCT l.id, l.name, l.color, l.is_archived FROM labels l "
        "JOIN idea_labels il ON il.label_id = l.id WHERE il.idea_id = ? ORDER BY l.name", (idea_id,)).fetchall()
    is_archived = any(l["is_archived"] for l in current_labels)
    comments = conn.execute(
        "SELECT * FROM comments WHERE idea_id = ? ORDER BY created_at DESC, id DESC", (idea_id,)).fetchall()
    attachments = conn.execute(
        "SELECT * FROM attachments WHERE idea_id = ? ORDER BY created_at DESC, id DESC", (idea_id,)).fetchall()
    labels_all = conn.execute("SELECT * FROM labels ORDER BY name COLLATE NOCASE").fetchall()
    versions = conn.execute(
        "SELECT id, created_at, data FROM idea_versions WHERE idea_id = ? ORDER BY id DESC LIMIT 50",
        (idea_id,)).fetchall()
    conn.close()
    return render_template(
        "idea.html", idea=item, steps=steps, tags=tags, labels_hist=labels_hist,
        current_labels=current_labels, is_archived=is_archived, comments=comments,
        attachments=attachments, labels_all=labels_all, types=TYPES, invest=INVEST,
        automation=AUTOMATION, versions=versions)


@app.route("/new", methods=["GET", "POST"])
def new_idea():
    if request.method == "POST":
        conn = db.get_db()
        title = request.form.get("title", "").strip()
        if not title:
            conn.close()
            return redirect(url_for("new_idea"))
        slug = "web-" + uuid.uuid4().hex[:8]
        cur = conn.execute(
            """INSERT INTO ideas(title, slug, summary, type, category, investment, automation,
                                 investment_note, income_forecast, time_to_money, risks)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (title, slug, request.form.get("summary", ""), request.form.get("type", ""),
             request.form.get("category", ""), request.form.get("investment", "none"),
             request.form.get("automation", "manual"),
             request.form.get("investment_note", ""), request.form.get("income_forecast", ""),
             request.form.get("time_to_money", ""),
             json.dumps(request.form.getlist("risk"), ensure_ascii=False)))
        idea_id = cur.lastrowid
        for tag in request.form.get("tags", "").split(","):
            tid = get_or_create_tag(conn, tag)
            if tid:
                conn.execute("INSERT OR IGNORE INTO idea_tags(idea_id, tag_id) VALUES(?, ?)", (idea_id, tid))
        titles = request.form.getlist("step_title")
        contents = request.form.getlist("step_content")
        for i, (t, c) in enumerate(zip(titles, contents), start=1):
            if t.strip() or c.strip():
                conn.execute("INSERT INTO steps(idea_id, ord, title, content) VALUES(?, ?, ?, ?)",
                             (idea_id, i, t.strip(), c.strip()))
        conn.commit()
        conn.close()
        return redirect(url_for("idea", idea_id=idea_id))
    return render_template("new.html", types=TYPES, invest=INVEST, automation=AUTOMATION)


@app.route("/idea/<int:idea_id>/edit", methods=["POST"])
def edit_idea(idea_id):
    conn = db.get_db()
    old = idea_or_404(conn, idea_id)
    conn.execute("INSERT INTO idea_versions(idea_id, data) VALUES(?, ?)",
                 (idea_id, json.dumps(dict(old), ensure_ascii=False, default=str)))
    risks = [r.strip() for r in request.form.get("risks", "").splitlines() if r.strip()]
    conn.execute(
        """UPDATE ideas SET title = ?, summary = ?, type = ?, category = ?, investment = ?,
           automation = ?, investment_note = ?, income_forecast = ?, time_to_money = ?, risks = ?,
           updated_at = datetime('now') WHERE id = ?""",
        (request.form.get("title", "").strip(), request.form.get("summary", ""),
         request.form.get("type", ""), request.form.get("category", ""),
         request.form.get("investment", "none"), request.form.get("automation", "manual"),
         request.form.get("investment_note", ""),
         request.form.get("income_forecast", ""), request.form.get("time_to_money", ""),
         json.dumps(risks, ensure_ascii=False), idea_id))
    conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


COMPARE_FIELDS = [
    ("title", "\u041d\u0430\u0437\u0432\u0430\u043d\u0438\u0435"),
    ("summary", "\u041a\u0440\u0430\u0442\u043a\u043e"),
    ("type", "\u0422\u0438\u043f"),
    ("category", "\u041a\u0430\u0442\u0435\u0433\u043e\u0440\u0438\u044f"),
    ("investment", "\u0412\u043b\u043e\u0436\u0435\u043d\u0438\u044f"),
    ("automation", "\u0410\u0432\u0442\u043e\u043c\u0430\u0442\u0438\u0437\u0430\u0446\u0438\u044f"),
    ("investment_note", "\u0417\u0430\u043c\u0435\u0442\u043a\u0430 \u043e \u0432\u043b\u043e\u0436\u0435\u043d\u0438\u044f\u0445"),
    ("income_forecast", "\u041f\u0440\u043e\u0433\u043d\u043e\u0437 \u0434\u043e\u0445\u043e\u0434\u0430"),
    ("time_to_money", "\u0421\u0440\u043e\u043a \u0434\u043e \u0434\u0435\u043d\u0435\u0433"),
    ("risks", "\u0420\u0438\u0441\u043a\u0438"),
]


def _inline_diff(a, b):
    sm = difflib.SequenceMatcher(None, a, b)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            out.append(escape(a[i1:i2]))
        elif tag == "delete":
            out.append("<del>%s</del>" % escape(a[i1:i2]))
        elif tag == "insert":
            out.append("<ins>%s</ins>" % escape(b[j1:j2]))
        else:
            out.append("<del>%s</del><ins>%s</ins>" % (escape(a[i1:i2]), escape(b[j1:j2])))
    return "".join(out)


def _field_text(data, key):
    v = data.get(key)
    s = "" if v is None else str(v)
    if key == "risks":
        try:
            s = "\n".join(json.loads(s or "[]"))
        except (ValueError, TypeError):
            pass
    return s


@app.route("/idea/<int:idea_id>/compare")
def compare_versions(idea_id):
    conn = db.get_db()
    row = idea_or_404(conn, idea_id)
    current = dict(row)
    versions = conn.execute(
        "SELECT id, created_at FROM idea_versions WHERE idea_id = ? ORDER BY id DESC LIMIT 50",
        (idea_id,)).fetchall()

    def load(vid):
        if vid in ("", "0", "current"):
            return "\u0422\u0435\u043a\u0443\u0449\u0430\u044f \u0432\u0435\u0440\u0441\u0438\u044f", current
        r = conn.execute("SELECT id, created_at, data FROM idea_versions WHERE id = ? AND idea_id = ?",
                         (vid, idea_id)).fetchone()
        if not r:
            abort(404)
        return "#%d \u00b7 %s" % (r["id"], r["created_at"]), json.loads(r["data"])
    v1 = request.args.get("v1", "")
    v2 = request.args.get("v2", "0")
    name_a, data_a = load(v1)
    name_b, data_b = load(v2)
    conn.close()
    rows = []
    for key, label in COMPARE_FIELDS:
        a_s = _field_text(data_a, key)
        b_s = _field_text(data_b, key)
        changed = a_s != b_s
        rows.append({"label": label, "key": key, "changed": changed,
                     "html": _inline_diff(a_s, b_s) if changed else escape(b_s)})
    n_changed = sum(1 for r in rows if r["changed"])
    return render_template("compare.html", idea=row, versions=versions,
                           name_a=name_a, name_b=name_b, v1=v1, v2=v2,
                           rows=rows, n_changed=n_changed)


@app.route("/idea/<int:idea_id>/archive", methods=["POST"])
def toggle_archive(idea_id):
    conn = db.get_db()
    idea_or_404(conn, idea_id)
    lid = archived_label_id(conn)
    existing = conn.execute("SELECT id FROM idea_labels WHERE idea_id = ? AND label_id = ?",
                            (idea_id, lid)).fetchall()
    if existing:
        conn.execute("DELETE FROM idea_labels WHERE idea_id = ? AND label_id = ?", (idea_id, lid))
    else:
        conn.execute("INSERT INTO idea_labels(idea_id, label_id, comment) VALUES(?, ?, ?)",
                     (idea_id, lid, request.form.get("comment", "").strip()))
    touch(conn, idea_id)
    conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/idea/<int:idea_id>/label", methods=["POST"])
def add_label(idea_id):
    conn = db.get_db()
    idea_or_404(conn, idea_id)
    label_id = request.form.get("label_id", "")
    new_label = request.form.get("new_label", "")
    if new_label.strip():
        label_id = get_or_create_label(conn, new_label)
    elif label_id.isdigit():
        label_id = int(label_id)
    else:
        conn.close()
        return redirect(url_for("idea", idea_id=idea_id))
    comment = request.form.get("comment", "").strip()
    conn.execute("INSERT INTO idea_labels(idea_id, label_id, comment) VALUES(?, ?, ?)",
                 (idea_id, label_id, comment))
    touch(conn, idea_id)
    conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/idea/<int:idea_id>/label/<int:il_id>/delete", methods=["POST"])
def del_label(idea_id, il_id):
    conn = db.get_db()
    conn.execute("DELETE FROM idea_labels WHERE id = ? AND idea_id = ?", (il_id, idea_id))
    touch(conn, idea_id)
    conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/idea/<int:idea_id>/tag", methods=["POST"])
def add_tag(idea_id):
    conn = db.get_db()
    idea_or_404(conn, idea_id)
    tid = get_or_create_tag(conn, request.form.get("tag", ""))
    if tid:
        conn.execute("INSERT OR IGNORE INTO idea_tags(idea_id, tag_id) VALUES(?, ?)", (idea_id, tid))
    touch(conn, idea_id)
    conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/idea/<int:idea_id>/tag/<int:tag_id>/delete", methods=["POST"])
def del_tag(idea_id, tag_id):
    conn = db.get_db()
    conn.execute("DELETE FROM idea_tags WHERE idea_id = ? AND tag_id = ?", (idea_id, tag_id))
    touch(conn, idea_id)
    conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/idea/<int:idea_id>/comment", methods=["POST"])
def add_comment(idea_id):
    conn = db.get_db()
    body = request.form.get("body", "").strip()
    if body and idea_exists(conn, idea_id):
        conn.execute("INSERT INTO comments(idea_id, body) VALUES(?, ?)", (idea_id, body))
        touch(conn, idea_id)
        conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/idea/<int:idea_id>/step", methods=["POST"])
def add_step(idea_id):
    conn = db.get_db()
    title = request.form.get("title", "").strip()
    content = request.form.get("content", "").strip()
    if (title or content) and idea_exists(conn, idea_id):
        row = conn.execute("SELECT COALESCE(MAX(ord), 0) m FROM steps WHERE idea_id = ?", (idea_id,)).fetchone()
        conn.execute("INSERT INTO steps(idea_id, ord, title, content) VALUES(?, ?, ?, ?)",
                     (idea_id, row["m"] + 1, title, content))
        touch(conn, idea_id)
        conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/step/<int:step_id>/delete", methods=["POST"])
def del_step(step_id):
    conn = db.get_db()
    row = conn.execute("SELECT idea_id FROM steps WHERE id = ?", (step_id,)).fetchone()
    if not row:
        abort(404)
    idea_id = row["idea_id"]
    conn.execute("DELETE FROM steps WHERE id = ?", (step_id,))
    touch(conn, idea_id)
    conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/step/<int:step_id>/move", methods=["POST"])
def move_step(step_id):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM steps WHERE id = ?", (step_id,)).fetchone()
    if not row:
        abort(404)
    direction = request.form.get("dir", "up")
    idea_id = row["idea_id"]
    if direction == "up":
        other = conn.execute("SELECT * FROM steps WHERE idea_id = ? AND ord < ? ORDER BY ord DESC LIMIT 1",
                             (idea_id, row["ord"])).fetchone()
    else:
        other = conn.execute("SELECT * FROM steps WHERE idea_id = ? AND ord > ? ORDER BY ord ASC LIMIT 1",
                             (idea_id, row["ord"])).fetchone()
    if other:
        conn.execute("UPDATE steps SET ord = ? WHERE id = ?", (other["ord"], step_id))
        conn.execute("UPDATE steps SET ord = ? WHERE id = ?", (row["ord"], other["id"]))
        touch(conn, idea_id)
        conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/step/<int:step_id>/toggle", methods=["POST"])
def toggle_step(step_id):
    conn = db.get_db()
    row = conn.execute("SELECT done FROM steps WHERE id = ?", (step_id,)).fetchone()
    if row:
        conn.execute("UPDATE steps SET done = ? WHERE id = ?", (0 if row["done"] else 1, step_id))
        conn.commit()
    conn.close()
    return redirect(request.referrer or url_for("index"))


@app.route("/idea/<int:idea_id>/upload", methods=["POST"])
def upload(idea_id):
    conn = db.get_db()
    idea_or_404(conn, idea_id)
    os.makedirs(db.UPLOAD_DIR, exist_ok=True)
    caption = request.form.get("caption", "").strip()
    for f in request.files.getlist("files"):
        if not f or not f.filename:
            continue
        ext = os.path.splitext(f.filename)[1].lower()
        if ext not in ALLOWED_EXT:
            continue
        stored = uuid.uuid4().hex + ext
        path = os.path.join(db.UPLOAD_DIR, stored)
        f.save(path)
        mime = mimetypes.guess_type(f.filename)[0] or "application/octet-stream"
        conn.execute(
            """INSERT INTO attachments(idea_id, original_name, stored_name, mime, size, caption)
               VALUES(?, ?, ?, ?, ?, ?)""",
            (idea_id, os.path.basename(f.filename), stored, mime, os.path.getsize(path), caption))
    touch(conn, idea_id)
    conn.commit()
    conn.close()
    return redirect(url_for("idea", idea_id=idea_id))


@app.route("/attachment/<int:att_id>/delete", methods=["POST"])
def del_attachment(att_id):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM attachments WHERE id = ?", (att_id,)).fetchone()
    if not row:
        abort(404)
    conn.execute("DELETE FROM attachments WHERE id = ?", (att_id,))
    conn.commit()
    path = os.path.join(db.UPLOAD_DIR, row["stored_name"])
    if os.path.exists(path):
        os.remove(path)
    conn.close()
    return redirect(url_for("idea", idea_id=row["idea_id"]))


@app.route("/idea/<int:idea_id>/delete", methods=["POST"])
def delete_idea(idea_id):
    conn = db.get_db()
    atts = conn.execute("SELECT stored_name FROM attachments WHERE idea_id = ?", (idea_id,)).fetchall()
    conn.execute("DELETE FROM ideas WHERE id = ?", (idea_id,))
    conn.commit()
    conn.close()
    for a in atts:
        path = os.path.join(db.UPLOAD_DIR, a["stored_name"])
        if os.path.exists(path):
            os.remove(path)
    return redirect(url_for("index"))


@app.route("/tags")
def tags_page():
    conn = db.get_db()
    tags = conn.execute(
        "SELECT t.*, (SELECT COUNT(*) FROM idea_tags it WHERE it.tag_id = t.id) AS cnt "
        "FROM tags t ORDER BY cnt DESC, t.name COLLATE NOCASE").fetchall()
    conn.close()
    return render_template("tags.html", tags=tags)


@app.route("/tags/<int:tag_id>/rename", methods=["POST"])
def rename_tag(tag_id):
    conn = db.get_db()
    name = request.form.get("name", "").strip()
    if name:
        conn.execute("UPDATE tags SET name = ? WHERE id = ?", (name, tag_id))
        conn.commit()
    conn.close()
    return redirect(url_for("tags_page"))


@app.route("/tags/<int:tag_id>/delete", methods=["POST"])
def delete_tag(tag_id):
    conn = db.get_db()
    conn.execute("DELETE FROM idea_tags WHERE tag_id = ?", (tag_id,))
    conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("tags_page"))


@app.route("/labels")
def labels_page():
    conn = db.get_db()
    labels = conn.execute(
        "SELECT l.*, (SELECT COUNT(*) FROM idea_labels il WHERE il.label_id = l.id) AS cnt "
        "FROM labels l ORDER BY l.is_archived DESC, l.name COLLATE NOCASE").fetchall()
    conn.close()
    return render_template("labels.html", labels=labels)


@app.route("/labels/create", methods=["POST"])
def create_label():
    conn = db.get_db()
    name = request.form.get("name", "").strip()
    if name:
        color = request.form.get("color", "#7aa2f7").strip() or "#7aa2f7"
        arch = 1 if request.form.get("is_archived") else 0
        conn.execute("INSERT OR IGNORE INTO labels(name, color, is_archived) VALUES(?, ?, ?)",
                     (name, color, arch))
        conn.commit()
    conn.close()
    return redirect(url_for("labels_page"))


@app.route("/labels/<int:label_id>/delete", methods=["POST"])
def delete_label(label_id):
    conn = db.get_db()
    conn.execute("DELETE FROM idea_labels WHERE label_id = ?", (label_id,))
    conn.execute("DELETE FROM labels WHERE id = ?", (label_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("labels_page"))


SRC_KINDS = ["биржа", "доска", "вакансии", "тендер", "маркетплейс",
             "микрозадачи", "цифровые товары", "tg-канал", "агрегатор"]


@app.route("/sources", methods=["GET", "POST"])
def sources_page():
    conn = db.get_db()
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        url = request.form.get("url", "").strip()
        note = request.form.get("note", "").strip()
        kind = request.form.get("kind", "").strip()
        active = 1 if request.form.get("active") else 0
        msg = ""
        if not name or not url:
            msg = "\u041d\u0443\u0436\u043d\u043e \u0437\u0430\u043f\u043e\u043b\u043d\u0438\u0442\u044c \u043d\u0430\u0437\u0432\u0430\u043d\u0438\u0435 \u0438 URL"
        elif not re.match(r"^https?://[^\s]+$", url):
            msg = "\u041d\u0435\u043a\u043e\u0440\u0440\u0435\u043a\u0442\u043d\u044b\u0439 URL \u2014 \u043d\u0443\u0436\u0435\u043d http(s)://"
        elif conn.execute("SELECT 1 FROM sources WHERE url = ?", (url,)).fetchone():
            msg = "\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a \u0441 \u0442\u0430\u043a\u0438\u043c URL \u0443\u0436\u0435 \u0441\u0443\u0449\u0435\u0441\u0442\u0432\u0443\u0435\u0442"
        else:
            conn.execute("INSERT OR IGNORE INTO sources(name, url, note, kind, active) VALUES(?, ?, ?, ?, ?)",
                         (name, url, note, kind, active))
            conn.commit()
            msg = "\u0414\u043e\u0431\u0430\u0432\u043b\u0435\u043d: " + name
        conn.close()
        return redirect(url_for("sources_page", msg=msg))
    q = request.args.get("q", "").strip()
    kind = request.args.get("kind", "").strip()
    checked = request.args.get("checked", "")
    active = request.args.get("active", "")
    sort = request.args.get("sort", "name")
    order = "DESC" if request.args.get("dir", "asc") == "desc" else "ASC"
    page = max(1, int(request.args.get("page", 1)))
    meta = {r["k"]: r["v"] for r in conn.execute("SELECT k, v FROM kv").fetchall()}
    try:
        per_page = int(meta.get("src_per_page", "25"))
    except ValueError:
        per_page = 25
    if per_page not in (25, 50, 100, 500):
        per_page = 25
    sort_map = {
        "name": "name COLLATE NOCASE",
        "kind": "kind COLLATE NOCASE, name COLLATE NOCASE",
        "checked": "last_checked IS NULL, last_checked",
        "active": "active, name COLLATE NOCASE",
        "created": "created_at",
    }
    sql = "SELECT * FROM sources WHERE 1=1"
    params = []
    if q:
        sql += " AND (ulower(name) LIKE ? OR ulower(url) LIKE ? OR ulower(note) LIKE ?)"
        like = "%" + q.lower() + "%"
        params += [like, like, like]
    if kind:
        sql += " AND kind = ?"
        params.append(kind)
    if checked == "yes":
        sql += " AND last_checked IS NOT NULL"
    elif checked == "no":
        sql += " AND last_checked IS NULL"
    if active == "yes":
        sql += " AND active = 1"
    elif active == "no":
        sql += " AND active = 0"
    total = conn.execute("SELECT COUNT(*) FROM (" + sql + ")", params).fetchone()[0]
    sql += " ORDER BY %s %s LIMIT ? OFFSET ?" % (sort_map.get(sort, sort_map["name"]), order)
    params += [per_page, (page - 1) * per_page]
    rows = conn.execute(sql, params).fetchall()
    kinds = [r["kind"] for r in conn.execute(
        "SELECT DISTINCT kind FROM sources WHERE kind != '' ORDER BY kind").fetchall()]
    stats = {
        "total": conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0],
        "active": conn.execute("SELECT COUNT(*) FROM sources WHERE active = 1").fetchone()[0],
        "checked": conn.execute("SELECT COUNT(*) FROM sources WHERE last_checked IS NOT NULL").fetchone()[0],
        "unchecked": conn.execute("SELECT COUNT(*) FROM sources WHERE last_checked IS NULL").fetchone()[0],
    }
    kind_stats = {r["kind"]: r["c"] for r in conn.execute(
        "SELECT kind, COUNT(*) c FROM sources WHERE kind != '' GROUP BY kind ORDER BY c DESC").fetchall()}
    pages = max(1, math.ceil(total / per_page))
    conn.close()
    return render_template("sources.html", sources=rows, kinds=kinds, src_kinds=SRC_KINDS,
                           q=q, kind=kind, checked=checked, active=active, meta=meta,
                           total=total, stats=stats, kind_stats=kind_stats,
                           sort=sort, order=order, page=page, pages=pages, per_page=per_page,
                           msg=request.args.get("msg", ""))


@app.route("/sources/<int:src_id>/edit", methods=["POST"])
def edit_source(src_id):
    conn = db.get_db()
    url = request.form.get("url", "").strip()
    msg = ""
    if not re.match(r"^https?://[^\s]+$", url):
        msg = "\u041d\u0435\u043a\u043e\u0440\u0440\u0435\u043a\u0442\u043d\u044b\u0439 URL \u2014 \u043d\u0443\u0436\u0435\u043d http(s)://"
    elif conn.execute("SELECT 1 FROM sources WHERE url = ? AND id != ?", (url, src_id)).fetchone():
        msg = "\u0418\u0441\u0442\u043e\u0447\u043d\u0438\u043a \u0441 \u0442\u0430\u043a\u0438\u043c URL \u0443\u0436\u0435 \u0441\u0443\u0449\u0435\u0441\u0442\u0432\u0443\u0435\u0442"
    else:
        conn.execute("UPDATE sources SET name=?, url=?, note=?, kind=?, active=? WHERE id=?",
                     (request.form.get("name", "").strip(), url,
                      request.form.get("note", "").strip(), request.form.get("kind", "").strip(),
                      1 if request.form.get("active") else 0, src_id))
        conn.commit()
        msg = "\u0421\u043e\u0445\u0440\u0430\u043d\u0435\u043d\u043e"
    conn.close()
    return redirect(url_for("sources_page", msg=msg))


@app.route("/sources/<int:src_id>/toggle", methods=["POST"])
def toggle_source(src_id):
    conn = db.get_db()
    conn.execute("UPDATE sources SET active = 1 - active WHERE id = ?", (src_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("sources_page"))


@app.route("/sources/settings", methods=["POST"])
def sources_settings():
    compact = 1 if request.form.get("compact") else 0
    cols = request.form.getlist("cols")
    per_page = request.form.get("per_page", "25")
    if per_page not in ("25", "50", "100", "500"):
        per_page = "25"
    fetch_limit = request.form.get("orders_fetch_limit", "50")
    if fetch_limit not in ("20", "50", "100", "200"):
        fetch_limit = "50"
    auto = "0" if request.form.get("orders_auto") in (None, "", "0", "off") else "1"
    conn = db.get_db()
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('src_compact', ?)", (str(compact),))
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('src_cols', ?)", (",".join(cols),))
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('src_per_page', ?)", (per_page,))
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('orders_fetch_limit', ?)", (fetch_limit,))
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('orders_auto', ?)", (auto,))
    conn.commit()
    conn.close()
    return redirect(url_for("sources_page"))


@app.route("/sources/<int:src_id>/check", methods=["POST"])
def check_source(src_id):
    conn = db.get_db()
    conn.execute("UPDATE sources SET last_checked = datetime('now') WHERE id = ?", (src_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("sources_page"))


@app.route("/sources/<int:src_id>/test", methods=["POST"])
def test_source(src_id):
    conn = db.get_db()
    s = conn.execute("SELECT * FROM sources WHERE id = ?", (src_id,)).fetchone()
    if not s:
        conn.close()
        abort(404)
    base = scraper._base_of(s["url"])
    try:
        req = urllib.request.Request(s["url"], headers=scraper.UA)
        with urllib.request.urlopen(req, timeout=12) as r:
            data = r.read()
        best = []
        tried = []
        for k in dict.fromkeys([scraper.detect_kind(s["url"], s["kind"]), "rss", "tg", "tasks"]):
            try:
                items = scraper._parse_by(k, data, base, 100)
                tried.append("%s:%d" % (k, len(items)))
                if len(items) > len(best):
                    best = items
            except Exception:
                tried.append("%s:err" % k)
        if best:
            conn.execute("UPDATE sources SET last_checked = datetime('now'), last_test = datetime('now'), "
                         "last_test_n = ?, last_test_err = '' WHERE id = ?", (len(best), src_id))
            msg = "\u0422\u0435\u0441\u0442 \u00ab%s\u00bb: OK, \u044d\u043b\u0435\u043c\u0435\u043d\u0442\u043e\u0432: %d (%s)" % (s["name"], len(best), ", ".join(tried))
        else:
            warn = "HTTP 200, %d \u041a\u0411, \u043f\u0430\u0440\u0441\u0435\u0440\u044b \u043d\u0435 \u043d\u0430\u0448\u043b\u0438 \u044d\u043b\u0435\u043c\u0435\u043d\u0442\u044b (%s) \u2014 \u043d\u0443\u0436\u0435\u043d RSS/API/tg-\u0432\u0438\u0434\u0436\u0435\u0442" % (
                len(data) // 1024, ", ".join(tried))
            conn.execute("UPDATE sources SET last_checked = datetime('now'), last_test = datetime('now'), "
                         "last_test_n = 0, last_test_err = ? WHERE id = ?", (warn[:200], src_id))
            msg = "\u0422\u0435\u0441\u0442 \u00ab%s\u00bb: \u0441\u0442\u0440\u0430\u043d\u0438\u0446\u0430 \u0434\u043e\u0441\u0442\u0443\u043f\u043d\u0430, \u044d\u043b\u0435\u043c\u0435\u043d\u0442\u043e\u0432 \u043d\u0435 \u043d\u0430\u0439\u0434\u0435\u043d\u043e" % s["name"]
    except Exception as e:
        err = str(e)[:200]
        conn.execute("UPDATE sources SET last_test = datetime('now'), last_test_n = 0, "
                     "last_test_err = ? WHERE id = ?", (err, src_id))
        msg = "\u0422\u0435\u0441\u0442 \u00ab%s\u00bb: \u043e\u0448\u0438\u0431\u043a\u0430 \u2014 %s" % (s["name"], err)
    conn.commit()
    conn.close()
    return redirect(url_for("sources_page", msg=msg))


@app.route("/sources/<int:src_id>/delete", methods=["POST"])
def delete_source(src_id):
    conn = db.get_db()
    conn.execute("DELETE FROM sources WHERE id = ?", (src_id,))
    conn.commit()
    conn.close()
    return redirect(url_for("sources_page"))


_upd_cache = {"ts": 0.0, "behind": False, "ahead": 0, "local": "", "remote": "",
              "error": "", "last": "ещё не проверялось"}


def _upd_log(msg):
    try:
        with open(os.path.join(ROOT, "update.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")
    except Exception:
        pass


def _git(*args):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                       timeout=10, stdin=subprocess.DEVNULL, env=env)
    if p.returncode != 0:
        raise RuntimeError((" ".join(args)) + ": " + (p.stderr.strip() or p.stdout.strip())[:160])
    return p.stdout.strip()


_upd_lock = threading.Lock()
_upd_started = False


def _upd_loop():
    while True:
        try:
            update_status(force=True)
        except Exception:
            pass
        time.sleep(300)


def ensure_upd_thread():
    global _upd_started
    with _upd_lock:
        if not _upd_started:
            _upd_started = True
            threading.Thread(target=_upd_loop, daemon=True).start()


_orders_lock = threading.Lock()
_orders_started = False


def _orders_loop():
    while True:
        try:
            conn = db.get_db()
            kv = {r["k"]: r["v"] for r in conn.execute("SELECT k, v FROM kv").fetchall()}
            conn.close()
            if kv.get("orders_auto", "1") != "1":
                time.sleep(1800)
                continue
            try:
                limit = int(kv.get("orders_fetch_limit", "50") or "50")
            except ValueError:
                limit = 50
            source, orders = scraper.fetch_orders(limit=limit)
            new = scraper.save_orders(source, orders)
            scraper.set_kv("orders_last_msg", "авто: «%s», получено %d, новых %d" % (source, len(orders), new))
            scraper.set_kv("orders_last_error", "")
        except Exception as e:
            scraper.set_kv("orders_last_error", str(e)[:300])
        time.sleep(1800)


def ensure_orders_thread():
    global _orders_started
    with _orders_lock:
        if not _orders_started:
            _orders_started = True
            threading.Thread(target=_orders_loop, daemon=True).start()


def update_status(force=False):
    now = time.time()
    if not force and now - _upd_cache["ts"] < 300:
        return dict(_upd_cache)
    st = {"ts": now, "behind": False, "ahead": 0, "local": "", "remote": "",
          "error": "", "last": _upd_cache.get("last", "")}
    try:
        st["local"] = _git("rev-parse", "--short", "HEAD")
        _git("fetch", "origin", "main")
        st["remote"] = _git("rev-parse", "--short", "origin/main")
        st["ahead"] = int(_git("rev-list", "--count", "HEAD..origin/main") or "0")
        st["behind"] = st["ahead"] > 0
        st["error"] = ""
    except Exception as e:
        st["error"] = str(e)[:160]
        _upd_log("status error: " + st["error"])
    _upd_cache.update(st)
    return dict(st)


@app.after_request
def no_store_static(resp):
    if request.path.startswith("/static/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


GITHUB_ZIP = "https://codeload.github.com/dreamkinRU/drmMoneyMaker/zip/refs/heads/main"
SKIP_DIRS = {"data", "uploads", ".git", "__pycache__", ".venv"}
SKIP_FILES = {".app.pid", "app.log", "update.log"}
SKIP_EXT = {".db", ".pyc", ".bat"}  # .bat обновляется через git-путь, zip-ом не трогаем


def sync_tree(src_root, dst_root):
    n = 0
    for dirpath, dirnames, filenames in os.walk(src_root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        rel = os.path.relpath(dirpath, src_root)
        for fn in filenames:
            if fn in SKIP_FILES or os.path.splitext(fn)[1].lower() in SKIP_EXT:
                continue
            src = os.path.join(dirpath, fn)
            dst = os.path.join(dst_root, rel, fn) if rel != "." else os.path.join(dst_root, fn)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            n += 1
    return n


def zip_update():
    import tempfile
    import zipfile
    with tempfile.TemporaryDirectory() as td:
        zpath = os.path.join(td, "main.zip")
        req = urllib.request.Request(GITHUB_ZIP, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(zpath, "wb") as f:
            shutil.copyfileobj(r, f)
        with zipfile.ZipFile(zpath) as z:
            z.extractall(td)
        inner = [d for d in os.listdir(td) if os.path.isdir(os.path.join(td, d))]
        src_root = os.path.join(td, inner[0])
        return sync_tree(src_root, ROOT)


def _launch_update_bat():
    flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(["cmd", "/c", "start", "/b", "/min", "", "update.bat"],
                     cwd=ROOT, close_fds=True, creationflags=flags)


@app.route("/update", methods=["GET", "POST"])
def update_app():
    ajax = request.headers.get("X-Requested-With") == "fetch"
    launched = False
    launch_error = ""
    if request.method == "POST":
        st = update_status(force=True)
        _upd_log("POST /update: local=%s remote=%s ahead=%s behind=%s win32=%s err=%s" % (
            st["local"], st["remote"], st["ahead"], st["behind"], sys.platform == "win32", st["error"]))
        if sys.platform == "win32":
            try:
                if st["behind"]:
                    _launch_update_bat()
                    launched = True
                    _upd_cache["last"] = "обновление запущено (git) " + time.strftime("%H:%M:%S")
                    _upd_log("launched update.bat (git path)")
                elif st["error"] or not st["local"]:
                    n = zip_update()
                    _upd_log("zip update: %d files synced" % n)
                    _launch_update_bat()
                    launched = True
                    _upd_cache["last"] = "обновлено через zip (%d файлов), перезапуск " % n + time.strftime("%H:%M:%S")
                    _upd_log("launched update.bat after zip sync")
                else:
                    _upd_cache["last"] = "актуально, проверено " + time.strftime("%H:%M:%S")
            except Exception as e:
                launch_error = str(e)[:160]
                _upd_cache["last"] = "ошибка обновления: " + launch_error
                _upd_log("update error: " + launch_error)
        else:
            _upd_cache["last"] = "актуально, проверено " + time.strftime("%H:%M:%S")
        st = update_status()
        st["launch_error"] = launch_error
        if ajax:
            return jsonify({"st": st, "launched": launched, "win32": sys.platform == "win32"})
        return render_template("update_result.html", st=st, launched=launched)
    if ajax:
        return jsonify({"st": update_status(force=True), "launched": False, "win32": sys.platform == "win32"})
    return redirect(url_for("index"))


@app.route("/orders")
def orders_page():
    q = request.args.get("q", "").strip()
    srcs_f = request.args.getlist("src")
    cats_f = request.args.getlist("cat")
    invest_f = request.args.getlist("invest")
    auto_f = request.args.getlist("auto")
    status_f = request.args.getlist("status")
    budget_only = request.args.get("budget") == "1"
    show_rej = request.args.get("rej") == "1"
    dup_only = request.args.get("dup") == "1"
    page = max(1, int(request.args.get("page", 1)))
    conn = db.get_db()
    meta = {r["k"]: r["v"] for r in conn.execute("SELECT k, v FROM kv").fetchall()}
    try:
        per_page = int(meta.get("ord_per_page", "300"))
    except ValueError:
        per_page = 300
    if per_page not in (1, 10, 50, 100, 300, 1000, 0):
        per_page = 300
    ord_sort = meta.get("ord_sort", "new")
    if ord_sort not in ("new", "old", "title"):
        ord_sort = "new"
    sql = "SELECT * FROM orders WHERE 1=1"
    params = []
    if not show_rej:
        sql += " AND rejected = 0"
    if dup_only:
        sql += " AND ulower(title) IN (SELECT ulower(title) FROM orders WHERE rejected = 0 GROUP BY ulower(title) HAVING COUNT(*) > 1)"
    if q:
        sql += " AND (ulower(title) LIKE ? OR ulower(descr) LIKE ?)"
        like = "%" + q.lower() + "%"
        params += [like, like]
    if budget_only:
        sql += " AND budget != ''"
    for col, vals in (("source", srcs_f), ("cat", cats_f), ("invest", invest_f),
                      ("auto", auto_f), ("status", status_f)):
        vals = [v for v in vals if v]
        if vals:
            sql += " AND %s IN (%s)" % (col, ",".join("?" * len(vals)))
            params += vals
    total = conn.execute("SELECT COUNT(*) FROM (" + sql + ")", params).fetchone()[0]
    pages = max(1, math.ceil(total / per_page)) if per_page > 0 else 1
    page = min(page, pages)
    if ord_sort == "old":
        sql += " ORDER BY fetched_at ASC, id ASC"
    elif ord_sort == "title":
        sql += " ORDER BY title COLLATE NOCASE ASC, id DESC"
    else:
        sql += " ORDER BY CASE WHEN rejected = 0 AND status = 'new' THEN 0 ELSE 1 END, fetched_at DESC, id DESC"
    if per_page > 0:
        sql += " LIMIT ? OFFSET ?"
        rows = conn.execute(sql, params + [per_page, (page - 1) * per_page]).fetchall()
    else:
        rows = conn.execute(sql, params).fetchall()

    def page_url(n):
        d = {}
        for k, vals in request.args.lists():
            if k == "page":
                continue
            d[k] = vals if len(vals) > 1 else vals[0]
        return url_for("orders_page", page=n, **d)

    def counts(col):
        base = "SELECT %s, COUNT(*) c FROM orders WHERE rejected = 0" % col
        if col != "source":
            base += " AND %s != ''" % col
        if budget_only:
            base += " AND budget != ''"
        if q:
            base += " AND (ulower(title) LIKE ? OR ulower(descr) LIKE ?)"
            base += " GROUP BY %s ORDER BY c DESC" % col
            return {r[col]: r["c"] for r in conn.execute(base, ["%" + q.lower() + "%"] * 2).fetchall()}
        base += " GROUP BY %s ORDER BY c DESC" % col
        return {r[col]: r["c"] for r in conn.execute(base).fetchall()}

    src_counts = counts("source")
    src_tree = sorted(src_counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    for r in conn.execute("SELECT name FROM sources ORDER BY name COLLATE NOCASE").fetchall():
        if r["name"] not in src_counts:
            src_tree.append((r["name"], 0))
    cat_counts = counts("cat")
    invest_counts = counts("invest")
    auto_counts = counts("auto")
    status_counts = counts("status")
    n_rej = conn.execute("SELECT COUNT(*) FROM orders WHERE rejected = 1").fetchone()[0]
    n_new = conn.execute("SELECT COUNT(*) FROM orders WHERE rejected = 0 AND status = 'new'").fetchone()[0]
    n_all = conn.execute("SELECT COUNT(*) FROM orders WHERE rejected = 0").fetchone()[0]
    n_dup = conn.execute("SELECT COALESCE(SUM(c), 0) FROM (SELECT COUNT(*) c FROM orders WHERE rejected = 0 GROUP BY ulower(title) HAVING COUNT(*) > 1)").fetchone()[0]
    conn.close()
    return render_template("orders.html", orders=rows, meta=meta, q=q,
                           srcs_f=srcs_f, cats_f=cats_f, invest_f=invest_f, auto_f=auto_f,
                           status_f=status_f, budget_only=budget_only, show_rej=show_rej,
                           src_counts=src_counts, src_tree=src_tree, cat_counts=cat_counts,
                           invest_counts=invest_counts, auto_counts=auto_counts,
                           status_counts=status_counts,
                           n_rej=n_rej, n_new=n_new, n_all=n_all, n_dup=n_dup, total=total,
                           dup_only=dup_only, ord_sort=ord_sort,
                           page=page, pages=pages, per_page=per_page,
                           prev_url=page_url(page - 1) if page > 1 else "",
                           next_url=page_url(page + 1) if page < pages else "",
                           act=request.args.get("act", ""),
                           invest_opts=INVEST, auto_opts=AUTOMATION)


@app.route("/orders/settings", methods=["POST"])
def orders_settings():
    per_page = request.form.get("per_page", "300")
    if per_page not in ("1", "10", "50", "100", "300", "1000", "0"):
        per_page = "300"
    ord_sort = request.form.get("sort", "new")
    if ord_sort not in ("new", "old", "title"):
        ord_sort = "new"
    conn = db.get_db()
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('ord_per_page', ?)", (per_page,))
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('ord_sort', ?)", (ord_sort,))
    conn.commit()
    conn.close()
    return redirect(url_for("orders_page"))


@app.route("/orders/<int:oid>/reject", methods=["POST"])
def reject_order(oid):
    conn = db.get_db()
    conn.execute("UPDATE orders SET rejected = 1 WHERE id = ?", (oid,))
    conn.commit()
    conn.close()
    return redirect(url_for("orders_page", act="rejected"))


@app.route("/orders/<int:oid>/restore", methods=["POST"])
def restore_order(oid):
    conn = db.get_db()
    conn.execute("UPDATE orders SET rejected = 0 WHERE id = ?", (oid,))
    conn.commit()
    conn.close()
    return redirect(url_for("orders_page", act="restored", rej=1))


@app.route("/orders/<int:oid>/view", methods=["POST"])
def view_order(oid):
    conn = db.get_db()
    conn.execute("UPDATE orders SET status = 'viewed' WHERE id = ? AND status = 'new'", (oid,))
    conn.commit()
    conn.close()
    return redirect(url_for("orders_page", act="viewed"))


@app.route("/orders/<int:oid>/meta", methods=["POST"])
def order_meta(oid):
    conn = db.get_db()
    conn.execute("UPDATE orders SET cat=?, invest=?, auto=?, status=?, note=? WHERE id=?",
                 (request.form.get("cat", ""), request.form.get("invest", ""),
                  request.form.get("auto", ""), request.form.get("status", "new"),
                  request.form.get("note", "")[:500], oid))
    conn.commit()
    conn.close()
    return redirect(url_for("orders_page", act="meta"))


@app.route("/orders/refresh", methods=["POST"])
def orders_refresh():
    ajax = request.headers.get("X-Requested-With") == "fetch"
    try:
        source, orders = scraper.fetch_orders()
        new = scraper.save_orders(source, orders)
        msg = "OK: «%s», получено %d, новых %d" % (source, len(orders), new)
        scraper.set_kv("orders_last_msg", msg)
        scraper.set_kv("orders_last_error", "")
        if ajax:
            conn = db.get_db()
            total = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
            conn.close()
            return jsonify({"ok": True, "msg": msg, "error": "", "total": total})
    except Exception as e:
        err = str(e)[:300]
        scraper.set_kv("orders_last_msg", "")
        scraper.set_kv("orders_last_error", err)
        if ajax:
            return jsonify({"ok": False, "msg": "", "error": err})
    return redirect(url_for("orders_page"))


@app.route("/vacancies")
def vacancies_page():
    text = request.args.get("text", "").strip()
    area = request.args.get("area", "").strip()
    industry = request.args.get("industry", "").strip()
    areas, industries = scraper.hh_dicts()
    conn = db.get_db()
    meta = {r["k"]: r["v"] for r in conn.execute("SELECT k, v FROM kv").fetchall()}
    n_hh = conn.execute("SELECT COUNT(*) FROM orders WHERE source = 'hh.ru'").fetchone()[0]
    conn.close()
    return render_template("vacancies.html", areas=areas, industries=industries,
                           text=text, area=area, industry=industry, meta=meta, n_hh=n_hh)


@app.route("/vacancies/load", methods=["POST"])
def vacancies_load():
    text = request.form.get("text", "").strip()
    area = request.form.get("area", "").strip()
    industry = request.form.get("industry", "").strip()
    try:
        vacancies = scraper.fetch_hh_vacancies(text=text, area=area, industry=industry)
        new = scraper.save_orders("hh.ru", vacancies)
        flt = ", ".join(x for x in [
            ("\u0442\u0435\u043a\u0441\u0442 \u00ab%s\u00bb" % text) if text else "",
            ("\u0440\u0435\u0433\u0438\u043e\u043d %s" % area) if area else "",
            ("\u0441\u0444\u0435\u0440\u0430 %s" % industry) if industry else "",
        ] if x) or "\u0432\u0441\u0435 \u0432\u0430\u043a\u0430\u043d\u0441\u0438\u0438"
        scraper.set_kv("vac_last_msg", "hh.ru: \u043d\u0430\u0439\u0434\u0435\u043d\u043e %d, \u043d\u043e\u0432\u044b\u0445 %d \u00b7 \u0444\u0438\u043b\u044c\u0442\u0440: %s" % (len(vacancies), new, flt))
        scraper.set_kv("vac_last_error", "")
    except Exception as e:
        scraper.set_kv("vac_last_msg", "")
        scraper.set_kv("vac_last_error", str(e)[:300])
    return redirect(url_for("vacancies_page", text=text, area=area, industry=industry))


@app.route("/gallery")
def gallery():
    conn = db.get_db()
    atts = conn.execute(
        "SELECT a.*, i.title AS idea_title, i.id AS idea_id FROM attachments a "
        "JOIN ideas i ON i.id = a.idea_id ORDER BY a.created_at DESC, a.id DESC").fetchall()
    conn.close()
    return render_template("gallery.html", atts=atts)


@app.route("/import", methods=["GET", "POST"])
def import_ideas():
    result = None
    if request.method == "POST":
        payload = request.form.get("payload", "")
        if not payload and "file" in request.files and request.files["file"].filename:
            payload = request.files["file"].read().decode("utf-8", "replace")
        skip_dupes = request.form.get("skip_dupes") == "on"
        try:
            data = json.loads(payload)
        except Exception as e:
            return render_template("import.html", result={
                "imported": 0, "skipped": 0, "errors": [f"JSON не распарсился: {e}"]})
        if isinstance(data, dict) and "ideas" in data:
            items = data["ideas"]
        elif isinstance(data, list):
            items = data
        else:
            items = [data]

        imported, skipped, errors = 0, 0, []
        conn = db.get_db()
        for it in items:
            title = (it.get("title") or "").strip()
            if not title:
                errors.append("пропущена запись без title")
                continue
            try:
                exists = conn.execute("SELECT id FROM ideas WHERE ulower(title) = ulower(?)",
                                      (title,)).fetchone()
                if exists:
                    skipped += 1
                    continue
                cur = conn.execute(
                    """INSERT INTO ideas(title, slug, summary, type, category, investment, automation,
                                         investment_note, income_forecast, time_to_money, risks)
                       VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (title, "imp-" + uuid.uuid4().hex[:8], it.get("summary", ""),
                     it.get("type", ""), it.get("category", ""), it.get("investment", "none"),
                     it.get("automation", "manual"),
                     it.get("investment_note", ""), it.get("income_forecast", ""),
                     it.get("time_to_money", ""),
                     json.dumps(it.get("risks", []), ensure_ascii=False)))
                iid = cur.lastrowid
                for i, s in enumerate(it.get("steps", []), start=1):
                    conn.execute("INSERT INTO steps(idea_id, ord, title, content) VALUES(?, ?, ?, ?)",
                                 (iid, i, s.get("title", ""), s.get("content", "")))
                for t in it.get("tags", []):
                    tid = get_or_create_tag(conn, t if isinstance(t, str) else t.get("name", ""))
                    if tid:
                        conn.execute("INSERT OR IGNORE INTO idea_tags(idea_id, tag_id) VALUES(?, ?)",
                                     (iid, tid))
                imported += 1
            except Exception as e:
                errors.append(f"{title}: {e}")
        conn.commit()
        conn.close()
        result = {"imported": imported, "skipped": skipped, "errors": errors}
    return render_template("import.html", result=result)


@app.route("/export")
def export_json():
    conn = db.get_db()

    def rows(sql):
        return [dict(r) for r in conn.execute(sql)]

    data = {
        "ideas": rows("SELECT * FROM ideas ORDER BY id"),
        "steps": rows("SELECT * FROM steps ORDER BY idea_id, ord, id"),
        "tags": rows("SELECT * FROM tags ORDER BY id"),
        "idea_tags": rows("SELECT * FROM idea_tags"),
        "labels": rows("SELECT * FROM labels ORDER BY id"),
        "idea_labels": rows("SELECT * FROM idea_labels ORDER BY id"),
        "comments": rows("SELECT * FROM comments ORDER BY id"),
        "attachments": rows("SELECT * FROM attachments ORDER BY id"),
        "idea_versions": rows("SELECT * FROM idea_versions ORDER BY id"),
    }
    conn.close()
    return Response(json.dumps(data, ensure_ascii=False, indent=1, default=str),
                    mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=drmMoneyMaker-export.json"})


@app.route("/uploads/<path:name>")
def uploaded(name):
    safe = os.path.basename(name)
    if safe != name or not re.fullmatch(r"[0-9a-f]{32}\.[A-Za-z0-9]+", safe):
        abort(404)
    return send_from_directory(db.UPLOAD_DIR, safe)


if __name__ == "__main__":
    db.init_db()
    app.run(host=os.environ.get("HOST", "127.0.0.1"),
            port=int(os.environ.get("PORT", "8000")), debug=False)
