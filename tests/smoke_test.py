import json
import math
import os
import re
import sqlite3
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A
import db


def q1(sql, params=()):
    conn = db.get_db()
    v = conn.execute(sql, params).fetchone()[0]
    conn.close()
    return v


TOTAL = q1("SELECT COUNT(*) FROM ideas")
PAGES = max(1, math.ceil(TOTAL / 24))

c = A.app.test_client()

r = c.get("/health")
assert r.status_code == 200 and r.get_data(as_text=True) == "ok", "health endpoint"
r = c.get("/")
html = r.get_data(as_text=True)
assert r.status_code == 200 and f"Найдено: {TOTAL} · страница 1 из {PAGES}" in html, "index"
assert "irow" in html and "iprev" in html and "Открыть полностью" in html, "master-detail layout"
iid = q1("SELECT MAX(id) FROM ideas")
r = c.get(f"/?sel={iid}")
assert r.status_code == 200 and "iprev" in r.get_data(as_text=True), "sel param preview"
r = c.get("/?sel=999999")
assert r.status_code == 200 and "iprev" in r.get_data(as_text=True), "sel fallback to first row"
assert 'class="logo"' in html and 'aria-label="ideab!"' in html and 'class="g"' in html, "brand svg logo"
assert 'class="hsearch"' in html and 'id="q"' in html, "header search"
assert 'title="Новая идея"' in html and 'title="Импорт идей (JSON)"' in html and 'title="Экспорт JSON"' in html, "icon badges"
hactions = html.split('class="hactions"', 1)[1].split("</nav>", 1)[0]
assert "Теги" not in hactions and "Метки" not in hactions, "no tag/label dropdowns in header"
assert 'href="/tags"' in html and 'href="/labels"' in html, "tag/label editor links in footer"
assert 'class="dd"' in html and "dd:hover" not in html, "hover dropdowns markup"
assert 'onchange="applyFilters(this.form)"' in html, "ajax autosubmit"
assert 'id="dynamic"' in html and 'id="chips-row"' in html and 'id="filterbar"' in html, "ajax zones"
assert 'data-ajax' in html and 'id="fbtn-type"' in html, "ajax links + sync buttons"
assert "Фильтры не применены" in html, "empty chips row placeholder"
js = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static", "app.js"), encoding="utf-8").read()
assert "applyFilters" in js and "DOMParser" in js, "ajax js"
assert ">Найти<" not in html, "no submit button"
assert 'id="modal-labels"' in html and 'data-modal-open="modal-labels"' in html, "labels modal"
assert 'title="Сначала новые"' in html and 'title="По вложениям"' in html, "sort icons in modal"
assert "Не в архиве" in html and 'href="/?label=archived"' in html, "modal label items"
assert 'href="/?sort=title"' in html, "sort icon link"
tid = q1("SELECT id FROM tags ORDER BY id LIMIT 1")
tname = q1("SELECT name FROM tags WHERE id = ?", (tid,))
r = c.get(f"/?type=freelance&tag={tid}")
h2 = r.get_data(as_text=True)
assert "Фриланс ✕" in h2 and f"#{tname} ✕" in h2, "applied filter chips"
assert "Сброс ✕" in h2 and "Метка: все ▾" in h2, "reset chip + label button"
assert f'href="/?tag={tid}"' in h2, "chip removes only its own param"

fl_none = q1("SELECT COUNT(*) FROM ideas WHERE type='freelance' AND investment='none'")
r = c.get("/?type=freelance&invest=none")
assert r.status_code == 200 and f"Найдено: {fl_none} ·" in r.get_data(as_text=True), "type+invest filter"

fl_multi = q1("SELECT COUNT(*) FROM ideas WHERE type IN ('freelance','business')")
r = c.get("/?type=freelance&type=business")
assert f"Найдено: {fl_multi} ·" in r.get_data(as_text=True), "multi-select type"
r = c.get("/")
assert "irow-sub" in r.get_data(as_text=True), "row badges present"
css = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static", "style.css"), encoding="utf-8").read()
assert "::-webkit-scrollbar" in css, "styled scrollbar"
assert "dd:focus-within" not in css, "dropdowns are hover-only"
assert html.count('class="dd-menu') >= 7, "hover menus: filterbar 6 + update tooltip 1"
assert 'name="type" value="freelance"' in r.get_data(as_text=True), "type checkbox dropdown"

q = "копирайтинг"
exp = q1("""SELECT COUNT(*) FROM ideas i WHERE (ulower(i.title) LIKE ? OR ulower(i.summary) LIKE ?
             OR ulower(i.investment_note) LIKE ?) OR EXISTS (SELECT 1 FROM steps s WHERE s.idea_id = i.id
             AND (ulower(s.title) LIKE ? OR ulower(s.content) LIKE ?))""",
          tuple([f"%{q}%"] * 5))
r = c.get("/?q=" + urllib.parse.quote(q))
assert f"Найдено: {exp} ·" in r.get_data(as_text=True), "search"

q2 = "пиксель"
exp2 = q1("""SELECT COUNT(*) FROM ideas i WHERE EXISTS (SELECT 1 FROM steps s WHERE s.idea_id = i.id
             AND (ulower(s.title) LIKE ? OR ulower(s.content) LIKE ?))""", (f"%{q2}%", f"%{q2}%"))
r = c.get("/?q=" + urllib.parse.quote(q2))
assert f"Найдено: {exp2} ·" in r.get_data(as_text=True) and exp2 >= 1, "search inside steps"

r = c.get("/?page=2")
assert r.status_code == 200 and f"страница 2 из {PAGES}" in r.get_data(as_text=True), "pagination"

exp_auto = q1("SELECT COUNT(*) FROM ideas WHERE automation='auto'")
r = c.get("/?automation=auto")
m = re.search("Найдено: (\\d+)", r.get_data(as_text=True))
assert r.status_code == 200 and m and int(m.group(1)) == exp_auto, "automation filter"

r = c.get("/idea/1")
assert r.status_code == 200 and 'class="step"' in r.get_data(as_text=True), "idea page"

# edit idea
r = c.post("/idea/1/edit", data={
    "title": "Копирайтинг для малого бизнеса (ред.)", "summary": "s", "type": "freelance",
    "category": "Тексты", "investment": "none", "automation": "semi", "investment_note": "",
    "income_forecast": "", "time_to_money": "", "risks": "риск1\nриск2"})
assert r.status_code == 302, "edit"
r = c.get("/idea/1")
html = r.get_data(as_text=True)
assert "(ред.)" in html and "риск1" in html and "риск2" in html and "Полуавтомат" in html, "edit applied + automation badge"
c.post("/idea/1/edit", data={
    "title": "Копирайтинг для малого бизнеса",
    "summary": "Писать тексты для сайтов, карточек товаров, рассылок и соцсетей. Старт с нуля, нужен только ноутбук и время.",
    "type": "freelance", "category": "Тексты", "investment": "none", "automation": "manual",
    "investment_note": "Только время; можно начать с телефона",
    "income_forecast": "15 000 – 60 000 ₽/мес при 2–3 постоянных заказчиках",
    "time_to_money": "2–6 недель",
    "risks": "Сильный демпинг на биржах на старте\nДолгая раскачка без портфолио\nНедобросовестные заказчики — берите предоплату 50%"})

# step add / move / delete
r = c.post("/idea/1/step", data={"title": "временный шаг", "content": "x"})
assert r.status_code == 302
r = c.get("/idea/1")
assert "временный шаг" in r.get_data(as_text=True), "step added"
sid = q1("SELECT id FROM steps WHERE title='временный шаг'")
r = c.post(f"/step/{sid}/move", data={"dir": "up"})
assert r.status_code == 302, "move step"
r = c.post(f"/step/{sid}/delete")
assert r.status_code == 302, "delete step"
r = c.get("/idea/1")
assert "временный шаг" not in r.get_data(as_text=True), "step deleted"

# step done toggle: галочка в превью и на странице идеи
sid3 = q1("SELECT id FROM steps WHERE idea_id = 3 ORDER BY ord, id LIMIT 1")
r = c.post(f"/step/{sid3}/toggle")
assert r.status_code == 302 and q1("SELECT done FROM steps WHERE id = ?", (sid3,)) == 1, "step toggle on"
r = c.get("/idea/3")
assert "step done" in r.get_data(as_text=True), "done class on idea page"
r = c.get(f"/?sel={iid}")
assert "mini-steps" in r.get_data(as_text=True), "preview steps block"
r = c.post(f"/step/{sid3}/toggle")
assert q1("SELECT done FROM steps WHERE id = ?", (sid3,)) == 0, "step toggle off"

# archive toggle
r = c.post("/idea/2/archive")
assert r.status_code == 302
r = c.get("/")
assert f"Найдено: {TOTAL - 1} ·" in r.get_data(as_text=True), "archive hides"
r = c.get("/?label=archived")
assert "Найдено: 1 ·" in r.get_data(as_text=True), "archived filter"
r = c.post("/idea/2/archive")
assert r.status_code == 302
r = c.get("/")
assert f"Найдено: {TOTAL} ·" in r.get_data(as_text=True), "unarchive"

# label with comment
r = c.post("/idea/1/label", data={"label_id": "1", "comment": "ci smoke"})
assert r.status_code == 302
r = c.get("/idea/1")
assert "ci smoke" in r.get_data(as_text=True), "label comment"

# tags / labels / gallery pages
for path, word in [("/tags", "Теги"), ("/labels", "Метки"), ("/gallery", "Галерея")]:
    r = c.get(path)
    assert r.status_code == 200 and word in r.get_data(as_text=True), path
r = c.post("/labels/create", data={"name": "ci-метка", "color": "#123456"})
assert r.status_code == 302
r = c.get("/labels")
assert "ci-метка" in r.get_data(as_text=True), "label created"

# export
r = c.get("/export")
assert r.status_code == 200
data = json.loads(r.get_data(as_text=True))
assert len(data["ideas"]) == TOTAL and len(data["steps"]) > 200, "export"
assert "idea_versions" in data and "automation" in data["ideas"][0], "export fields"

# versions: edit creates a snapshot
n0 = q1("SELECT COUNT(*) FROM idea_versions WHERE idea_id = 1")
c.post("/idea/1/edit", data={
    "title": "Копирайтинг для малого бизнеса", "summary": "s2", "type": "freelance",
    "category": "Тексты", "investment": "none", "automation": "manual",
    "investment_note": "", "income_forecast": "", "time_to_money": "", "risks": ""})
n1 = q1("SELECT COUNT(*) FROM idea_versions WHERE idea_id = 1")
assert n1 == n0 + 1, "version snapshot on edit"
r = c.get("/idea/1")
assert "История изменений" in r.get_data(as_text=True), "versions block"
c.post("/idea/1/edit", data={
    "title": "Копирайтинг для малого бизнеса",
    "summary": "Писать тексты для сайтов, карточек товаров, рассылок и соцсетей. Старт с нуля, нужен только ноутбук и время.",
    "type": "freelance", "category": "Тексты", "investment": "none", "automation": "manual",
    "investment_note": "Только время; можно начать с телефона",
    "income_forecast": "15 000 – 60 000 ₽/мес при 2–3 постоянных заказчиках",
    "time_to_money": "2–6 недель", "risks": "x"})

# import: 1 new + 1 duplicate by title
payload = json.dumps([
    {"title": "CI импорт тест", "summary": "s", "type": "side", "category": "Тест",
     "investment": "none", "automation": "semi", "steps": [{"title": "шаг", "content": "c"}],
     "tags": ["ci-import"]},
    {"title": "Копирайтинг для малого бизнеса", "summary": "dupe"},
])
r = c.post("/import", data={"payload": payload, "skip_dupes": "on"})
html = r.get_data(as_text=True)
assert r.status_code == 200 and "Импортировано: <b>1</b>" in html and "пропущено дубликатов: <b>1</b>" in html, "import dedup"
r = c.get("/")
assert f"Найдено: {TOTAL + 1} ·" in r.get_data(as_text=True), "count after import"
new_id = q1("SELECT id FROM ideas WHERE title = 'CI импорт тест'")
r = c.post(f"/idea/{new_id}/delete")
assert r.status_code == 302
r = c.get("/")
assert f"Найдено: {TOTAL} ·" in r.get_data(as_text=True), "count after cleanup"

r = c.get("/idea/999")
assert r.status_code == 404, "404"

# update button + hover tooltip in header, JSON API
assert 'id="upd-btn"' in html and 'id="upd-tip"' in html and 'id="upd-form"' in html, "update button + tooltip in header"
r = c.get("/update", headers={"X-Requested-With": "fetch"})
udata = json.loads(r.get_data(as_text=True))
assert r.status_code == 200 and "local" in udata["st"] and "behind" in udata["st"], "update status json (ajax)"
r = c.get("/update")
assert r.status_code == 302, "update GET non-ajax redirects to index"
r = c.post("/update", headers={"X-Requested-With": "fetch"})
udata = json.loads(r.get_data(as_text=True))
assert r.status_code == 200 and udata["launched"] is False and "st" in udata, "update POST json (no launch off Windows)"
r = c.post("/update")
assert r.status_code == 200 and "актуальна" in r.get_data(as_text=True), "update POST non-ajax returns html page, not raw json"
r = c.get("/static/app.js")
assert r.headers.get("Cache-Control") == "no-store", "static no-store"
ulog = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "update.log"), encoding="utf-8").read()
assert "POST /update" in ulog, "update.log written"

# zip-fallback sync_tree: skips data/uploads/.git/logs/.db/.bat, copies the rest
import tempfile
with tempfile.TemporaryDirectory() as td:
    src = os.path.join(td, "src"); dst = os.path.join(td, "dst")
    os.makedirs(os.path.join(src, "data")); os.makedirs(os.path.join(src, "templates")); os.makedirs(os.path.join(src, ".git"))
    open(os.path.join(src, "app.py"), "w").write("# new")
    open(os.path.join(src, "templates", "x.html"), "w").write("x")
    open(os.path.join(src, "data", "app.db"), "w").write("db")
    open(os.path.join(src, ".git", "config"), "w").write("g")
    open(os.path.join(src, "update.bat"), "w").write("bat")
    open(os.path.join(src, "app.log"), "w").write("log")
    n = A.sync_tree(src, dst)
    assert n == 2 and open(os.path.join(dst, "app.py")).read() == "# new", "sync_tree copies code"
    assert not os.path.exists(os.path.join(dst, "data")) and not os.path.exists(os.path.join(dst, ".git")), "sync_tree skips data/.git"
    assert not os.path.exists(os.path.join(dst, "update.bat")) and not os.path.exists(os.path.join(dst, "app.log")), "sync_tree skips bat/log"
assert "upd-form" in js, "ajax update js"
assert "app.js?v=" in html and "style.css?v=" in html, "static cache-busting by version"

# sources registry
r = c.get("/sources")
html = r.get_data(as_text=True)
assert r.status_code == 200 and "Источники" in html, "sources page"
n_src0 = q1("SELECT COUNT(*) FROM sources")
assert n_src0 >= 50, "default sources seeded (job-focused list)"
assert q1("SELECT COUNT(*) FROM sources WHERE url IN ('https://aliexpress.ru', 'https://zakupki.gov.ru', 'https://www.upwork.com', 'https://www.avito.ru', 'https://www.fiverr.com')") == 0, "non-job sources removed"
r = c.post("/sources", data={"name": "ci-источник", "url": "https://example.com/ci", "note": "smoke", "kind": "биржа", "active": "on"})
assert r.status_code == 302
html = c.get("/sources").get_data(as_text=True)
assert "ci-источник" in html and "https://example.com/ci" in html, "source added"
sid = q1("SELECT id FROM sources WHERE url = 'https://example.com/ci'")
assert q1("SELECT last_checked FROM sources WHERE id = ?", (sid,)) is None, "not checked yet"
r = c.post(f"/sources/{sid}/check")
assert r.status_code == 302
assert q1("SELECT last_checked FROM sources WHERE id = ?", (sid,)) is not None, "last_checked set"
r = c.post(f"/sources/{sid}/edit", data={"name": "ci-источник-2", "url": "https://example.com/ci", "note": "n2", "kind": "тендер"})
assert q1("SELECT name FROM sources WHERE id = ?", (sid,)) == "ci-источник-2", "source name edited"
assert q1("SELECT kind FROM sources WHERE id = ?", (sid,)) == "тендер", "source kind edited"
assert q1("SELECT active FROM sources WHERE id = ?", (sid,)) == 0, "edit without active resets to 0"
r = c.post(f"/sources/{sid}/toggle")
assert q1("SELECT active FROM sources WHERE id = ?", (sid,)) == 1, "source toggled on"
r = c.get("/sources?q=ci-источник&kind=тендер&checked=yes&active=yes")
h2 = r.get_data(as_text=True)
assert "ci-источник-2" in h2, "sources filters work"
r = c.post("/sources/settings", data={"compact": "on", "cols": ["url", "actions"]})
assert q1("SELECT v FROM kv WHERE k = 'src_compact'") == "1", "settings saved"
assert q1("SELECT v FROM kv WHERE k = 'src_cols'") == "url,actions", "cols saved"
r = c.post(f"/sources/{sid}/delete")
assert r.status_code == 302
assert q1("SELECT COUNT(*) FROM sources") == n_src0, "source deleted"
r = c.get("/sources")
shtml = r.get_data(as_text=True)
assert 'src-stats' in shtml and 'pagination' in shtml, "corporate sources panel: stats + pagination"
r = c.get("/sources?sort=name&dir=desc")
assert r.status_code == 200 and 'th-sort sorted' in r.get_data(as_text=True), "sortable columns"
r = c.get("/sources?page=2")
assert r.status_code == 200 and "стр. 2 из" in r.get_data(as_text=True), "pagination page 2"

# orders tab (real exchange feed)
import scraper as S
assert 'href="/orders"' in html, "orders tab in header"
assert html.count('href="/orders"') >= 2, "orders link in header and footer"
assert "position: fixed" in css and "padding-bottom" in css, "footer always visible"
r = c.get("/orders")
ohtml = r.get_data(as_text=True)
assert r.status_code == 200 and "Заказы" in ohtml, "orders page"
assert 'class="oftree' in ohtml and 'class="orders-layout"' in ohtml, "orders variant-5 layout (tree + feed)"
S.save_orders("ci-test", [{"ext_id": "ci1", "title": "CI тестовый заказ", "url": "https://example.com/o/1",
                           "budget": "бюджет: 5000 руб", "descr": "описание заказа", "published": ""}])
r = c.get("/orders")
assert "CI тестовый заказ" in r.get_data(as_text=True), "order shown"
r = c.get("/orders?q=тестовый")
assert "CI тестовый заказ" in r.get_data(as_text=True), "orders q filter"
oid = q1("SELECT id FROM orders WHERE title = 'CI тестовый заказ'")
r = c.post(f"/orders/{oid}/reject")
assert r.status_code == 302 and r.headers.get("Location", "").endswith("act=rejected"), "reject redirect"
assert q1("SELECT rejected FROM orders WHERE id = ?", (oid,)) == 1, "order rejected"
assert "CI тестовый заказ" not in c.get("/orders").get_data(as_text=True), "rejected hidden"
assert "CI тестовый заказ" in c.get("/orders?rej=1").get_data(as_text=True), "rejected shown with rej=1"
r = c.post(f"/orders/{oid}/restore")
assert q1("SELECT rejected FROM orders WHERE id = ?", (oid,)) == 0, "order restored"
# order shelves: classify + meta + filters
cat, inv, aut = S.classify("Нужен бот для автоответов в telegram, бюджет 50 000 ₽, шаблоны готовые")
assert cat == "IT/разработка" and aut in ("auto", "semi") and inv in ("none", "low"), "classify order"
r = c.post(f"/orders/{oid}/meta", data={"cat": "SMM/контент", "invest": "low", "auto": "semi", "status": "viewed", "note": "моя заметка"})
assert r.status_code == 302
assert q1("SELECT cat FROM orders WHERE id = ?", (oid,)) == "SMM/контент", "meta cat saved"
assert q1("SELECT status FROM orders WHERE id = ?", (oid,)) == "viewed", "status saved"
assert q1("SELECT note FROM orders WHERE id = ?", (oid,)) == "моя заметка", "note saved"
r = c.get("/orders?cat=" + urllib.parse.quote("SMM/контент"))
assert "CI тестовый заказ" in r.get_data(as_text=True), "cat filter"
r = c.get("/orders?auto=semi&status=viewed")
assert "CI тестовый заказ" in r.get_data(as_text=True), "auto+status filter"
r = c.get("/orders?cat=" + urllib.parse.quote("SMM/контент") + "&cat=IT")
assert "CI тестовый заказ" in r.get_data(as_text=True), "multi-cat filter"
assert 'class="ocard' in r.get_data(as_text=True), "order cards in feed"
r = c.post(f"/orders/{oid}/view")
assert q1("SELECT status FROM orders WHERE id = ?", (oid,)) == "viewed", "view keeps viewed"
r = c.post("/orders/refresh")
assert r.status_code == 302, "orders refresh redirects even if network fails"
r = c.post("/orders/refresh", headers={"X-Requested-With": "fetch"})
odata = json.loads(r.get_data(as_text=True))
assert r.status_code == 200 and "ok" in odata and "error" in odata, "orders refresh ajax json"
r = c.get("/orders")
assert r.status_code == 200, "orders page after refresh"
assert 'id="toasts"' in html and "toast" in js and 'id="orders-refresh-form"' in c.get("/orders").get_data(as_text=True), "toasts wired"
tg = ('<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="Koteyka_Freelancer/777">'
      '<div class="tgme_widget_message_text">Ищу SMM-специалиста, бюджет 40 000 ₽, срочно</div>'
      '<time datetime="2026-12-01T10:00:00+03:00"></time></div></div>'
      '<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="Koteyka_Freelancer/778">'
      '<div class="tgme_widget_message_text">просто болтовня без заказа</div></div></div>')
tgo = S.parse_tg_channel(tg, "https://t.me")
assert len(tgo) == 1 and tgo[0]["ext_id"] == "777" and "40 000" in tgo[0]["budget"] and tgo[0]["url"].endswith("/Koteyka_Freelancer/777"), "tg channel parser"

# hh.ru: вакансии идут в общий поток /orders через источник hh.ru (без отдельного раздела)
assert S.detect_kind("https://api.hh.ru/vacancies") == "hh", "detect_kind hh"
assert any(k == "hh" for _, _, k, _ in S.SOURCES), "hh.ru API in default sources"
r = c.get("/vacancies")
assert r.status_code == 404, "separate /vacancies section removed"
assert 'href="/vacancies"' not in c.get("/").get_data(as_text=True), "no vacancies link in nav"
doc = {"items": [{"id": 123, "name": "Dev", "alternate_url": "https://hh.ru/vacancy/123",
                  "salary": {"from": 5000, "to": None, "currency": "USD"},
                  "snippet": {"requirement": "py"}, "employer": {"name": "X"},
                  "area": {"name": "MSK"}, "published_at": "2026-12-01"}]}
o = S.parse_hh(json.dumps(doc).encode(), "https://hh.ru", 10)
assert o[0]["title"] == "Dev" and o[0]["ext_id"] == "123" and o[0]["budget"] == "от 5 000 $", "parse_hh JSON API"
hh_html = '<a href="https://hh.ru/vacancy/777" data-qa="vacancy-serp__vacancy-title">Designer</a><span data-qa="vacancy-serp__vacancy-compensation">от 100 000 ₽</span>'
o2 = S.parse_hh(hh_html.encode(), "https://hh.ru", 10)
assert o2[0]["title"] == "Designer" and o2[0]["budget"] == "от 100 000 ₽" and o2[0]["url"].endswith("/777"), "parse_hh HTML fallback"

calls = []
def fake_hh_get(path, params=None):
    calls.append(dict(params or {}))
    page = (params or {}).get("page", 0)
    n = 100 if page < 2 else 50
    return {"found": 250, "pages": 3, "page": page, "per_page": 100,
            "items": [{"id": page * 100 + i, "name": "Вакансия %d" % (page * 100 + i),
                       "alternate_url": "https://hh.ru/vacancy/%d" % (page * 100 + i),
                       "salary": {"from": 100000, "to": None, "currency": "RUR"},
                       "snippet": {"requirement": "<highlighttext>python</highlighttext>", "responsibility": "кодить"},
                       "employer": {"name": "ООО Тест"}, "area": {"name": "Москва"},
                       "published_at": "2026-12-01T10:00:00+0300"} for i in range(n)]}
orig_hh_get = S.hh_get
S.hh_get = fake_hh_get
try:
    vs = S.fetch_hh_vacancies(text="python", area="1", industry="1.1", pause=0)
finally:
    S.hh_get = orig_hh_get
assert len(vs) == 250, "all pages fetched, not just the first 20"
assert [c2.get("page") for c2 in calls] == [0, 1, 2], "pages 0..2 requested"
assert calls[0].get("per_page") == 100 and calls[0].get("area") == "1" and calls[0].get("industry") == "1.1", "filters passed to hh API"
v0 = vs[0]
assert v0["budget"] == "от 100 000 ₽" and "ООО Тест" in v0["descr"] and "<" not in v0["descr"], "hh item mapping"
conn = db.get_db()
conn.execute("DELETE FROM orders WHERE source='hh.ru' AND ext_id IN ('0','1','2','3','4')")
conn.commit()
conn.close()
n_hh0 = q1("SELECT COUNT(*) FROM orders WHERE source='hh.ru'")
S.save_orders("hh.ru", vs[:5])
assert q1("SELECT COUNT(*) FROM orders WHERE source='hh.ru'") == n_hh0 + 5, "hh vacancies land in orders feed"
r = c.get("/orders?src=hh.ru")
assert "Вакансия 0" in r.get_data(as_text=True), "hh vacancies visible in /orders"

# orders nav: full source tree (incl. zero-count) + per_page/pagination
conn = db.get_db()
conn.execute("INSERT OR IGNORE INTO sources(name, url, note, kind, active) VALUES('ci-zero-src', 'https://example.com/zs', '', 'биржа', 1)")
conn.commit()
conn.close()
r = c.get("/orders")
h = r.get_data(as_text=True)
assert "ci-zero-src" in h, "zero-count source listed in orders tree"
assert "hh.ru" in h, "source with orders listed in tree"
n_ord = q1("SELECT COUNT(*) FROM orders WHERE rejected = 0")
r = c.post("/orders/settings", data={"per_page": "1"})
assert r.status_code == 302 and q1("SELECT v FROM kv WHERE k = 'ord_per_page'") == "1", "ord_per_page=1 saved"
r = c.get("/orders")
h = r.get_data(as_text=True)
exp_pages = max(1, n_ord)
assert ("стр. 1 из %d" % exp_pages) in h, "orders pagination header"
assert h.count('class="ocard panel') == 1, "per_page=1 shows exactly one card"
r = c.get("/orders?src=hh.ru")
h2 = r.get_data(as_text=True)
import re as _re
m2 = _re.search(r'href="(/orders\?[^"]*page=2[^"]*)"', h2)
assert m2 and "src=hh.ru" in m2.group(1), "pagination links keep filters"
r = c.get("/orders?page=2")
assert "стр. 2 из" in r.get_data(as_text=True), "orders page 2"
r = c.post("/orders/settings", data={"per_page": "0"})
assert q1("SELECT v FROM kv WHERE k = 'ord_per_page'") == "0", "ord_per_page=all saved"
h = c.get("/orders").get_data(as_text=True)
assert ("показано %d из %d" % (n_ord, n_ord)) in h, "per_page=0 shows all orders, no pagination"
assert "стр. 1 из" not in h, "no pagination when all shown"
c.post("/orders/settings", data={"per_page": "300"})
conn = db.get_db()
conn.execute("DELETE FROM sources WHERE url = 'https://example.com/zs'")
conn.commit()
conn.close()

# version compare: intuitive field-by-field diff
vid = q1("SELECT id FROM idea_versions WHERE idea_id = 1 ORDER BY id DESC LIMIT 1")
r = c.get("/idea/1")
assert 'action="/idea/1/compare"' in r.get_data(as_text=True), "compare form on idea page"
r = c.get(f"/idea/1/compare?v1={vid}&v2=0")
h = r.get_data(as_text=True)
assert r.status_code == 200 and "Сравнение деталей" in h, "compare page"
assert "<del>" in h and "<ins>" in h, "inline diff markers rendered"
assert "cmp-changed" in h, "changed rows highlighted"
assert "Изменённых полей:" in h, "changed counter"
r = c.get(f"/idea/1/compare?v1={vid}&v2={vid}")
assert "Версии идентичны" in r.get_data(as_text=True), "identical versions message"
r = c.get("/idea/1/compare?v1=999999")
assert r.status_code == 404, "unknown version 404"

# sources: existence + validation + test-load; orders: dup check + sort setting
r = c.post("/sources", data={"name": "dup-hh", "url": "https://hh.ru", "note": "", "kind": "вакансии", "active": "on"})
assert r.status_code == 302 and "msg=" in r.headers.get("Location", ""), "duplicate source redirects with msg"
h = c.get(r.headers["Location"]).get_data(as_text=True)
assert "уже существует" in h, "duplicate URL message shown"
r = c.post("/sources", data={"name": "bad-url", "url": "ftp://x", "note": "", "kind": "", "active": "on"})
h = c.get(r.headers["Location"]).get_data(as_text=True)
assert "Некорректный URL" in h, "invalid URL message shown"
assert q1("SELECT COUNT(*) FROM sources WHERE url = 'ftp://x'") == 0, "invalid URL not saved"
sid2 = q1("SELECT id FROM sources WHERE url = 'https://hh.ru'")
r = c.post(f"/sources/{sid2}/test")
assert r.status_code == 302, "test-load redirects"
row = db.get_db().execute("SELECT last_test, last_test_n, last_test_err FROM sources WHERE id = ?", (sid2,)).fetchone()
assert row["last_test"] is not None and (row["last_test_n"] or 0) >= 0 and row["last_test_err"] is not None, "test-load result stored"
h = c.get("/sources").get_data(as_text=True)
assert "Тест загрузки" in h and 'name="orders_fetch_limit"' in h and 'name="orders_auto"' in h, "sources settings extended"
r = c.post("/sources/settings", data={"orders_fetch_limit": "100", "orders_auto": "1", "cols": ["url", "actions"]})
assert q1("SELECT v FROM kv WHERE k = 'orders_fetch_limit'") == "100", "fetch limit saved"
assert q1("SELECT v FROM kv WHERE k = 'orders_auto'") == "1", "auto-fetch saved"

# orders: duplicates across sources
S.save_orders("ci-dup-a", [{"ext_id": "d1", "title": "CI дубль-заказ", "url": "https://example.com/d1", "budget": "", "descr": "x", "published": ""}])
S.save_orders("ci-dup-b", [{"ext_id": "d1", "title": "CI дубль-заказ", "url": "https://example.com/d2", "budget": "", "descr": "y", "published": ""}])
h = c.get("/orders").get_data(as_text=True)
assert "дубл" in h, "dup counter in orders header"
assert 'name="dup"' in h, "dup filter checkbox"
h = c.get("/orders?dup=1").get_data(as_text=True)
assert h.count("CI дубль-заказ") >= 2, "dup filter shows both copies"
h = c.get("/orders").get_data(as_text=True)
assert "CI дубль-заказ" in h and h.count("CI дубль-заказ") >= 2, "dup orders visible by default"
# sort setting
r = c.post("/orders/settings", data={"per_page": "300", "sort": "old"})
assert q1("SELECT v FROM kv WHERE k = 'ord_sort'") == "old", "ord_sort saved"
h = c.get("/orders").get_data(as_text=True)
assert 'name="sort"' in h, "sort select in orders settings"
c.post("/orders/settings", data={"per_page": "300", "sort": "new"})

# kind badge = toggle filter link on /sources
c.post("/sources/settings", data={"cols": ["kind", "url", "note", "checked", "test", "active", "actions"]})
r = c.get("/sources")
h = r.get_data(as_text=True)
assert 'class="badge kind-link' in h, "kind badges are filter links"
m = re.search(r'href="(/sources\?[^"]*kind=[^"]*)"', h)
assert m and "kind=" in m.group(1), "kind link present"
r = c.get("/sources?kind=" + urllib.parse.quote("tg-канал"))
h = r.get_data(as_text=True)
assert "tg-канал" in h and 'kind-link on' in h, "kind filter active state"
assert "Kwork" not in h, "only tg-канал sources shown"
r = c.get("/sources")
assert "99designs" in r.get_data(as_text=True), "toggle off shows all (page 1)"
# fetch_all_orders: aggregates from every source
orig_fao = S.fetch_all_orders
def fake_fao(limit=50):
    return [("src-a", [{"ext_id": "x1", "title": "A1", "url": "https://a/1", "budget": "", "descr": "", "published": ""}]),
            ("src-b", [{"ext_id": "y1", "title": "B1", "url": "https://b/1", "budget": "", "descr": "", "published": ""}])]
S.fetch_all_orders = fake_fao
try:
    r = c.post("/orders/refresh")
finally:
    S.fetch_all_orders = orig_fao
assert r.status_code == 302, "refresh with multi-source"
assert q1("SELECT COUNT(*) FROM orders WHERE source='src-a' AND ext_id='x1'") == 1, "order from src-a saved"
assert q1("SELECT COUNT(*) FROM orders WHERE source='src-b' AND ext_id='y1'") == 1, "order from src-b saved"
msg = q1("SELECT v FROM kv WHERE k = 'orders_last_msg'")
assert "источников 2" in msg, "aggregated multi-source message: " + msg
# broken sources pruned
assert q1("SELECT COUNT(*) FROM sources WHERE url IN ('https://job-mo.ru', 'https://vc.ru/job')") == 0, "broken URLs removed"

# fetch_all_orders: one HTTP request per source, all parsers on same data
req_count = {}
class FakeResp:
    def __init__(self, data): self._d = data
    def read(self): return self._d
    def __enter__(self): return self
    def __exit__(self, *a): return False
def fake_urlopen(req, timeout=0):
    url = req.full_url if hasattr(req, "full_url") else req
    req_count[url] = req_count.get(url, 0) + 1
    if "t.me/s/" in url:
        return FakeResp(('<div class="tgme_widget_message_wrap"><div class="tgme_widget_message" data-post="ch/1">'
                         '<div class="tgme_widget_message_text">Нужен сайт, бюджет 50 000 руб</div>'
                         '<time datetime="2026-12-01T10:00:00+03:00"></time></div></div>').encode())
    if "/rss" in url:
        return FakeResp(('<?xml version="1.0"?><rss><channel><item><title>RSS заказ</title>'
                         '<link>https://x/1</link><description>бюджет 1000 руб</description></item></channel></rss>').encode())
    raise OSError("blocked")
orig_urlopen = urllib.request.urlopen
urllib.request.urlopen = fake_urlopen
try:
    res = S.fetch_all_orders(limit=50)
finally:
    urllib.request.urlopen = orig_urlopen
names = [n for n, _ in res]
assert any("Koteyka" in n for n in names), "tg source parsed"
assert any("Habr" in n or "Freelansim" in n for n in names), "rss source parsed"
assert all(c == 1 for c in req_count.values()), "exactly one HTTP request per source URL: %s" % req_count
tg = [o for n, oo in res if "Koteyka" in n for o in oo]
assert tg and "50 000" in tg[0]["budget"], "tg order parsed with budget"

# generic HTML fallback parser + per-source error visibility + scroll restore
o = S.parse_any_html('<a href="https://example.com/order/42">Сделать лендинг за 30 000 руб</a><a href="/login">Войти</a><a href="https://example.com/x">коротко</a>', "https://example.com", 10)
assert len(o) == 1 and o[0]["title"].startswith("Сделать лендинг") and "30 000" in o[0]["budget"], "parse_any_html fallback"
h = c.get("/orders").get_data(as_text=True)
assert "pg_scroll" in h and "addEventListener('change'" in h, "scroll restore wired globally (base) on /orders"
assert "pg_scroll" in c.get("/sources").get_data(as_text=True), "scroll restore on /sources"
assert "pg_scroll" in c.get("/").get_data(as_text=True), "scroll restore on index too"
S.LAST_ERRORS = ["src-x: 403", "src-y: пусто"]
orig2 = S.fetch_all_orders
S.fetch_all_orders = lambda limit=50: ([("src-ok", [{"ext_id": "z1", "title": "Z", "url": "https://z/1", "budget": "", "descr": "", "published": ""}])])
try:
    c.post("/orders/refresh")
finally:
    S.fetch_all_orders = orig2
msg = q1("SELECT v FROM kv WHERE k = 'orders_last_msg'")
assert "без данных" in msg and "src-x" in msg, "per-source errors visible in refresh msg: " + msg
S.LAST_ERRORS = []

# /orders: ajax-фильтрация отдаёт только фрагмент ленты (без полной страницы)
r = c.get("/orders", headers={"X-Requested-With": "fetch"})
h = r.get_data(as_text=True)
assert r.status_code == 200 and 'id="ofeed-wrap"' in h and "<html" not in h, "ajax returns feed partial only"
r = c.get("/orders?src=hh.ru", headers={"X-Requested-With": "fetch"})
assert "Вакансия 0" in r.get_data(as_text=True), "ajax partial respects src filter"
r = c.get("/orders")
h = r.get_data(as_text=True)
assert 'id="ofeed-wrap"' in h and "orders_feed.html" not in h, "full page includes feed via partial"
assert 'onchange="this.form.submit()"' not in h, "no inline submits left in orders filters"
js2 = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static", "app.js"), encoding="utf-8").read()
assert "orders-filter-form" in js2 and "applyOrders" in js2, "ajax filter handler in app.js"

print("smoke OK, total ideas:", TOTAL)
