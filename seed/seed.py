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
    ('Kwork — кворки и заказы', 'https://kwork.ru', 'публичный каталог кворков; заказы видны в ленте проектов', 'биржа', 0),
    ('Kwork — проекты', 'https://kwork.ru/projects', 'лента открытых проектов на бирже', 'биржа', 0),
    ('FL.ru', 'https://www.fl.ru', 'крупнейшая RU-биржа; публичный список проектов', 'биржа', 0),
    ('FL.ru — проекты', 'https://www.fl.ru/projects/', 'публичные проекты без авторизации', 'биржа', 0),
    ('Freelance.ru', 'https://www.free-lance.ru', 'проекты и конкурсы', 'биржа', 0),
    ('Freelance.ru — проекты', 'https://www.free-lance.ru/projects/', 'лента проектов', 'биржа', 0),
    ('Habr Freelance', 'https://freelance.habr.com', 'IT-заказы; публичный RSS задач', 'биржа', 0),
    ('Habr Freelance — задачи (RSS)', 'https://freelance.habr.com/tasks/rss', 'RSS лента задач — активна для вкладки Заказы', 'биржа', 1),
    ('Habr Freelance — задачи', 'https://freelance.habr.com/tasks', 'лента задач', 'биржа', 0),
    ('Freelancehunt (UA)', 'https://freelancehunt.com', 'украинская биржа, много RU-заказов', 'биржа', 0),
    ('Weblancer', 'https://www.weblancer.net', 'биржа IT и дизайна', 'биржа', 0),
    ('Workzilla', 'https://workzilla.com', 'простые задания для новичков', 'биржа', 0),
    ('YouDo', 'https://youdo.com', 'бытовые и IT-услуги; публичные задания', 'биржа', 0),
    ('YouDo — задания', 'https://youdo.com/tasks', 'лента заданий', 'биржа', 0),
    ('Profi.ru', 'https://www.profi.ru', 'услуги специалистов; заявки в кабинете', 'биржа', 0),
    ('Яндекс Услуги', 'https://yandex.ru/uslugi', 'заявки клиентов на услуги', 'биржа', 0),
    ('Kadrof', 'https://kadrof.ru', 'проекты для фрилансеров', 'биржа', 0),
    ('Moguza', 'https://moguza.ru', 'биржа мелких задач', 'биржа', 0),
    ('Freelansim', 'https://freelansim.ru', 'зеркало Habr Freelance', 'биржа', 0),
    ('Freelansim — задачи (RSS)', 'https://freelansim.ru/rss/tasks', 'RSS зеркало задач Habr', 'биржа', 0),
    ('Avito Услуги', 'https://www.avito.ru/uslugi', 'заявки на услуги, публичный поиск', 'биржа', 0),
    ('Upwork', 'https://www.upwork.com', 'крупнейшая мировая биржа', 'биржа', 0),
    ('Fiverr', 'https://www.fiverr.com', 'гиги и микрозаказы', 'биржа', 0),
    ('Freelancer.com', 'https://www.freelancer.com', 'мировая биржа', 'биржа', 0),
    ('Guru', 'https://www.guru.com', 'мировая биржа', 'биржа', 0),
    ('Toptal', 'https://www.toptal.com', 'топ-фрилансеры, высокие ставки', 'биржа', 0),
    ('PeoplePerHour', 'https://www.peopleperhour.com', 'почасовые задачи', 'биржа', 0),
    ('99designs', 'https://99designs.com', 'дизайн-конкурсы', 'биржа', 0),
    ('Twago', 'https://www.twago.com', 'европейская биржа', 'биржа', 0),
    ('Malt (FR)', 'https://www.malt.fr', 'европейская биржа', 'биржа', 0),
    ('Codementor', 'https://www.codementor.io', 'код-ревью и менторство', 'биржа', 0),
    ('Arc.dev', 'https://arc.dev', 'удалённые контракты', 'биржа', 0),
    ('Lemon.io', 'https://lemon.io', 'проверенные разработчики', 'биржа', 0),
    ('Braintrust', 'https://www.usebraintrust.com', 'децентрализованная биржа', 'биржа', 0),
    ('Dribbble Hire', 'https://dribbble.com', 'дизайнеры, портфолио и найм', 'биржа', 0),
    ('Behance', 'https://www.behance.net', 'портфолио дизайнеров', 'биржа', 0),
    ('Avito', 'https://www.avito.ru', 'крупнейшая доска объявлений РФ', 'доска', 0),
    ('Avito — доставка', 'https://www.avito.ru/dostavka', 'заказы на доставку', 'доска', 0),
    ('Юла', 'https://youla.ru', 'доска объявлений', 'доска', 0),
    ('Из рук в руки (IRR)', 'https://www.irr.ru', 'доска объявлений', 'доска', 0),
    ('OLX (UA/KZ)', 'https://www.olx.ua', 'доска объявлений', 'доска', 0),
    ('2ГИС', 'https://2gis.ru', 'каталог компаний — новые клиенты для услуг', 'доска', 0),
    ('Яндекс Карты', 'https://yandex.ru/maps', 'каталог компаний', 'доска', 0),
    ('Авито Недвижимость', 'https://www.avito.ru/nedvizhimost', 'доска недвижимости', 'доска', 0),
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
    ('zakupki.gov.ru (ЕИС)', 'https://zakupki.gov.ru', 'госзакупки 44-ФЗ/223-ФЗ; публичный поиск', 'тендер', 0),
    ('Сбербанк-АСТ', 'https://www.sberbank-ast.ru', 'тендерная площадка', 'тендер', 0),
    ('Росэлторг', 'https://www.roseltorg.ru', 'тендерная площадка', 'тендер', 0),
    ('B2B-Center', 'https://www.b2b-center.ru', 'коммерческие тендеры', 'тендер', 0),
    ('СБИС Тендеры', 'https://tender.sbis.ru', 'тендеры для малого бизнеса', 'тендер', 0),
    ('Фабрикант', 'https://www.fabrikant.ru', 'тендерная площадка', 'тендер', 0),
    ('ТЭК-Торг', 'https://www.tektorg.ru', 'нефтегазовые закупки', 'тендер', 0),
    ('ЕЭТП (Роснефть)', 'https://etpgpb.ru', 'закупки Роснефти', 'тендер', 0),
    ('Закупки Газпрома', 'https://zakupki.gazprom.ru', 'тендеры Газпрома', 'тендер', 0),
    ('Тендеры РЖД', 'https://tenders.rzd.ru', 'закупки РЖД', 'тендер', 0),
    ('Закупки Москвы', 'https://www.mos.ru/city/projects/zakupki/', 'городские закупки', 'тендер', 0),
    ('ЭТП ГПБ', 'https://etp.gpb.ru', 'закупки Газпромбанка', 'тендер', 0),
    ('Поставщики Wildberries', 'https://suppliers.wildberries.ru', 'закупки маркетплейса у поставщиков', 'тендер', 0),
    ('Wildberries', 'https://www.wildberries.ru', 'маркетплейс, карточки товаров', 'маркетплейс', 0),
    ('Ozon', 'https://www.ozon.ru', 'маркетплейс', 'маркетплейс', 0),
    ('Яндекс Маркет', 'https://market.yandex.ru', 'маркетплейс', 'маркетплейс', 0),
    ('KazanExpress', 'https://kazanexpress.ru', 'маркетплейс', 'маркетплейс', 0),
    ('Lamoda', 'https://www.lamoda.ru', 'маркетплейс одежды', 'маркетплейс', 0),
    ('AliExpress RU', 'https://aliexpress.ru', 'маркетплейс', 'маркетплейс', 0),
    ('СберМегаМаркет', 'https://sbermegamarket.ru', 'маркетплейс', 'маркетплейс', 0),
    ('Яндекс Толока', 'https://toloka.yandex.ru', 'микрозадачи для ИИ и не только', 'микрозадачи', 0),
    ('Amazon MTurk', 'https://www.mturk.com', 'микрозадачи (EN)', 'микрозадачи', 0),
    ('Clickworker', 'https://www.clickworker.com', 'микрозадачи (EN)', 'микрозадачи', 0),
    ('Appen', 'https://www.appen.com', 'разметка данных', 'микрозадачи', 0),
    ('Remotasks', 'https://www.remotasks.com', 'разметка данных', 'микрозадачи', 0),
    ('Neevo (Defined.ai)', 'https://neevo.ai', 'задачи для ИИ', 'микрозадачи', 0),
    ('Prolific', 'https://www.prolific.com', 'исследования и опросы (EN)', 'микрозадачи', 0),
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
    ('TG @Koteyka_Freelancer', 'https://t.me/s/Koteyka_Freelancer', 'публичный канал с фриланс-заказами — активен для вкладки Заказы', 'tg-канал', 1),
    ('TG @from_home', 'https://t.me/s/from_home', 'канал «работа на дому», заказы — активен для Заказов', 'tg-канал', 1),
    ('TG @designer_jobs', 'https://t.me/s/designer_jobs', 'заказы для дизайнеров', 'tg-канал', 0),
    ('TG @freelance_birzha', 'https://t.me/freelance_birzha', 'чат-birжа (превью ограничено)', 'tg-канал', 0),
    ('TG @frilanc', 'https://t.me/frilanc', 'чат фрилансеров (превью ограничено)', 'tg-канал', 0),
    ('TG @ipomogator', 'https://t.me/ipomogator', 'канал с подработками', 'tg-канал', 0),
    ('Habr — статьи', 'https://habr.com/ru/', 'статьи, обзоры, «лучшее»', 'агрегатор', 0),
    ('Habr Q&A', 'https://qna.habr.com', 'вопросы-ответы', 'агрегатор', 0),
    ('Reddit r/beermoney', 'https://www.reddit.com/r/beermoney/', 'микрозаработок (EN)', 'агрегатор', 0),
    ('Reddit r/SideHustle', 'https://www.reddit.com/r/SideHustle/', 'подработки (EN)', 'агрегатор', 0),
    ('Reddit r/passive_income', 'https://www.reddit.com/r/passive_income/', 'пассивный доход (EN)', 'агрегатор', 0),
    ('Indie Hackers', 'https://www.indiehackers.com', 'микро-SaaS и автопродукты', 'агрегатор', 0),
    ('Product Hunt', 'https://www.producthunt.com', 'запуски продуктов', 'агрегатор', 0),
    ('GitHub Topics — automation', 'https://github.com/topics/automation', 'готовые скрипты и боты', 'агрегатор', 0),
    ('grants.gov', 'https://www.grants.gov', 'гранты (США)', 'агрегатор', 0),
    ('pravo.gov.ru', 'https://pravo.gov.ru/', 'мониторинг законодательства РФ', 'агрегатор', 0),
    ('ЦБ РФ — курсы валют (SXML)', 'https://www.cbr.ru/development/SXML/', 'официальный XML курсов', 'агрегатор', 0),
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
