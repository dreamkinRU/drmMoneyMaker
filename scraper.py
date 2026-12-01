import re
import urllib.request
import xml.etree.ElementTree as ET

import db

SOURCES = [
    ("TG-канал @Koteyka_Freelancer (заказы)", "https://t.me/s/Koteyka_Freelancer", "tg", "https://t.me"),
    ("TG-канал @from_home (заказы на дому)", "https://t.me/s/from_home", "tg", "https://t.me"),
    ("Habr Freelance RSS", "https://freelance.habr.com/tasks/rss", "rss", "https://freelance.habr.com"),
    ("freelansim.ru RSS", "https://freelansim.ru/rss/tasks", "rss", "https://freelansim.ru"),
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


TG_MSG_RE = re.compile(
    r'<div class="tgme_widget_message[^"]*"[^>]*data-post="([^"]+)"(.*?)</div>\s*</div>',
    re.S | re.I)
TG_TEXT_RE = re.compile(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', re.S | re.I)
TG_TIME_RE = re.compile(r'<time[^>]+datetime="([^"]+)"', re.I)
PRICE_RE = re.compile(r'((?:до|от|за|бюджет[^.\d]{0,20}|стоимость[^.\d]{0,20}|цена[^.\d]{0,20})?\s*[\d][\d\s]{1,12}\s*(?:₽|руб\.?|рублей|RUB|\$))', re.I)
ORDER_HINT_RE = re.compile(r'(заказ|нужен|нужна|ищу|ищем|требуется|бюджет|цена|стоимость|₽|\$)', re.I)


def _strip_tags(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


def parse_tg_channel(html, base, limit=40):
    out = []
    seen = set()
    for m in TG_MSG_RE.finditer(html):
        post, block = m.group(1), m.group(2)
        if post in seen:
            continue
        tm = TG_TEXT_RE.search(block)
        if not tm:
            continue
        text = _strip_tags(tm.group(1))
        if not text or not ORDER_HINT_RE.search(text):
            continue
        seen.add(post)
        pm = PRICE_RE.search(text)
        budget = pm.group(1).strip() if pm else ""
        dm = TG_TIME_RE.search(block)
        title = text.split("\n")[0][:120] or text[:120]
        out.append({
            "ext_id": re.sub(r"\D", "", post)[-40:],
            "title": title,
            "url": "%s/%s" % (base, post),
            "budget": budget,
            "descr": text[:1500],
            "published": (dm.group(1)[:19] if dm else ""),
        })
        if len(out) >= limit:
            break
    return out


def _base_of(url):
    m = re.match(r"(https?://[^/]+)", url)
    return m.group(1) if m else url


def detect_kind(url, kind=""):
    if kind == "tg-канал" or "t.me/s/" in url:
        return "tg"
    if url.endswith(".xml") or "/rss" in url:
        return "rss"
    if "/tasks" in url:
        return "tasks"
    return "rss"


def db_sources():
    conn = db.get_db()
    rows = conn.execute("SELECT name, url, kind FROM sources WHERE active = 1 ORDER BY name").fetchall()
    conn.close()
    return [(r["name"], r["url"], detect_kind(r["url"], r["kind"]), _base_of(r["url"])) for r in rows]


def _parse_by(kind, data, base, limit):
    if kind == "rss":
        return parse_rss(data, limit)
    if kind == "tg":
        return parse_tg_channel(data.decode("utf-8", "replace"), base, limit)
    return parse_tasks_html(data.decode("utf-8", "replace"), base, limit)


def fetch_orders(limit=50):
    errors = []
    candidates = db_sources() + [(n, u, k, b) for n, u, k, b in SOURCES]
    for name, url, kind, base in candidates:
        kinds = [kind] + [k for k in ("rss", "tg", "tasks") if k != kind][:1]
        for k in kinds:
            try:
                req = urllib.request.Request(url, headers=UA)
                with urllib.request.urlopen(req, timeout=12) as r:
                    data = r.read()
                orders = _parse_by(k, data, base, limit)
                if orders:
                    return name, orders
            except Exception as e:
                errors.append("%s: %s" % (name, str(e)[:80]))
                break
        else:
            errors.append("%s: пусто" % name)
    raise RuntimeError("; ".join(errors[-6:]))


CAT_RULES = [
    ("IT/разработка", r"python|разработ|сайт|программ|код|api|скрипт|парсер|бот|web|php|javascript|java|telegram|telethon|playwright|selenium|приложени[ея]|backend|frontend|devops|sql|баз[аы] данных"),
    ("Дизайн", r"дизайн|логотип|figma|баннер|макет|brand|айдентик|иллюстрац"),
    ("SMM/контент", r"smm|таргет|reels|контент|instagram|insta|посты|соцсет|лента|блогер"),
    ("Тексты/SEO", r"копирайт|тексты|статьи|контент-план|seo|сео|тексты для|рерайт|редактор"),
    ("Видео/монтаж", r"видео|монтаж|youtube|ютуб|шортс|video|motion"),
    ("Доставка/быт", r"достав|курьер|грузоперевоз|переезд|уборка|ремонт|сборка мебели|сантехник|электрик|грузчик"),
    ("Учёба/репетиторство", r"репетитор|уроки|курс|обучени|школьн|студент|диплом|контрольн"),
    ("Маркетплейсы", r"wildberries|ozon|ozon|маркетплейс|карточк[а-я]+ товар|wb\b|wildberries"),
    ("Микрозадачи", r"разметк|аннотац|транскриб|аудио|тестиров|опрос|задач[а-я]+ на толок"),
]
AUTO_RULES = [
    ("auto", r"автомат|бот|скрипт|парсер|автоответ|авто-[а-я]+|без участи|сам [а-я]+ (?:отработа|выполн)|n8n|make\.com|робот"),
    ("semi", r"шаблон|готовый|простой|типовой|однообразн|регулярн|ежедневн|каждый день"),
]
INVEST_RULES = [
    ("mid", r"вложени|залог|за свой сч[её]т|материалы|свои средства|предоплат[аы] (?:материал|закуп)"),
    ("low", r"затраты|расходники|проезд|своя техника"),
]


def classify(text):
    t = (text or "").lower()
    cat = "другое"
    for name, rx in CAT_RULES:
        if re.search(rx, t):
            cat = name
            break
    auto = "manual"
    for name, rx in AUTO_RULES:
        if re.search(rx, t):
            auto = name
            break
    invest = "none"
    for name, rx in INVEST_RULES:
        if re.search(rx, t):
            invest = name
            break
    return cat, invest, auto


def save_orders(source, orders):
    conn = db.get_db()
    new = 0
    for o in orders:
        cat, invest, auto = classify(o["title"] + " " + o["descr"])
        cur = conn.execute(
            "INSERT OR IGNORE INTO orders(ext_id, source, title, url, budget, descr, published, cat, invest, auto) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (o["ext_id"], source, o["title"], o["url"], o["budget"], o["descr"], o["published"],
             cat, invest, auto))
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
