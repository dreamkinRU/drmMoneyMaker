# -*- coding: utf-8 -*-
import json, glob, os, random
from PIL import Image, ImageDraw, ImageFont

random.seed(42)
W, H = 1440, 900
OUT = '/tmp/ui'
os.makedirs(OUT, exist_ok=True)

BG      = (15, 19, 27)
PANEL   = (21, 27, 38)
PANEL2  = (26, 33, 46)
PANEL3  = (31, 39, 54)
BORDER  = (38, 48, 63)
TEXT    = (232, 237, 245)
MUTED   = (139, 150, 168)
DIM     = (88, 100, 118)
ACCENT  = (91, 140, 255)
GREEN   = (62, 207, 142)
AMBER   = (240, 179, 92)
RED     = (239, 107, 115)
PURPLE  = (167, 139, 250)
TEAL    = (72, 199, 196)

FD = '/tmp/fonts/'
def F(size, bold=False, mono=False):
    if mono:
        return ImageFont.truetype(FD + ('DejaVuSansMono-Bold.ttf' if bold else 'DejaVuSansMono.ttf'), size)
    return ImageFont.truetype(FD + ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf'), size)

def T(d, xy, s, size=14, color=TEXT, bold=False, anchor='la', mono=False):
    d.text(xy, s, font=F(size, bold, mono), fill=color, anchor=anchor)

def trunc(d, s, font, maxw):
    if d.textlength(s, font=font) <= maxw:
        return s
    while s and d.textlength(s + '…', font=font) > maxw:
        s = s[:-1]
    return s + '…'

def wrap(d, s, font, maxw, maxlines=99):
    words, lines, cur = s.split(), [], ''
    for w in words:
        t = (cur + ' ' + w).strip()
        if d.textlength(t, font=font) <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > maxlines:
        lines = lines[:maxlines]
        lines[-1] = lines[-1][:-1] + '…'
    return lines

def rr(d, box, r=10, fill=PANEL, outline=BORDER, width=1):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)

def pill(d, x, y, label, fg, h=22, size=12, bold=False, filled=False, pad=9):
    f = F(size, bold)
    w = d.textlength(label, font=f) + 2 * pad
    if filled:
        d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, fill=fg)
        T(d, (x + w / 2, y + h / 2), label, size, (15, 19, 27), bold, 'mm')
    else:
        d.rounded_rectangle([x, y, x + w, y + h], radius=h // 2, outline=fg, width=1)
        T(d, (x + w / 2, y + h / 2), label, size, fg, bold, 'mm')
    return w

def dot(d, cx, cy, r, color):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)

def searchbar(d, x, y, w, h, placeholder):
    rr(d, [x, y, x + w, y + h], r=h // 2, fill=PANEL2, outline=BORDER)
    cx, cy = x + 16, y + h / 2
    d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], outline=MUTED, width=2)
    d.line([cx + 3, cy + 3, cx + 9, cy + 9], fill=MUTED, width=2)
    T(d, (x + 32, cy), placeholder, 13, DIM, anchor='lm')

def chrome(d, url, variant_label):
    d.rectangle([0, 0, W, 40], fill=(26, 32, 44))
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        dot(d, 22 + i * 22, 20, 6, c)
    rr(d, [120, 8, 720, 32], r=12, fill=(15, 19, 27), outline=BORDER)
    T(d, (140, 20), url, 12, MUTED, anchor='lm', mono=True)
    w = d.textlength(variant_label, font=F(12, True)) + 24
    pill(d, W - w - 16, 9, variant_label, ACCENT, h=22, size=12, bold=True)

def load_ideas():
    ideas = []
    for p in sorted(glob.glob('/workspace/github__dreamkinRU__drmMoneyMaker/seed/ideas/*.json')):
        with open(p, encoding='utf-8') as f:
            ideas.append(json.load(f))
    return ideas

TYPE_RU = {'freelance': 'Фриланс', 'business': 'Бизнес', 'passive': 'Пассивный', 'side': 'Подработка', 'invest': 'Инвестиции'}
INV_RU = {'none': '0 ₽', 'low': 'до 5 тыс ₽', 'mid': 'до 50 тыс ₽', 'high': '50–200 тыс ₽', 'xhigh': '200+ тыс ₽'}
AUTO_RU = {'manual': 'Ручная', 'templates': 'Шаблоны', 'semi': 'Полуавто', 'auto': 'Авто'}

def inv_of(idea):
    return idea.get('investment') or idea.get('invest') or ''

def badges(d, x, y, idea, size=11, h=20):
    t = TYPE_RU.get(idea.get('type'), idea.get('type') or '?')
    w1 = pill(d, x, y, t, ACCENT, h, size)
    w2 = pill(d, x + w1 + 6, y, INV_RU.get(inv_of(idea), '?'), AMBER, h, size)
    if idea.get('automation'):
        pill(d, x + w1 + w2 + 12, y, AUTO_RU.get(idea['automation'], '?'), PURPLE, h, size)

def card(d, x, y, w, h, idea, label_color=DIM, sel=False, cover=False, summary_lines=2):
    rr(d, [x, y, x + w, y + h], r=12, fill=PANEL, outline=ACCENT if sel else BORDER, width=2 if sel else 1)
    pad = 14
    cy = y + 12
    if cover:
        grad_h = 56
        for i in range(grad_h):
            c = tuple(min(255, v) for v in (ACCENT[0] // 3 + i, ACCENT[1] // 3 + i // 2, ACCENT[2] // 3 + i // 2))
            d.line([x + 1, y + 1 + i, x + w - 1, y + 1 + i], fill=c)
        d.line([x + 1, y + grad_h + 1, x + w - 1, y + grad_h + 1], fill=BORDER, width=1)
        cy = y + grad_h + 12
        summary_lines = 1
    title = trunc(d, idea.get('title', ''), F(15, True), w - 2 * pad)
    T(d, (x + pad, cy), title, 15, TEXT, True)
    cy += 22
    summ = idea.get('summary', '') or ''
    for ln in wrap(d, summ, F(12), w - 2 * pad, summary_lines):
        T(d, (x + pad, cy), ln, 12, MUTED)
        cy += 16
    badges_y = max(cy + 6, y + h - 40)
    badges(d, x + pad, badges_y, idea, size=10, h=18)
    dot(d, x + pad + 4, y + h - 13, 4, label_color)
    nsteps = len(idea.get('steps', []) or [])
    T(d, (x + pad + 14, y + h - 13), f'{nsteps} шагов · 2 дн назад', 11, DIM, anchor='lm')

def filter_chips(d, y, x0=248, selected_tags=('python', 'скрипты')):
    reset_label = 'Сбросить ✕'
    reset_w = d.textlength(reset_label, font=F(12)) + 18
    x = x0
    for label in ['Тип: все ▾', 'Категория: все ▾', 'Вложения: любые ▾', 'Авто: любая ▾', 'Метка: все ▾']:
        w = pill(d, x, y, label, MUTED, h=26, size=12)
        x += w + 8
    tags = ['#фриланс', '#python', '#нейросети', '#скрипты', '#дизайн', '#копирайтинг', '#telegram', '#avito', '#видео', '#продажи']
    limit = W - 16 - reset_w - 12
    for t in tags:
        col = ACCENT if t[1:] in selected_tags else DIM
        f = F(12, t[1:] in selected_tags)
        w = d.textlength(t, font=f) + 18
        if x + w > limit:
            break
        pill(d, x, y, t, col, h=26, size=12, bold=t[1:] in selected_tags)
        x += w + 8
    pill(d, W - 16 - reset_w, y, reset_label, RED, h=26, size=12)

def topbar(d, x0=248, view=None, search_w=430):
    y = 56
    searchbar(d, x0, y, search_w, 36, 'Поиск по названию, шагам, заметкам…  ( / )')
    x = x0 + search_w + 14
    if view:
        seg = [('Список', view == 'list'), ('Канбан', view == 'kanban'), ('Витрина', view == 'vitrine')]
        for name, active in seg:
            w = d.textlength(name, font=F(12, True)) + 24
            if active:
                d.rounded_rectangle([x, y, x + w, y + 36], radius=18, fill=ACCENT)
                T(d, (x + w / 2, y + 18), name, 12, (15, 19, 27), True, 'mm')
            else:
                d.rounded_rectangle([x, y, x + w, y + 36], radius=18, outline=BORDER, width=1)
                T(d, (x + w / 2, y + 18), name, 12, MUTED, True, 'mm')
            x += w + 8
    w = d.textlength('+ Новая идея', font=F(13, True)) + 28
    d.rounded_rectangle([W - 16 - w, y, W - 16, y + 36], radius=18, fill=ACCENT)
    T(d, (W - 16 - w / 2, y + 18), '+ Новая идея', 13, (15, 19, 27), True, 'mm')

def sidebar(d):
    d.rectangle([0, 40, 232, H], fill=PANEL)
    d.line([232, 40, 232, H], fill=BORDER, width=1)
    T(d, (20, 66), '◆ drmMoneyMaker', 17, TEXT, True)
    T(d, (20, 90), 'каталог идей заработка', 11, DIM)
    items = [('Все идеи', True), ('+ Новая идея', False), ('Теги', False), ('Метки', False), ('Галерея', False), ('Импорт', False), ('Экспорт JSON', False)]
    y = 128
    for name, active in items:
        if active:
            rr(d, [10, y - 6, 222, y + 30], r=8, fill=PANEL3, outline=None)
            d.rectangle([10, y - 6, 14, y + 30], fill=ACCENT)
        dot(d, 26, y + 12, 3, ACCENT if active else DIM)
        T(d, (40, y + 12), name, 13, TEXT if active else MUTED, active, anchor='lm')
        y += 40
    d.line([10, H - 64, 222, H - 64], fill=BORDER, width=1)
    T(d, (20, H - 46), '80 идей · 175 тегов · 5 меток', 11, DIM)
    T(d, (20, H - 28), 'обновление: update.bat', 11, DIM)

def base(variant_label, url='http://127.0.0.1:8000/'):
    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    chrome(d, url, variant_label)
    return img, d

# ---------------- Variant 1 ----------------
def variant1(ideas):
    img, d = base('Вариант 1 · Рабочий стол')
    sidebar(d)
    topbar(d, x0=248)
    filter_chips(d, 108, x0=248)
    x0, y0 = 248, 152
    cw, ch, gap = 400, 224, 14
    area_r = W - 372
    for i in range(6):
        idea = ideas[i * 7 % len(ideas)]
        cx = x0 + (i % 2) * (cw + gap)
        cy = y0 + (i // 2) * (ch + gap)
        if cx + cw > area_r:
            continue
        card(d, cx, cy, cw, ch, idea, label_color=[AMBER, DIM, GREEN, AMBER, DIM, RED][i], sel=(i == 0))
    ix, iy, iw, ih = W - 356, 152, 340, H - 152 - 16
    rr(d, [ix, iy, ix + iw, iy + ih], r=12, fill=PANEL, outline=BORDER)
    T(d, (ix + 16, iy + 16), 'Просмотр', 12, DIM, True)
    T(d, (ix + iw - 16, iy + 16), '✕', 13, DIM, anchor='ra')
    idea = ideas[0]
    y = iy + 42
    for ln in wrap(d, idea.get('title', ''), F(17, True), iw - 32, 2):
        T(d, (ix + 16, y), ln, 17, TEXT, True)
        y += 23
    y += 8
    badges(d, ix + 16, y, idea, size=11, h=22)
    y += 40
    T(d, (ix + 16, y), 'Прогноз дохода', 12, DIM)
    fc = idea.get('income_forecast') or '15–40 тыс ₽ / мес'
    T(d, (ix + 16, y + 18), trunc(d, fc, F(15, True), iw - 32), 15, GREEN, True)
    y += 56
    T(d, (ix + 16, y), 'Шаги: 3 из 7 выполнено', 12, MUTED)
    d.rounded_rectangle([ix + 16, y + 10, ix + iw - 16, y + 18], radius=4, fill=PANEL3)
    d.rounded_rectangle([ix + 16, y + 10, ix + 16 + (iw - 32) * 3 // 7, y + 18], radius=4, fill=GREEN)
    y += 36
    steps = (idea.get('steps') or [])[:4]
    for i, st in enumerate(steps):
        done = i < 3
        dot(d, ix + 22, y + 8, 7, GREEN if done else PANEL3)
        if done:
            T(d, (ix + 22, y + 8), '✓', 10, (15, 19, 27), True, 'mm')
        txt = st.get('title', '') if isinstance(st, dict) else str(st)
        T(d, (ix + 38, y + 8), trunc(d, txt, F(12), iw - 60), 12, TEXT if done else MUTED, anchor='lm')
        y += 26
    y = iy + ih - 92
    w = (iw - 32 - 10) // 2
    d.rounded_rectangle([ix + 16, y, ix + 16 + w, y + 34], radius=17, fill=ACCENT)
    T(d, (ix + 16 + w / 2, y + 17), 'Открыть', 13, (15, 19, 27), True, 'mm')
    d.rounded_rectangle([ix + 26 + w, y, ix + iw - 16, y + 34], radius=17, outline=RED, width=1)
    T(d, (ix + 26 + w + (w - 10) / 2, y + 17), 'В архив', 13, RED, True, 'mm')
    T(d, (ix + 16, y + 48), trunc(d, 'Метка: В работе · «проверить площадку»', F(11), iw - 32), 11, DIM)
    img.save(f'{OUT}/variant-1.png')

# ---------------- Variant 2 ----------------
def variant2(ideas):
    img, d = base('Вариант 2 · Канбан')
    topbar(d, x0=16, view='kanban', search_w=360)
    filter_chips(d, 108, x0=16)
    x0, y0 = 16, 152
    gap = 12
    cw = (W - 2 * x0 - 3 * gap) // 4
    ch = H - y0 - 16
    cols = [('Без метки', DIM, 12), ('В работе', AMBER, 31), ('Реализовано', GREEN, 9), ('В архиве', RED, 28)]
    col_ideas = {0: ideas[10:16], 1: ideas[0:5], 2: ideas[20:24], 3: ideas[30:36]}
    for ci, (name, color, count) in enumerate(cols):
        cx = x0 + ci * (cw + gap)
        rr(d, [cx, y0, cx + cw, y0 + ch], r=12, fill=(18, 23, 33), outline=BORDER)
        dot(d, cx + 18, y0 + 22, 5, color)
        T(d, (cx + 32, y0 + 22), name, 14, TEXT, True, anchor='lm')
        pill(d, cx + cw - 44, y0 + 10, str(count), color, h=22, size=12, bold=True)
        yy = y0 + 44
        for k in range(4):
            idea = col_ideas[ci][k] if k < len(col_ideas[ci]) else ideas[(ci * 7 + k * 3) % len(ideas)]
            hh = 132 if k % 2 == 0 else 116
            if yy + hh > y0 + ch - 12:
                break
            card(d, cx + 10, yy, cw - 20, hh, idea, label_color=color, sel=(ci == 1 and k == 1), summary_lines=1)
            yy += hh + 10
    img.save(f'{OUT}/variant-2.png')

# ---------------- Variant 3 ----------------
def variant3(ideas):
    img, d = base('Вариант 3 · Список + превью')
    y = 56
    searchbar(d, 16, y, 360, 36, 'Поиск…  ( / )')
    x = 392
    for label in ['Тип: все ▾', 'Вложения: любые ▾', 'Авто: любая ▾', 'Метка: все ▾']:
        w = pill(d, x, y, label, MUTED, h=36, size=12)
        x += w + 8
    w = d.textlength('+ Новая идея', font=F(13, True)) + 28
    d.rounded_rectangle([W - 16 - w, y, W - 16, y + 36], radius=18, fill=ACCENT)
    T(d, (W - 16 - w / 2, y + 18), '+ Новая идея', 13, (15, 19, 27), True, 'mm')
    lx, ly, lw = 16, 108, 600
    lh = H - ly - 16
    rr(d, [lx, ly, lx + lw, ly + lh], r=12, fill=PANEL, outline=BORDER)
    T(d, (lx + 16, ly + 14), 'Все идеи · 80', 13, MUTED, True)
    pill(d, lx + lw - 76, ly + 6, '24 / стр', DIM, h=22, size=11)
    ry = ly + 40
    rh = 76
    for i in range(9):
        idea = ideas[i * 9 % len(ideas)]
        active = (i == 2)
        if active:
            rr(d, [lx + 8, ry, lx + lw - 8, ry + rh - 8], r=8, fill=PANEL3, outline=ACCENT, width=1)
        lab_col = [AMBER, DIM, AMBER, GREEN, DIM, AMBER, RED, DIM, AMBER][i]
        dot(d, lx + 26, ry + (rh - 8) / 2, 5, lab_col)
        T(d, (lx + 42, ry + 13), trunc(d, idea.get('title', ''), F(14, True), lw - 240), 14, TEXT, True)
        summ = wrap(d, idea.get('summary', '') or '', F(11), lw - 260, 1)
        if summ:
            T(d, (lx + 42, ry + 35), summ[0], 11, MUTED)
        badges(d, lx + 42, ry + rh - 24, idea, size=9, h=16)
        nsteps = len(idea.get('steps') or [])
        T(d, (lx + lw - 16, ry + 13), f'{nsteps} шагов', 11, DIM, anchor='ra')
        ry += rh
    px, py, pw = lx + lw + 16, ly, W - 16 - (lx + lw + 16)
    ph = lh
    rr(d, [px, py, px + pw, py + ph], r=12, fill=PANEL, outline=BORDER)
    idea = ideas[2 * 9 % len(ideas)]
    x = px + 20
    y = py + 16
    T(d, (x, y), trunc(d, idea.get('title', ''), F(19, True), pw - 280), 19, TEXT, True)
    y += 30
    badges(d, x, y, idea, size=11, h=22)
    w = d.textlength('Редактировать', font=F(12)) + 22
    d.rounded_rectangle([px + pw - 16 - w, py + 14, px + pw - 16, py + 44], radius=15, outline=BORDER)
    T(d, (px + pw - 16 - w / 2, py + 29), 'Редактировать', 12, MUTED, anchor='mm')
    w2 = d.textlength('В архив', font=F(12)) + 22
    d.rounded_rectangle([px + pw - 32 - w - w2, py + 14, px + pw - 32 - w, py + 44], radius=15, outline=RED)
    T(d, (px + pw - 32 - w - w2 / 2, py + 29), 'В архив', 12, RED, anchor='mm')
    y += 36
    for ln in wrap(d, idea.get('summary', '') or '', F(13), pw - 40, 3):
        T(d, (x, y), ln, 13, MUTED)
        y += 18
    y += 10
    fc = idea.get('income_forecast') or '20–60 тыс ₽ / мес'
    T(d, (x, y), trunc(d, 'Прогноз: ' + fc, F(13, True), pw - 40), 13, GREEN, True)
    y += 30
    d.line([px + 20, y, px + pw - 20, y], fill=BORDER, width=1)
    y += 12
    T(d, (x, y), 'План', 14, TEXT, True)
    y += 26
    steps = (idea.get('steps') or [])[:5]
    for i, st in enumerate(steps):
        done = i < 2
        dot(d, x + 8, y + 7, 8, GREEN if done else PANEL3)
        if done:
            T(d, (x + 8, y + 7), '✓', 10, (15, 19, 27), True, 'mm')
        txt = st.get('title', '') if isinstance(st, dict) else str(st)
        T(d, (x + 26, y + 7), trunc(d, f'{i+1}. {txt}', F(12), pw - 60), 12, TEXT if done else MUTED, anchor='lm')
        y += 24
    y += 8
    risks = idea.get('risks') or []
    r0 = risks[0] if isinstance(risks, list) and risks else ''
    T(d, (x, y), trunc(d, 'Риски: ' + r0, F(12), pw - 40), 12, AMBER)
    y += 26
    note = idea.get('investment_note') or INV_RU.get(inv_of(idea), '')
    T(d, (x, y), trunc(d, 'Вложения: ' + note, F(12), pw - 40), 12, MUTED)
    y += 28
    d.line([px + 20, y, px + pw - 20, y], fill=BORDER, width=1)
    y += 12
    T(d, (x, y), 'Вложения', 13, MUTED, True)
    tx = x
    for i in range(3):
        c = [ACCENT, TEAL, PURPLE][i]
        rr(d, [tx, y + 24, tx + 92, y + 80], r=8, fill=PANEL2, outline=BORDER)
        d.polygon([(tx + 14, y + 66), (tx + 38, y + 42), (tx + 56, y + 60), (tx + 66, y + 50), (tx + 80, y + 66)], fill=c)
        dot(d, tx + 66, y + 36, 6, AMBER)
        tx += 102
    y += 96
    tags = (idea.get('tags') or [])[:4]
    tx = x
    for t in tags:
        w = pill(d, tx, y, '#' + t, DIM, h=22, size=11)
        tx += w + 6
    pill(d, px + pw - 16 - d.textlength('4 комментария', font=F(11)) - 18, y, '4 комментария', DIM, h=22, size=11)
    img.save(f'{OUT}/variant-3.png')

# ---------------- Variant 4 ----------------
def variant4(ideas):
    img, d = base('Вариант 4 · Витрина')
    topbar(d, x0=16, view='vitrine', search_w=340)
    ty = 108
    rr(d, [16, ty, W - 16, ty + 84], r=12, fill=PANEL, outline=BORDER)
    T(d, (32, ty + 14), 'Теги', 12, DIM, True)
    cloud = [('#python', 24, ACCENT, True), ('#фриланс', 21, TEXT, True), ('#нейросети', 22, TEXT, True), ('#скрипты', 19, MUTED, False), ('#продажи', 21, TEXT, True), ('#дизайн', 16, MUTED, False), ('#копирайтинг', 18, DIM, False), ('#telegram', 20, MUTED, False), ('#видео', 17, MUTED, False), ('#парсинг', 18, DIM, False)]
    x, y = 100, ty + 50
    for word, size, col, bold in cloud:
        w = d.textlength(word, font=F(size, bold))
        if x + w > W - 48:
            x = 100
            y += 36
        T(d, (x, y), word, size, col, bold, anchor='lm')
        x += w + 20
    fy = ty + 96
    x = 16
    groups = [
        ('Тип:', [('Все', True), ('Фриланс', False), ('Бизнес', False), ('Пассив', False), ('Подработка', False)], ACCENT),
        ('Вложения:', [('Любые', True), ('0 ₽', False), ('до 5 тыс', False), ('до 50 тыс', False)], AMBER),
        ('Авто:', [('Любая', True), ('Ручная', False), ('Шаблоны', False), ('Полуавто', False), ('Авто', False)], PURPLE),
    ]
    for glabel, segs, col in groups:
        T(d, (x, fy + 13), glabel, 12, DIM, anchor='lm')
        x += d.textlength(glabel, font=F(12)) + 10
        for name, active in segs:
            w = d.textlength(name, font=F(11, True)) + 18
            if active:
                d.rounded_rectangle([x, fy, x + w, fy + 26], radius=13, fill=col)
                T(d, (x + w / 2, fy + 13), name, 11, (15, 19, 27), True, 'mm')
            else:
                d.rounded_rectangle([x, fy, x + w, fy + 26], radius=13, outline=BORDER)
                T(d, (x + w / 2, fy + 13), name, 11, MUTED, True, 'mm')
            x += w + 6
        x += 16
    x0, y0 = 16, fy + 40
    gap = 14
    cw = (W - 2 * x0 - 2 * gap) // 3
    heights = [[200, 160, 190], [180, 210, 160], [190, 170, 200]]
    for ci in range(3):
        cx = x0 + ci * (cw + gap)
        yy = y0
        for k in range(3):
            hh = heights[ci][k]
            if yy + hh > H - 16:
                break
            idea = ideas[(ci * 9 + k * 5 + 3) % len(ideas)]
            card(d, cx, yy, cw, hh, idea, label_color=[AMBER, DIM, GREEN][k], cover=(k == 0), summary_lines=1 if k == 0 else 2)
            yy += hh + gap
    img.save(f'{OUT}/variant-4.png')

ideas = load_ideas()
print('loaded ideas:', len(ideas), '| sample keys:', sorted(ideas[0].keys()), '| automation in 40th:', ideas[40].get('automation'))
variant1(ideas)
variant2(ideas)
variant3(ideas)
variant4(ideas)
print('saved to', OUT, sorted(os.listdir(OUT)))
