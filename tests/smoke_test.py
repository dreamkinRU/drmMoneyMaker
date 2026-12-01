import os
import sys
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import app as A

c = A.app.test_client()

r = c.get("/")
assert r.status_code == 200 and "Найдено: 30 из 30" in r.get_data(as_text=True), "index"

r = c.get("/?type=freelance&invest=none")
assert r.status_code == 200
html = r.get_data(as_text=True)
assert "Найдено: 6 из 30" in html, "type+invest filter"

r = c.get("/?q=" + urllib.parse.quote("копирайтинг"))
assert "Найдено: 1 из 30" in r.get_data(as_text=True), "search"

r = c.get("/idea/1")
assert r.status_code == 200 and 'class="step"' in r.get_data(as_text=True), "idea page"

r = c.post("/idea/2/label", data={"label_id": "2", "comment": "ci smoke"})
assert r.status_code == 302, "add label"
r = c.get("/?label=archived")
assert "Найдено: 1 из 30" in r.get_data(as_text=True), "archived filter"
r = c.get("/")
assert "Найдено: 29 из 30" in r.get_data(as_text=True), "archive hidden by default"

r = c.get("/idea/999")
assert r.status_code == 404, "404"

print("smoke OK")
