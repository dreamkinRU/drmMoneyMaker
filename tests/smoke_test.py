import json
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A

c = A.app.test_client()

r = c.get("/")
assert r.status_code == 200 and "Найдено: 30 · страница 1 из 2" in r.get_data(as_text=True), "index"

r = c.get("/?type=freelance&invest=none")
html = r.get_data(as_text=True)
assert r.status_code == 200 and "Найдено: 6 · страница 1 из 1" in html, "type+invest filter"

r = c.get("/?q=" + urllib.parse.quote("копирайтинг"))
assert "Найдено: 1 · страница 1 из 1" in r.get_data(as_text=True), "search title"

r = c.get("/?q=" + urllib.parse.quote("пиксель"))
assert r.status_code == 200 and "Найдено: 1 · страница 1 из 1" in r.get_data(as_text=True), "search inside steps"

r = c.get("/?page=2")
assert r.status_code == 200 and "страница 2 из" in r.get_data(as_text=True), "pagination"

r = c.get("/idea/1")
assert r.status_code == 200 and 'class="step"' in r.get_data(as_text=True), "idea page"

# edit idea
r = c.post("/idea/1/edit", data={
    "title": "Копирайтинг для малого бизнеса (ред.)", "summary": "s", "type": "freelance",
    "category": "Тексты", "investment": "none", "investment_note": "", "income_forecast": "",
    "time_to_money": "", "risks": "риск1\nриск2"})
assert r.status_code == 302, "edit"
r = c.get("/idea/1")
html = r.get_data(as_text=True)
assert "(ред.)" in html and "риск1" in html and "риск2" in html, "edit applied"
c.post("/idea/1/edit", data={
    "title": "Копирайтинг для малого бизнеса", "summary": "Писать тексты для сайтов, карточек товаров, рассылок и соцсетей. Старт с нуля, нужен только ноутбук и время.",
    "type": "freelance", "category": "Тексты", "investment": "none",
    "investment_note": "Только время; можно начать с телефона", "income_forecast": "15 000 – 60 000 ₽/мес при 2–3 постоянных заказчиках",
    "time_to_money": "2–6 недель", "risks": "Сильный демпинг на биржах на старте\nДолгая раскачка без портфолио\nНедобросовестные заказчики — берите предоплату 50%"})

# step add / move / delete
r = c.post("/idea/1/step", data={"title": "временный шаг", "content": "x"})
assert r.status_code == 302
r = c.get("/idea/1")
assert "временный шаг" in r.get_data(as_text=True), "step added"
import sqlite3
conn = sqlite3.connect(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "app.db"))
sid = conn.execute("SELECT id FROM steps WHERE title='временный шаг'").fetchone()[0]
conn.close()
r = c.post(f"/step/{sid}/move", data={"dir": "up"})
assert r.status_code == 302, "move step"
r = c.post(f"/step/{sid}/delete")
assert r.status_code == 302, "delete step"
r = c.get("/idea/1")
assert "временный шаг" not in r.get_data(as_text=True), "step deleted"

# archive toggle
r = c.post("/idea/2/archive")
assert r.status_code == 302
r = c.get("/")
assert "Найдено: 29 · страница 1 из 2" in r.get_data(as_text=True), "archive hides"
r = c.get("/?label=archived")
assert "Найдено: 1 · страница 1 из 1" in r.get_data(as_text=True), "archived filter"
r = c.post("/idea/2/archive")
assert r.status_code == 302
r = c.get("/")
assert "Найдено: 30 · страница 1 из 2" in r.get_data(as_text=True), "unarchive"

# label with comment
r = c.post("/idea/1/label", data={"label_id": "1", "comment": "ci smoke"})
assert r.status_code == 302
r = c.get("/idea/1")
assert "ci smoke" in r.get_data(as_text=True), "label comment"

# tags / labels pages
r = c.get("/tags")
assert r.status_code == 200 and "Теги" in r.get_data(as_text=True), "tags page"
r = c.get("/labels")
assert r.status_code == 200 and "Метки" in r.get_data(as_text=True), "labels page"
r = c.post("/labels/create", data={"name": "ci-метка", "color": "#123456"})
assert r.status_code == 302
r = c.get("/labels")
assert "ci-метка" in r.get_data(as_text=True), "label created"

# export
r = c.get("/export")
assert r.status_code == 200
data = json.loads(r.get_data(as_text=True))
assert len(data["ideas"]) == 30 and len(data["steps"]) > 200, "export"

r = c.get("/idea/999")
assert r.status_code == 404, "404"

print("smoke OK")
