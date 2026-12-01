import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import db
from vocab import AUTOMATION, INVEST, TYPES

BASE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(BASE, "site")
TEMPLATES = os.path.join(BASE, "site_templates")


def load_data(conn):
    ideas = []
    for row in conn.execute("SELECT * FROM ideas ORDER BY id"):
        i = dict(row)
        i["risks"] = json.loads(i.get("risks") or "[]")
        i["steps"] = [dict(s) for s in conn.execute(
            "SELECT ord, title, content FROM steps WHERE idea_id = ? ORDER BY ord, id", (i["id"],))]
        i["tags"] = [dict(t) for t in conn.execute(
            "SELECT t.name, t.color FROM tags t JOIN idea_tags it ON it.tag_id = t.id "
            "WHERE it.idea_id = ? ORDER BY t.name", (i["id"],))]
        i["labels"] = [dict(l) for l in conn.execute(
            "SELECT DISTINCT l.name, l.color, l.is_archived FROM labels l "
            "JOIN idea_labels il ON il.label_id = l.id WHERE il.idea_id = ? ORDER BY l.name", (i["id"],))]
        i["comments"] = [dict(c) for c in conn.execute(
            "SELECT body, created_at FROM comments WHERE idea_id = ? ORDER BY created_at DESC, id DESC", (i["id"],))]
        i["attachments"] = []
        for a in conn.execute(
                "SELECT original_name, stored_name, mime, size, caption, created_at FROM attachments "
                "WHERE idea_id = ? ORDER BY created_at DESC, id DESC", (i["id"],)):
            a = dict(a)
            a["url"] = "uploads/" + a["stored_name"]
            i["attachments"].append(a)
        ideas.append(i)
    labels = [dict(l) for l in conn.execute("SELECT id, name, color, is_archived FROM labels ORDER BY name")]
    tags = [dict(t) for t in conn.execute("SELECT id, name, color FROM tags ORDER BY name")]
    return {"ideas": ideas, "labels": labels, "tags": tags, "types": TYPES, "invest": INVEST,
            "automation": AUTOMATION}


def export():
    conn = db.get_db()
    data = load_data(conn)
    conn.close()
    if os.path.exists(SITE):
        shutil.rmtree(SITE)
    os.makedirs(os.path.join(SITE, "uploads"))
    shutil.copyfile(os.path.join(BASE, "static", "style.css"), os.path.join(SITE, "style.css"))
    for name in os.listdir(db.UPLOAD_DIR):
        shutil.copyfile(os.path.join(db.UPLOAD_DIR, name), os.path.join(SITE, "uploads", name))
    shutil.copytree(TEMPLATES, SITE, dirs_exist_ok=True)
    with open(os.path.join(SITE, "data.js"), "w", encoding="utf-8") as f:
        f.write("window.DRM_DATA = " + json.dumps(data, ensure_ascii=False) + ";\n")
    with open(os.path.join(TEMPLATES, "idea.html"), encoding="utf-8") as f:
        shell = f.read()
    for i in data["ideas"]:
        with open(os.path.join(SITE, f"idea-{i['id']}.html"), "w", encoding="utf-8") as f:
            f.write(shell.replace("__ID__", str(i["id"])))
    print(f"Static site exported to {SITE}: {len(data['ideas'])} idea pages, "
          f"{len(data['tags'])} tags, {len(data['labels'])} labels")


if __name__ == "__main__":
    export()
