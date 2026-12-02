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

DEFAULT_SOURCES = [
    ('Kwork \u2014 квоки и заказы', 'https://kwork.ru', 'публичный каталог квоков; заказы видны в ленте проектов', 'биржа', 0),
    ('Kwork \u2014 проекты', 'https://kwork.ru/projects', 'лента открытых проектов на базе', 'биржа', 0),
    ('FL.ru', 'https://www.fl.ru', 'крупнейшая RU-биржа; публичный список проектов', 'биржа', 0),
    ('FL.ru \u2014 проекты', 'https://www.fl.ru/projects/', 'публичные проекты без авторизации', 'биржа', 0),
    ('Freelance.ru', 'https://www.free-lance.ru', 'проекты и конкурсы', 'биржа', 0),
    ('Freelance.ru \u2014 проекты', 'https://www.free-lance.ru/projects/', 'лента проектов', 'биржа', 0),
    ('Habr Freelance', 'https://freelance.habr.com', 'IT-заказы; публичный RSS задач', 'биржа', 0),
    ('Habr Freelance \u2014 задачи (RSS)', 'https://freelance.habr.com/tasks/rss', 'RSS лента задач — активен для загрузки в Заказы', 'биржа', 1),
    ('Habr Freelance \u2014 задачи', 'https://freelance.habr.com/tasks', 'лента задач', 'биржа', 0),
    ('Freelansim', 'https://freelansim.ru', 'зеркало Habr Freelance', 'биржа', 0),
    ('Freelansim \u2014 задачи (RSS)', 'https://freelansim.ru/rss/tasks', 'RSS зеркало задач Habr', 'биржа', 0),
    ('Freelancehunt (UA)', 'https://freelancehunt.com', 'украинская биржа, много RU-заказов', 'биржа', 0),
    ('Weblancer', 'https://www.weblancer.net', 'биржа IT и дизайна', 'биржа', 0),
    ('Workzilla', 'https://workzilla.com', 'простые задания для новичков', 'биржа', 0),
    ('YouDo', 'https://youdo.com', 'бытовые и IT-услуги; публичные задания', 'биржа', 0),
    ('YouDo \u2014 задания', 'https://youdo.com/tasks', 'лента заданий', 'биржа', 0),
    ('Profi.ru', 'https://www.profi.ru', 'услуги специалистов; заявки в кабинете', 'биржа', 0),
    ('Яндекс Услуги', 'https://yandex.ru/uslugi', 'заявки клиентов на услуги', 'биржа', 0),
    ('Kadrof', 'https://kadrof.ru', 'проекты для фрилансеров', 'биржа', 0),
    ('Moguza', 'https://moguza.ru', 'биржа мелких задач', 'биржа', 0),
    ('hh.ru', 'https://hh.ru', 'крупнейший сайт вакансий РФ', 'вакансии', 0),
    ('hh.ru API', 'https://github.com/hhru/api', 'публичная документация API вакансий', 'вакансии', 0),
    ('Superjob', 'https://www.superjob.ru', 'вакансии', 'вакансии', 0),
    ('Rabota.ru', 'https://www.rabota.ru', 'вакансии', 'вакансии', 0),
    ('Job-MO', 'https://job-mo.ru', 'вакансии Москвы', 'вакансии', 0),
    ('Zarplata.ru', 'https://www.zarplata.ru', 'вакансии', 'вакансии', 0),
    ('Avito Работа', 'https://www.avito.ru/rabota', 'вакансии на доске объявлений', 'вакансии', 0),
    ('Habr Career', 'https://career.habr.com', 'IT-вакансии', 'вакансии', 0),
    ('VC.ru — вакансии', 'https://vc.ru/job', 'IT-вакансии стартапов', 'вакансии', 0),
    ('Geekjob', 'https://geekjob.ru', 'IT-вакансии', 'вакансии', 0),
    ('Work.ua (UA)', 'https://www.work.ua', 'вакансии Украины', 'вакансии', 0),
    ('Rabota.ua (UA)', 'https://rabota.ua', 'вакансии Украины', 'вакансии', 0),
    ('TG @Koteyka_Freelancer', 'https://t.me/s/Koteyka_Freelancer', 'публичный канал с фриланс-заказами — активен для загрузки в Заказы', 'tg-канал', 1),
    ('TG @from_home', 'https://t.me/s/from_home', 'канал «работа на дому», заказы — активен для Заказов', 'tg-канал', 1),
    ('TG @designer_jobs', 'https://t.me/s/designer_jobs', 'заказы для дизайнеров', 'tg-канал', 0),
    ('TG @freelance_birzha', 'https://t.me/freelance_birzha', 'чат-биржа (превью ограничено)', 'tg-канал', 0),
    ('TG @frilanc', 'https://t.me/frilanc', 'чат фрилансеров (превью)', 'tg-канал', 0),
    ('TG @ipomogator', 'https://t.me/ipomogator', 'канал с подработками', 'tg-канал', 0),
    ('Яндекс Толока', 'https://toloka.yandex.ru', 'микрозадания для ИИ и не только', 'микрозадачи', 0),
    ('Amazon MTurk', 'https://www.mturk.com', 'микрозадачи (EN)', 'микрозадачи', 0),
    ('Clickworker', 'https://www.clickworker.com', 'микрозадачи (EN)', 'микрозадачи', 0),
    ('Appen', 'https://www.appen.com', 'разметка данных', 'микрозадачи', 0),
    ('Remotasks', 'https://www.remotasks.com', 'разметка данных', 'микрозадачи', 0),
    ('Neevo (Defined.ai)', 'https://neevo.ai', 'задачи для ИИ', 'микрозадачи', 0),
    ('Prolific', 'https://www.prolific.com', 'опросы и исследования (EN)', 'микрозадачи', 0),
    ('UserTesting', 'https://www.usertesting.com', 'тестирование сайтов (EN)', 'микрозадачи', 0),
    ('Microworkers', 'https://microworkers.com', 'микрозадачи', 'микрозадачи', 0),
    ('Gumroad', 'https://gumroad.com', 'продажа цифровых товаров', 'цифровые товары', 0),
    ('Boosty', 'https://boosty.to', 'подписки и цифровой контент (РФ)', 'цифровые товары', 0),
    ('Etsy', 'https://www.etsy.com', 'handmade и цифровые товары', 'цифровые товары', 0),
    ('Creative Market', 'https://creativemarket.com', 'шаблоны, шрифты, графика', 'цифровые товары', 0),
    ('ThemeForest', 'https://themeforest.net', 'темы и шаблоны сайтов', 'цифровые товары', 0),
    ('itch.io', 'https://itch.io', 'инди-игры', 'цифровые товары', 0),
    ('Patreon', 'https://www.patreon.com', 'подписки на контент', 'цифровые товары', 0),
    ('Ko-fi', 'https://ko-fi.com', 'чаевые и подписки', 'цифровые товары', 0),
    ('99designs', 'https://99designs.com', 'дизайн-конкурсы', 'цифровые товары', 0),
    ('Dribbble Hire', 'https://dribbble.com', 'дизайнеры, портфолио и найм', 'цифровые товары', 0),
    ('Behance', 'https://www.behance.net', 'портфолио дизайнеров', 'цифровые товары', 0),
]

# устаревшие/нерелевантные источники (маркетплейсы, закупки, не-РФ биржи, классифайды) — удаляются из БД при сиде
REMOVE_SOURCES_URLS = [
    "https://www.avito.ru", "https://www.avito.ru/dostavka", "https://www.avito.ru/nedvizhimost",
    "https://youla.ru", "https://www.irr.ru", "https://www.olx.ua", "https://2gis.ru",
    "https://yandex.ru/maps", "https://aliexpress.ru", "https://market.yandex.ru",
    "https://kazanexpress.ru", "https://www.lamoda.ru", "https://sbermegamarket.ru",
    "https://www.wildberries.ru", "https://www.ozon.ru", "https://suppliers.wildberries.ru",
    "https://zakupki.gov.ru", "https://www.sberbank-ast.ru", "https://www.roseltorg.ru",
    "https://www.b2b-center.ru", "https://tender.sbis.ru", "https://www.fabrikant.ru",
    "https://www.tektorg.ru", "https://etpgpb.ru", "https://zakupki.gazprom.ru",
    "https://tenders.rzd.ru", "https://www.mos.ru/city/projects/zakupki/",
    "https://www.upwork.com", "https://www.fiverr.com", "https://www.freelancer.com",
    "https://www.guru.com", "https://www.toptal.com", "https://www.peopleperhour.com",
    "https://www.twago.com", "https://www.malt.fr", "https://www.codementor.io",
    "https://arc.dev", "https://lemon.io", "https://www.usebraintrust.com",
    "https://habr.com/ru/", "https://qna.habr.com", "https://www.reddit.com/r/beermoney/",
    "https://www.reddit.com/r/SideHustle/", "https://www.reddit.com/r/passive_income/",
    "https://www.indiehackers.com", "https://www.producthunt.com",
    "https://github.com/topics/automation", "https://www.grants.gov", "https://pravo.gov.ru/",
    "https://www.cbr.ru/development/SXML/",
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
    for name, url, note, kind, active in DEFAULT_SOURCES:
        conn.execute(
            "INSERT OR IGNORE INTO sources(name, url, note, kind, active) VALUES(?, ?, ?, ?, ?)",
            (name, url, note, kind, active),
        )
    for url in REMOVE_SOURCES_URLS:
        conn.execute("DELETE FROM sources WHERE url = ?", (url,))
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
