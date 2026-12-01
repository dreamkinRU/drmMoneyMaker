import json
import mimetypes
import os
import shutil
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db

HERE = os.path.dirname(os.path.abspath(__file__))
IDEAS_DIR = os.path.join(HERE, "ideas")
FILES_DIR = os.path.join(HERE, "files")

TAG_COLORS = ["#7aa2f7", "#7bc98f", "#e0b25e", "#c792ea", "#f07178", "#5ec8d8", "#e8c07d"]

DEFAULT_LABELS = [
    ("В работе", "#7aa2f7", 0),
    ("В архиве", "#8b93a7", 1),
    ("Отложено", "#e0b25e", 0),
    ("Реализовано", "#7bc98f", 0),
    ("Отклонено", "#e07a7a", 0),
]


def get_or_create_tag(conn, name):
    name = name.strip()
    row = conn.execute("SELECT id FROM tags WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    color = TAG_COLORS[hash(name) % len(TAG_COLORS)]
    cur = conn.execute("INSERT INTO tags(name, color) VALUES(?, ?)", (name, color))
    return cur.lastrowid


def seed():
    db.init_db()
    os.makedirs(db.UPLOAD_DIR, exist_ok=True)
    conn = db.get_db()
    for name, color, arch in DEFAULT_LABELS:
        conn.execute(
            "INSERT OR IGNORE INTO labels(name, color, is_archived) VALUES(?, ?, ?)",
            (name, color, arch),
        )
    count = 0
    for fname in sorted(os.listdir(IDEAS_DIR)):
        if not fname.endswith(".json"):
            continue
        with open(os.path.join(IDEAS_DIR, fname), encoding="utf-8") as f:
            data = json.load(f)
        slug = os.path.splitext(fname)[0]
        if conn.execute("SELECT 1 FROM ideas WHERE slug = ?", (slug,)).fetchone():
            continue
        cur = conn.execute(
            """INSERT INTO ideas(title, slug, summary, type, category, investment, automation,
                                 investment_note, income_forecast, time_to_money, risks)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                data["title"], slug, data.get("summary", ""), data.get("type", ""),
                data.get("category", ""), data.get("investment", "none"),
                data.get("automation", "manual"),
                data.get("investment_note", ""), data.get("income_forecast", ""),
                data.get("time_to_money", ""), json.dumps(data.get("risks", []), ensure_ascii=False),
            ),
        )
        idea_id = cur.lastrowid
        for i, step in enumerate(data.get("steps", []), start=1):
            conn.execute(
                "INSERT INTO steps(idea_id, ord, title, content) VALUES(?, ?, ?, ?)",
                (idea_id, i, step.get("title", ""), step.get("content", "")),
            )
        for tag in data.get("tags", []):
            tid = get_or_create_tag(conn, tag)
            conn.execute("INSERT OR IGNORE INTO idea_tags(idea_id, tag_id) VALUES(?, ?)", (idea_id, tid))
        for att in data.get("attachments", []):
            src = os.path.join(FILES_DIR, att["src"])
            if not os.path.exists(src):
                print("WARN: missing seed file:", src)
                continue
            ext = os.path.splitext(att["src"])[1].lower()
            stored = uuid.uuid4().hex + ext
            shutil.copyfile(src, os.path.join(db.UPLOAD_DIR, stored))
            mime = mimetypes.guess_type(src)[0] or "application/octet-stream"
            conn.execute(
                """INSERT INTO attachments(idea_id, original_name, stored_name, mime, size, caption)
                   VALUES(?, ?, ?, ?, ?, ?)""",
                (idea_id, att["src"], stored, mime, os.path.getsize(src), att.get("caption", "")),
            )
        count += 1
    conn.commit()
    conn.close()
    print(f"Seed complete: {count} new idea(s) inserted.")


if __name__ == "__main__":
    seed()
