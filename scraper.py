import re
import urllib.request
import xml.etree.ElementTree as ET

import db

SOURCES = [
    ("Habr Freelance RSS", "https://freelance.habr.com/tasks/rss", "rss", "https://freelance.habr.com"),
    ("freelansim.ru RSS", "https://freelansim.ru/rss/tasks", "rss", "https://freelansim.ru"),
    ("Habr Freelance лента", "https://freelance.habr.com/tasks", "html", "https://freelance.habr.com"),
    ("freelansim.ru лента", "https://freelansim.ru/tasks", "html", "https://freelansim.ru"),
]

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "text/html, application/rss+xml, application/xml, */*",
    "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
}


def _tag(it, name):
    for ns in ("", "{http://www.w3.org/2005/Atom}"):
        e = it.find(ns + name)
        if e is not None and e.text:
            return e.text.strip()
    return ""


def parse_rss(data, limit=50):
    root = ET.fromstring(data)
    items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    out = []
    for it in items[:limit]:
        title = _tag(it, "title")
        link = _tag(it, "link")
        descr = _tag(it, "description") or _tag(it, "summary") or _tag(it, "content")
        pub = _tag(it, "pubDate") or _tag(it, "published") or _tag(it, "updated")
        if not title or not link:
            continue
        m = re.search(r"бюджет[^<\d]{0,20}\d[^<]{0,60}", descr, re.I)
        budget = m.group(0).strip() if m else ""
        ext = re.sub(r"\D", "", link) or link
        out.append({
            "ext_id": ext[-40:],
            "title": title[:300],
            "url": link[:500],
            "budget": budget[:120],
            "descr": re.sub(r"<[^>]+>", " ", descr)[:1500],
            "published": pub[:40],
        })
    return out


TASK_LINK_RE = re.compile(r'<a[^>]+href="(/tasks/\d+)"[^>]*>(.*?)</a>', re.S | re.I)


def parse_tasks_html(html, base, limit=50):
    out = []
    seen = set()
    for m in TASK_LINK_RE.finditer(html):
        path, inner = m.group(1), m.group(2)
        if path in seen:
            continue
        seen.add(path)
        title = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", inner)).strip()
        if not title:
            continue
        url = base + path if path.startswith("/") else path
        out.append({
            "ext_id": re.sub(r"\D", "", path)[-40:],
            "title": title[:300],
            "url": url[:500],
            "budget": "",
            "descr": "",
            "published": "",
        })
        if len(out) >= limit:
            break
    return out


def fetch_orders(limit=50):
    errors = []
    for name, url, kind, base in SOURCES:
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=25) as r:
                data = r.read()
            if kind == "rss":
                orders = parse_rss(data, limit)
            else:
                orders = parse_tasks_html(data.decode("utf-8", "replace"), base, limit)
            if orders:
                return name, orders
            errors.append("%s: пусто" % name)
        except Exception as e:
            errors.append("%s: %s" % (name, str(e)[:100]))
    raise RuntimeError("; ".join(errors))


def save_orders(source, orders):
    conn = db.get_db()
    new = 0
    for o in orders:
        cur = conn.execute(
            "INSERT OR IGNORE INTO orders(ext_id, source, title, url, budget, descr, published) "
            "VALUES(?, ?, ?, ?, ?, ?, ?)",
            (o["ext_id"], source, o["title"], o["url"], o["budget"], o["descr"], o["published"]))
        new += cur.rowcount
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('orders_source', ?)", (source,))
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('orders_last_fetch', datetime('now'))")
    conn.commit()
    conn.close()
    return new


def set_kv(k, v):
    conn = db.get_db()
    conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES(?, ?)", (k, v))
    conn.commit()
    conn.close()
