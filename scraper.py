import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

import db

SOURCES = [
    ("hh.ru \u2014 API \u0432\u0430\u043a\u0430\u043d\u0441\u0438\u0439", "https://api.hh.ru/vacancies?per_page=100&order_by=published_at", "hh", "https://hh.ru"),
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
    if kind == "hh" or "api.hh.ru" in url:
        return "hh"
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
    if kind == "hh":
        return parse_hh(data, base, limit)
    if kind == "any":
        return parse_any_html(data.decode("utf-8", "replace"), base, limit)
    return parse_tasks_html(data.decode("utf-8", "replace"), base, limit)


def fetch_orders(limit=50):
    results = fetch_all_orders(limit=limit)
    if results:
        return results[0]
    raise RuntimeError("все источники недоступны/пусты")


LAST_ERRORS = []


ANY_LINK_RE = re.compile(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', re.S | re.I)
SKIP_HINTS = ("mailto:", "#", "javascript:", "/login", "/signup", "/privacy", "/terms", "/about", "/help", "/support")


def parse_any_html(html, base, limit=20):
    out = []
    seen = set()
    for m in ANY_LINK_RE.finditer(html):
        url, inner = m.group(1), m.group(2)
        if url in seen or any(h in url.lower() for h in SKIP_HINTS):
            continue
        title = _strip_tags(inner)
        if len(title) < 8:
            continue
        seen.add(url)
        pm = PRICE_RE.search(title)
        out.append({
            "ext_id": re.sub(r"\D", "", url)[-40:] or url,
            "title": title[:300],
            "url": url[:500],
            "budget": (pm.group(1).strip() if pm else "")[:120],
            "descr": "",
            "published": "",
        })
        if len(out) >= limit:
            break
    return out


def fetch_all_orders(limit=50):
    results = []
    errors = []
    candidates = db_sources() + [(n, u, k, b) for n, u, k, b in SOURCES]
    seen_urls = set()
    for name, url, kind, base in candidates:
        if url in seen_urls:
            continue
        seen_urls.add(url)
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=12) as r:
                data = r.read()
        except Exception as e:
            errors.append("%s: %s" % (name, str(e)[:80]))
            continue
        got = []
        for k in dict.fromkeys([kind, "hh", "rss", "tg", "tasks", "any"]):
            try:
                orders = _parse_by(k, data, base, limit)
                if len(orders) > len(got):
                    got = orders
            except Exception:
                pass
        if got:
            results.append((name, got))
        else:
            errors.append("%s: пусто" % name)
    global LAST_ERRORS
    LAST_ERRORS = errors
    if not results:
        raise RuntimeError("; ".join(errors[-6:]))
    return results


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


HH_API = "https://api.hh.ru"
HH_CUR = {"RUR": "\u20bd", "USD": "$", "EUR": "\u20ac", "KZT": "\u20b8", "BYN": "Br", "UAH": "\u20b4"}
HH_FALLBACK_AREAS = [["113", "\u0412\u0441\u044f \u0420\u043e\u0441\u0441\u0438\u044f"], ["1", "\u041c\u043e\u0441\u043a\u0432\u0430"], ["2", "\u0421\u0430\u043d\u043a\u0442-\u041f\u0435\u0442\u0435\u0440\u0431\u0443\u0440\u0433"]]


def hh_get(path, params=None):
    url = HH_API + "/" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=dict(UA, **{"Accept": "application/json, text/html, */*"}))
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode("utf-8"))


HH_VAC_LINK_RE = re.compile(r'<a[^>]+href="(https?://hh\.ru/vacancy/\d+[^"]*)"[^>]*>(.*?)</a>', re.S | re.I)
HH_SALARY_RE = re.compile(r'data-qa="vacancy-serp__vacancy-compensation"[^>]*>(.*?)<', re.S | re.I)


def parse_hh(data, base, limit=50):
    try:
        doc = json.loads(data.decode("utf-8", "replace"))
        if isinstance(doc, dict) and isinstance(doc.get("items"), list):
            return [hh_item_to_order(it) for it in doc["items"][:limit]]
    except ValueError:
        pass
    html = data.decode("utf-8", "replace")
    out = []
    seen = set()
    for m in HH_VAC_LINK_RE.finditer(html):
        url, inner = m.group(1), m.group(2)
        if url in seen:
            continue
        seen.add(url)
        title = _strip_tags(inner)
        if not title:
            continue
        ext = re.sub(r"\D", "", url)[-40:]
        block = html[m.end():m.end() + 2000]
        sm = HH_SALARY_RE.search(block)
        budget = _strip_tags(sm.group(1)) if sm else ""
        out.append({
            "ext_id": ext,
            "title": title[:300],
            "url": url[:500],
            "budget": budget[:120],
            "descr": "",
            "published": "",
        })
        if len(out) >= limit:
            break
    return out


def _flatten_areas(nodes, depth=0, out=None):
    if out is None:
        out = []
    for n in nodes:
        out.append([str(n.get("id", "")), ("\u2014 " * depth) + (n.get("name") or "")])
        if depth < 1:
            _flatten_areas(n.get("areas") or [], depth + 1, out)
    return out


def hh_dicts(max_age=86400):
    conn = db.get_db()
    kv = {r["k"]: r["v"] for r in conn.execute(
        "SELECT k, v FROM kv WHERE k IN ('hh_areas', 'hh_industries', 'hh_dicts_ts')").fetchall()}
    conn.close()
    try:
        ts = float(kv.get("hh_dicts_ts", "0"))
    except ValueError:
        ts = 0.0
    areas = industries = None
    if time.time() - ts < max_age:
        try:
            areas = json.loads(kv.get("hh_areas") or "null")
            industries = json.loads(kv.get("hh_industries") or "null")
        except ValueError:
            areas = industries = None
    if areas is None or industries is None:
        try:
            areas = _flatten_areas(hh_get("areas"))
        except Exception:
            try:
                areas = json.loads(kv.get("hh_areas") or "null") or HH_FALLBACK_AREAS
            except ValueError:
                areas = HH_FALLBACK_AREAS
        try:
            industries = [[str(i.get("id", "")), i.get("name") or ""] for i in hh_get("industries")]
        except Exception:
            try:
                industries = json.loads(kv.get("hh_industries") or "null") or []
            except ValueError:
                industries = []
        conn = db.get_db()
        conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('hh_areas', ?)", (json.dumps(areas),))
        conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('hh_industries', ?)", (json.dumps(industries),))
        conn.execute("INSERT OR REPLACE INTO kv(k, v) VALUES('hh_dicts_ts', ?)", (str(time.time()),))
        conn.commit()
        conn.close()
    return areas, industries


def hh_salary_str(salary):
    if not salary:
        return ""
    cur = HH_CUR.get(salary.get("currency") or "", salary.get("currency") or "")

    def fmt(v):
        return "{:,.0f}".format(v).replace(",", " ") if v else ""
    frm, to = salary.get("from"), salary.get("to")
    if frm and to:
        s = "%s \u2013 %s" % (fmt(frm), fmt(to))
    elif frm:
        s = "\u043e\u0442 %s" % fmt(frm)
    elif to:
        s = "\u0434\u043e %s" % fmt(to)
    else:
        return ""
    return (s + " " + cur).strip()


def hh_item_to_order(it):
    sn = it.get("snippet") or {}
    descr = " \u00b7 ".join(x for x in [_strip_tags(sn.get("requirement") or ""),
                                       _strip_tags(sn.get("responsibility") or "")] if x)
    emp = (it.get("employer") or {}).get("name") or ""
    area = (it.get("area") or {}).get("name") or ""
    head = " \u00b7 ".join(x for x in [emp, area] if x)
    if head:
        descr = head + ("\n" + descr if descr else "")
    return {
        "ext_id": str(it.get("id", "")),
        "title": (it.get("name") or "")[:300],
        "url": (it.get("alternate_url") or "")[:500],
        "budget": hh_salary_str(it.get("salary"))[:120],
        "descr": descr[:1500],
        "published": (it.get("published_at") or "")[:40],
    }


def fetch_hh_vacancies(text="", area="", industry="", per_page=100, max_pages=20, pause=0.15):
    params = {"per_page": per_page, "order_by": "published_at"}
    if text:
        params["text"] = text
    if area:
        params["area"] = area
    if industry:
        params["industry"] = industry
    out = []
    seen = set()
    page = 0
    pages = 1
    while page < pages and page < max_pages:
        params["page"] = page
        data = hh_get("vacancies", params)
        items = data.get("items") or []
        if not items:
            break
        pages = int(data.get("pages") or 1)
        for it in items:
            o = hh_item_to_order(it)
            if o["ext_id"] and o["ext_id"] not in seen:
                seen.add(o["ext_id"])
                out.append(o)
        page += 1
        if page < pages and page < max_pages and pause:
            time.sleep(pause)
    return out
