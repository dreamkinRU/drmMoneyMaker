import json
import mimetypes
import os
import re
import uuid

from flask import (Flask, abort, redirect, render_template, request,
                   send_from_directory, url_for)

import db
from vocab import INVEST, INVEST_ORDER, TYPES

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024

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


@app.route("/")
def index():
    conn = db.get_db()
    args = request.args
    q = args.get("q", "").strip()
    f_type = args.get("type", "")
    f_cat = args.get("category", "")
    f_inv = args.get("invest", "")
    f_label = args.get("label", "")
    show_arch = args.get("show_archived") == "1"
    sort_key = args.get("sort", "new")
    tag_ids = [int(t) for t in args.getlist("tag") if t.isdigit()]

    where, params = [], []
    if q:
        where.append("(ulower(i.title) LIKE ulower(?) OR ulower(i.summary) LIKE ulower(?) "
                     "OR ulower(i.investment_note) LIKE ulower(?))")
        params += [f"%{q}%"] * 3
    if f_type in TYPES:
        where.append("i.type = ?")
        params.append(f_type)
    if f_cat:
        where.append("i.category = ?")
        params.append(f_cat)
    if f_inv in INVEST:
        where.append("i.investment = ?")
        params.append(f_inv)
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
    sql = "SELECT i.* FROM ideas i"
    group = ""
    if tag_ids:
        sql += " JOIN idea_tags it ON it.idea_id = i.id AND it.tag_id IN (%s)" % ",".join("?" * len(tag_ids))
        join_params += tag_ids
        group = f" GROUP BY i.id HAVING COUNT(DISTINCT it.tag_id) = {len(tag_ids)}"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += group + " ORDER BY " + SORTS.get(sort_key, SORTS["new"])
    ideas = conn.execute(sql, join_params + params).fetchall()

    enriched = []
    for row in ideas:
        tags = conn.execute(
            "SELECT t.id, t.name, t.color FROM tags t JOIN idea_tags it ON it.tag_id = t.id "
            "WHERE it.idea_id = ? ORDER BY t.name", (row["id"],)).fetchall()
        labels = conn.execute(
            "SELECT l.id, l.name, l.color, l.is_archived FROM labels l "
            "JOIN idea_labels il ON il.label_id = l.id WHERE il.idea_id = ? ORDER BY l.name",
            (row["id"],)).fetchall()
        enriched.append((row, tags, labels))

    categories = [r["category"] for r in conn.execute(
        "SELECT DISTINCT category FROM ideas WHERE category <> '' ORDER BY category COLLATE NOCASE")]
    tags_all = conn.execute("SELECT * FROM tags ORDER BY name COLLATE NOCASE").fetchall()
    labels_all = conn.execute("SELECT * FROM labels ORDER BY name COLLATE NOCASE").fetchall()
    total = conn.execute("SELECT COUNT(*) c FROM ideas").fetchone()["c"]
    conn.close()
    return render_template(
        "index.html", ideas=enriched, q=q, f_type=f_type, f_cat=f_cat, f_inv=f_inv,
        f_label=f_label, show_arch=show_arch, sort=sort_key, tag_ids=set(tag_ids),
        categories=categories, tags_all=tags_all, labels_all=labels_all,
        types=TYPES, invest=INVEST, total=total)


@app.route("/idea/<int:idea_id>")
def idea(idea_id):
    conn = db.get_db()
    row = conn.execute("SELECT * FROM ideas WHERE id = ?", (idea_id,)).fetchone()
    if not row:
        abort(404)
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
    comments = conn.execute(
        "SELECT * FROM comments WHERE idea_id = ? ORDER BY created_at DESC, id DESC", (idea_id,)).fetchall()
    attachments = conn.execute(
        "SELECT * FROM attachments WHERE idea_id = ? ORDER BY created_at DESC, id DESC", (idea_id,)).fetchall()
    labels_all = conn.execute("SELECT * FROM labels ORDER BY name COLLATE NOCASE").fetchall()
    conn.close()
    return render_template(
        "idea.html", idea=item, steps=steps, tags=tags, labels_hist=labels_hist,
        current_labels=current_labels, comments=comments, attachments=attachments,
        labels_all=labels_all, types=TYPES, invest=INVEST)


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
            """INSERT INTO ideas(title, slug, summary, type, category, investment,
                                 investment_note, income_forecast, time_to_money, risks)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (title, slug, request.form.get("summary", ""), request.form.get("type", ""),
             request.form.get("category", ""), request.form.get("investment", "none"),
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
    return render_template("new.html", types=TYPES, invest=INVEST)


@app.route("/idea/<int:idea_id>/label", methods=["POST"])
def add_label(idea_id):
    conn = db.get_db()
    if not idea_exists(conn, idea_id):
        abort(404)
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
    if not idea_exists(conn, idea_id):
        abort(404)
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


@app.route("/idea/<int:idea_id>/upload", methods=["POST"])
def upload(idea_id):
    conn = db.get_db()
    if not idea_exists(conn, idea_id):
        abort(404)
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
