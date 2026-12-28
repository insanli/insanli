#!/usr/bin/env python3
"""Build www.insanlik.tr: the start page, the Reports (Raporlar) section and the Projects pages.

Reads content/ and templates/, writes the finished site to _site/.
GitHub runs this automatically after every change (.github/workflows/deploy.yml).
Local test:  pip install -r requirements.txt && python build.py
"""
import glob
import os
import re
import shutil
import zipfile
import sys

import yaml
from jinja2 import Environment, FileSystemLoader

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, 'content')
OUT = os.path.join(ROOT, '_site')
MONTHS = {
    'en': ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'],
    'tr': ['Ocak', 'Şubat', 'Mart', 'Nisan', 'Mayıs', 'Haziran', 'Temmuz', 'Ağustos', 'Eylül', 'Ekim', 'Kasım', 'Aralık'],
    'ar': ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'],
}
errors = []


def read(path):
    try:
        with open(path, encoding='utf-8') as f:
            return yaml.safe_load(f) or {}
    except yaml.YAMLError as e:
        errors.append(f'{os.path.relpath(path, ROOT)}: could not be read ({e}). Check colons, quotes and indentation.')
        return {}


def fmt_period(value, lang):
    m = re.match(r'(\d{4})-(\d{1,2})', str(value or ''))
    return f'{MONTHS[lang][int(m.group(2)) - 1]} {m.group(1)}' if m else str(value or '')


def fmt_date(value, lang):
    m = re.match(r'(\d{4})-(\d{1,2})-(\d{1,2})', str(value or ''))
    return f'{int(m.group(3))} {MONTHS[lang][int(m.group(2)) - 1]} {m.group(1)}' if m else str(value or '')


def localize_prices(html, lang):
    """$4.50 -> $4,50 ; $2,250 -> $2.250 ; $9870.00 -> $9.870,00 (English digits in every language)."""
    def one(m):
        raw = m.group(2).replace(',', '')
        whole, _, dec = raw.partition('.')
        out = f'{int(whole):,}'.replace(',', '.') + (',' + dec if dec else '')
        return (m.group(1) or '') + out
    return re.sub(r'(\$)?(\d[\d,]*(?:\.\d+)?)(?(1)|(?=\s?\$))', one, html)


# Gaza "Food Security" table: (price now on the site, new price), in the order they appear on the page:
# unit cost, then "funding from" for GAZ-I001, I002, I003, I004, I005, I006, I007, I071, I072, I073, I074
GAZA_FOOD = [
    (4.5, '5.50'), (2250, '2,750'),
    (220, '245.00'), (1320, '1,470'),
    (165, '165.00'), (990, '990'),
    (20, '30.00'), (4000, '6,000'),
    (2.2, '2.20'), (2200, '2,200'),
    (33, '47.00'), (3300, '4,700'),
    (50, '60.00'), (5000, '6,000'),
    (9870, '10,164.00'), (9870, '10,000'),      # "funding from" rounded (Excel update, 7 Nov 2026)
    (39600, '43,560.00'), (39600, '43,500'),
    (7770, '6,930.00'), (7770, '6,900'),
    (30600, '29,700.00'), (30600, '29,500'),
]

# Other rows of the Gaza page: code -> (unit cost, funding from)
GAZA_ROWS = {
    'GAZ-I082': ('34.00', '34'),   # Hygiene & Personal Care Kit: new contents (see GAZA_KITS) cost $34
}

# Gaza aid packages, "View contents" pages (Excel update, 7 Nov 2026).
# Totals are the Excel totals; unit price = row total / quantity, so every row and the package total add up.
GAZA_KITS = {
    # Vegetable Basket: whole list replaced. (Turkish, English, Arabic name), size, unit, quantity, unit price
    'gaz-i006': {'total': 47, 'rows': [
        (('Havuç', 'Carrot', 'جزر'), ('1 KG', '1 KG', '1 كغ'), ('KG', 'KG', 'كغ'), 1, 3.50),
        (('Limon', 'Lemons', 'ليمون'), ('1', '1', '1'), ('PAKET', 'PACK', 'عبوة'), 1, 3.50),
        (('Portakal', 'Oranges', 'برتقال'), ('1 KG', '1 KG', '1 كغ'), ('KG', 'KG', 'كغ'), 1, 4.40),
        (('Elma', 'Apples', 'تفاح'), ('1 KG', '1 KG', '1 كغ'), ('KG', 'KG', 'كغ'), 1, 5.40),
        (('Sarımsak', 'Garlic', 'ثوم'), ('1', '1', '1'), ('PAKET', 'PACK', 'عبوة'), 1, 2.00),
        (('Yeşil biber', 'Green Peppers', 'فلفل أخضر'), ('250 G', '250 G', '250 G'), ('G', 'G', 'G'), 1, 2.40),
        (('Salatalık', 'Cucumbers', 'خيار'), ('1 KG', '1 KG', '1 كغ'), ('KG', 'KG', 'كغ'), 1, 4.40),
        (('Patlıcan', 'Eggplant', 'باذنجان'), ('1 KG', '1 KG', '1 كغ'), ('KG', 'KG', 'كغ'), 1, 4.40),
        (('Soğan', 'Onions', 'بصل'), ('1 KG', '1 KG', '1 كغ'), ('KG', 'KG', 'كغ'), 1, 3.00),
        (('Domates', 'Tomatoes', 'بندورة'), ('1 KG', '1 KG', '1 كغ'), ('KG', 'KG', 'كغ'), 2, 5.50),
        (('Patates', 'Potatoes', 'بطاطا'), ('1 KG', '1 KG', '1 كغ'), ('KG', 'KG', 'كغ'), 1, 3.00),
    ]},
    # Food Parcel and Hygiene Kit: same items and quantities as before, new unit prices (in page order)
    'gaz-i007': {'total': 60, 'prices': [2.55, 1.80, 1.65, 1.75, 1.25, 2.30, 11.00, 1.10, 1.10, 1.10,
                                         3.65, 2.25, 4.50, 2.75, 2.60, 1.10, 3.70]},
    'gaz-i082': {'total': 34, 'prices': [3.20, 1.15, 1.80, 4.40, 0.675, 2.75, 0.50, 1.50, 4.50, 4.50]},
}
REGION_ORDER = []   # filled from settings.yml (region_order) when the build starts


def region_pos(slug):
    """Place of a region in the top-bar menus (settings.yml region_order); regions not in the list go last."""
    return REGION_ORDER.index(slug) if slug in REGION_ORDER else len(REGION_ORDER)


def by_region(items, attr='country'):
    """Template filter: the same list in region order (the order of everything else stays as it was)."""
    get = lambda x: x.get(attr) if isinstance(x, dict) else getattr(x, attr, None)
    return sorted(items, key=lambda x: region_pos(get(x)))


LANG_INDEX = {'tr': 0, 'en': 1, 'ar': 2}


def money(v):
    """3.5 -> '3.50', 0.675 -> '0.68' (two decimals, the page's own format; localize_prices adds the comma later)."""
    from decimal import Decimal, ROUND_HALF_UP
    return str(Decimal(str(v)).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def set_row_prices(html, code, unit, funding):
    """In the table row of one intervention, write the unit cost (first amount) and funding from (last amount)."""
    def row(m):
        s = m.group(0)
        a = list(re.finditer(r'<strong>\$[\d.,]+</strong>', s))
        if len(a) != 2:
            return s
        return s[:a[0].start()] + f'<strong>${unit}</strong>' + s[a[0].end():a[1].start()] + f'<strong>${funding}</strong>' + s[a[1].end():]
    return re.subn(r'<tr id="%s">.*?</tr>' % re.escape(code), row, html, count=1, flags=re.S)


def update_kit(html, lang, kit):
    """Rewrite the contents table of an aid package page, its total and the price at the top. Returns (html, ok)."""
    m = re.search(r'(<tbody>)(.*?)(</tbody>)', html, re.S)
    if not m:
        return html, False
    old_rows = re.findall(r'<tr>.*?</tr>', m.group(2), re.S)
    new_rows, total = [], 0
    if 'rows' in kit:
        i = LANG_INDEX[lang]
        for names, size, unit, qty, price in kit['rows']:
            total += qty * price
            new_rows.append(f'<tr><td>{names[i]}</td><td>{size[i]}</td><td>{unit[i]}</td><td>{qty}</td>'
                            f'<td class="num">${money(price)}</td><td class="num">${money(qty * price)}</td></tr>')
    else:
        if len(old_rows) != len(kit['prices']):
            return html, False
        for r, price in zip(old_rows, kit['prices']):
            cells = re.findall(r'<td[^>]*>(.*?)</td>', r, re.S)
            qty = int(cells[3])
            total += qty * price
            new_rows.append(re.sub(r'<td class="num">\$[\d.,]+</td><td class="num">\$[\d.,]+</td>',
                                   f'<td class="num">${money(price)}</td><td class="num">${money(qty * price)}</td>', r, count=1))
    if abs(total - kit['total']) > 0.001:
        return html, False
    html = html[:m.start(2)] + '\n' + ''.join(new_rows) + html[m.end(2):]
    html = re.sub(r'(<tfoot>.*?<td class="num">)\$[\d.,]+(</td>)', r'\g<1>$' + money(total) + r'\g<2>', html, count=1, flags=re.S)
    html = re.sub(r'(<div class="kit-price">.*?<strong>)\$[\d.,]+(</strong>)', r'\g<1>$' + money(total) + r'\g<2>', html, count=1, flags=re.S)
    return html, True

# Sentence shown under the title of the Gaza quick-funding page (replaces the old sentence)
HERO_TEXT = {
    'tr': 'Gıda Güvenliği • Su, Sanitasyon ve Hijyen • Sağlık • Barınma ve Temel İhtiyaç Malzemeleri • Eğitim ve Toplum Hizmetleri',
    'en': 'Food Security • Water, Sanitation and Hygiene • Health • Shelter and Basic Needs Supplies • Education and Community Services',
    'ar': 'الأمن الغذائي • المياه والصرف الصحي والنظافة • الصحة • المأوى والمستلزمات الأساسية • التعليم والخدمات المجتمعية',
}


def replace_hero_text(html, lang):
    """Replace the intro sentence under the page title (the first <p> right after the first </h1>)."""
    return re.subn(r'(</h1>(?:(?!<h[12][\s>]|<p[\s>]|</section).)*?<p(?:\s[^>]*)?>)[^<]{10,400}(</p>)',
                   lambda m: m.group(1) + HERO_TEXT[lang] + m.group(2), html, count=1, flags=re.S)


def override_prices(html, pairs):
    """Go through the $ amounts in page order. When an amount equals the next expected old price, write the new one."""
    state = [0]

    def one(m):
        if state[0] >= len(pairs):
            return m.group(0)
        s = m.group(1)
        v = float(s.replace('.', '') if re.fullmatch(r'\d{1,3}(?:\.\d{3})+', s) else s.replace(',', ''))
        old, new = pairs[state[0]]
        if abs(v - old) < 0.001:
            state[0] += 1
            return '$' + new
        return m.group(0)
    out = re.sub(r'\$(\d[\d,.]*\d|\d)', one, html)
    return out, state[0]


# Dollar sign after the amount on every page: $28.350 -> 28.350 $ ; $2.57 billion -> 2.57 billion $.
# Done last, so all price rules above still work on the original "$28.350" form.
# Arabic pages: invisible left-to-right marks keep the $ on the right of the number (instead of jumping to the left).
DOLLAR = re.compile(r'(?<![\w$])\$(\d(?:[\d.,]*\d)?)(\s(?:million|billion|thousand|trillion)\b)?')


def dollar_right(html, lang):
    def one(m):
        out = m.group(1) + (m.group(2) or '') + ' $'
        return '‎' + out + '‎' if lang == 'ar' else out
    parts = re.split(r'(<script\b.*?</script>|<style\b.*?</style>)', html, flags=re.S)
    return ''.join(p if p.startswith(('<script', '<style')) else DOLLAR.sub(one, p) for p in parts)


# Gaza Quick Funding (Acil Müdahaleler) page and its "View contents" pages, from content/gaza-quick-funding.yml:
# every number is written exactly as the Excel file shows it (no dots/commas swapped, no cents added).
QMARK = ('background-color:#ffd2d2;width:fit-content;max-width:100%;padding:0 .25em;margin-inline-start:-.25em;border-radius:3px;'
         '-webkit-box-decoration-break:clone;box-decoration-break:clone')   # Gaza rows with mark: true (name, unit price, funding)


def gaza_rows(html, lang, G):
    """Write unit cost, unit, recommended minimum and funding from of every row. Returns (html, rows written)."""
    from html import escape
    i, done = LANG_INDEX[lang], 0
    pick = lambda r, k: (r.get(k) or [None, None, None])[i]
    for r in G.get('rows', []):   # remove: true -> the row is taken off; after: CODE -> a new row is added below that row
        if r.get('remove'):
            html, k = re.subn(r'\s*<tr id="%s">.*?</tr>' % re.escape(r['code']), '', html, count=1, flags=re.S)
            done += k
        elif r.get('after') and f'<tr id="{r["code"]}">' not in html:
            m = re.search(r'<tr id="%s">.*?</tr>' % re.escape(r['after']), html, re.S)
            if m:
                new = m.group(0).replace(f'<tr id="{r["after"]}">', f'<tr id="{r["code"]}">', 1)
                new = new.replace(f'<span class="pcard-code">{r["after"]}</span>', f'<span class="pcard-code">{escape(r["code"])}</span>', 1)
                html = html[:m.end()] + '\n          ' + new + html[m.end():]
    for r in G.get('rows', []):
        if r.get('remove'):
            continue
        m = re.search(r'(<tr id="%s">)(.*?)(</tr>)' % re.escape(r['code']), html, re.S)
        if not m:
            continue
        tds = re.findall(r'(<td[^>]*>)(.*?)(</td>)', m.group(2), re.S)
        if len(tds) != 4:
            continue
        cells = [list(t) for t in tds]
        if pick(r, 'title'):
            cells[0][1] = re.sub(r'(<strong class="qtitle">).*?(</strong>)', lambda k: k.group(1) + escape(pick(r, 'title')) + k.group(2), cells[0][1], count=1, flags=re.S)
        if pick(r, 'note'):   # technical detail under the name (size, brand, depth ...)
            cells[0][1] = re.sub(r'(<strong class="qtitle">.*?</strong>)', lambda k: k.group(1) + f'<span class="qnote">{escape(pick(r, "note"))}</span>', cells[0][1], count=1, flags=re.S)
        if r.get('mark'):   # mark: true -> light red highlighter behind the name
            cells[0][1] = cells[0][1].replace('<strong class="qtitle">', '<strong class="qtitle" style="%s">' % QMARK, 1)
        cells[1][1] = re.sub(r'<strong>\$[\d.,]+</strong>', lambda k: f'<strong>${r["price"]}</strong>', cells[1][1], count=1)
        if r.get('mark'):   # the unit price gets the same light red highlighter
            cells[1][1] = cells[1][1].replace('<strong>$', '<strong style="%s">$' % QMARK, 1)
        per = pick(r, 'per')   # the unit of the file: "Öğün" -> "Öğün başına" / "per Meal" / "لكل وجبة"
        unit = pick(r, 'unit') or (per and {'tr': f'{per} başına', 'en': f'per {per}', 'ar': f'لكل {per}'}[lang])
        if unit:
            cells[1][1] = re.sub(r'(<span class="qunit">).*?(</span>)', lambda k: k.group(1) + escape(unit) + k.group(2), cells[1][1], count=1, flags=re.S)
        old_unit = re.sub(r'^\s*[\d.,]+\s*', '', cells[2][1]).strip()
        min_unit = pick(r, 'min_unit') or per
        cells[2][1] = f'{r["min"]} ' + (escape(min_unit) if min_unit else old_unit)
        cells[3][1] = re.sub(r'<strong>\$[\d.,]+</strong>', lambda k: f'<strong>${r["funding"]}</strong>', cells[3][1], count=1)
        if r.get('mark'):   # and the funding amount
            cells[3][1] = cells[3][1].replace('<strong>$', '<strong style="%s">$' % QMARK, 1)
        if r.get('thousand') and lang == 'tr':      # "1.000 Litre" is written "1,000" in the file
            for c in cells[:3]:
                c[1] = c[1].replace('1.000', '1,000')
        inner = m.group(2)
        for (o, old, c), new in zip(tds, cells):
            inner = inner.replace(o + old + c, o + new[1] + c, 1)
        html = html[:m.start(2)] + inner + html[m.end(2):]
        done += 1
    return html, done


def gaza_kit(html, lang, kit, head=None):
    """Rewrite the contents table, its total, the price at the top (and the intro / title when given). Returns (html, ok).
    With a table header (head): columns item | brand / details | packaging / size | quantity | unit price | total, then the
    carton / transport / labour / administrative lines of the file (kit['costs'])."""
    from html import escape
    i = LANG_INDEX[lang]
    if not re.search(r'<tbody>.*?</tbody>', html, re.S):
        return html, False
    if head:
        html = re.sub(r'<thead>.*?</thead>', lambda m: '<thead><tr>' + ''.join(f'<th>{escape(h)}</th>' for h in head[i]) + '</tr></thead>', html, count=1, flags=re.S)
        rows = ''.join(f'<tr><td>{escape(n[i])}</td><td>{escape(b[i]) if b else "–"}</td><td>{escape(sz[i])}</td><td>{q}</td>'
                       f'<td class="num">${p}</td><td class="num">${t}</td></tr>' for n, b, sz, q, p, t in kit['items'])
        rows += ''.join(f'<tr class="kit-cost{" first" if k == 0 else ""}"><td>{escape(n[i])}</td><td></td><td>{escape(b[i]) if b else ""}</td>'
                        f'<td>{q}</td><td></td><td class="num">${t}</td></tr>' for k, (n, b, q, t) in enumerate(kit.get('costs', [])))
    else:
        rows = ''.join(f'<tr><td>{escape(n[i])}</td><td>{escape(sz[i])}</td><td>{escape(u[i])}</td><td>{q}</td>'
                       f'<td class="num">${p}</td><td class="num">${t}</td></tr>' for n, sz, u, q, p, t in kit['items'])
    html = re.sub(r'(<tbody>).*?(\s*</tbody>)', lambda m: m.group(1) + '\n' + rows + m.group(2), html, count=1, flags=re.S)
    html = re.sub(r'(<tfoot>.*?<td class="num">)\$[\d.,]+(</td>)', lambda m: m.group(1) + '$' + kit['total'] + m.group(2), html, count=1, flags=re.S)
    html = re.sub(r'(<div class="kit-price">.*?<strong>)\$[\d.,]+(</strong>)', lambda m: m.group(1) + '$' + kit['price'] + m.group(2), html, count=1, flags=re.S)
    if (kit.get('lead') or [None] * 3)[i]:
        html = re.sub(r'(<p class="lead">).*?(</p>)', lambda m: m.group(1) + escape(kit['lead'][i]) + m.group(2), html, count=1, flags=re.S)
    if (kit.get('title') or [None] * 3)[i]:
        old = re.search(r'<h1>(.*?)</h1>', html, re.S).group(1)
        html = html.replace(old, escape(kit['title'][i]))
    return html, True


# Acil Müdahaleler (Quick Funding): "Güncelleme Tarihi" and "Geçerlilik Tarihi" of the prices, shown once on the overview
# page and on every country page with prices, next to the section buttons (content/quick-funding-dates.yml)


def qf_validity(html, lang, D):
    """Put the two dates next to the section buttons (country page) or under the intro (overview page), once. Returns (html, ok)."""
    from html import escape
    if 'class="qvalid' in html:
        return html, False
    i = LANG_INDEX[lang]
    L = D.get('labels') or {}
    items = ''.join(f'<span class="qvalid-item"><span>{escape(L[k][i])}:</span> <strong>{escape(str(D[k]))}</strong></span>'
                    for k in ('updated', 'valid_until') if D.get(k))
    if not items:
        return html, False
    m = re.search(r'<nav class="jump">.*?</nav>', html, re.S)
    if m:   # country page: on the right of the section buttons, just above the tables
        return html[:m.start()] + f'<div class="qtop">{m.group(0)}<div class="qvalid" role="note">{items}</div></div>' + html[m.end():], True
    m = re.search(r'<p class="center text-lg">.*?</p>', html, re.S)   # overview page: under "choose a country"
    if m and '<div class="tiles">' in html:
        return html[:m.end()] + f'\n    <div class="qvalid center" role="note">{items}</div>' + html[m.end():], True
    return html, False


# Yemen Quick Funding page: extra rows and "View contents" pages from content/yemen-quick-funding.yml
def yemen_amount(v, whole=False):
    """Written like the existing Yemen rows: unit cost $6600.00, funding from $6,600 (thousands get dots later)."""
    from decimal import Decimal, ROUND_HALF_UP
    d = Decimal(str(v))
    if not whole:
        return f'{d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)}'
    if d >= 1000 or d == d.to_integral_value():
        return f'{int(d.quantize(Decimal("1"), rounding=ROUND_HALF_UP)):,}'
    return f'{d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)}'


def yemen_rows(html, lang, Y):
    """Add the rows at the end of their table (sector). Returns (html, rows added)."""
    from html import escape
    i = LANG_INDEX[lang]
    lab = Y.get('labels', {})
    link = re.search(r'<a class="tbl-link" href="/%s/kits/yem-qi-049/">.*?</a>' % lang, html, re.S)
    added = 0
    for r in Y.get('rows', []):
        if f'<tr id="{r["code"]}">' in html:
            continue
        lines = []
        if r.get('details'):
            lines.append(escape(r['details'][i]))
        extra = [escape(r['place'][i])] if r.get('place') else []
        if r.get('beneficiaries'):
            extra.append(escape(lab['beneficiaries'][i] + r['beneficiaries'][i]))
        if r.get('duration'):
            extra.append(escape(lab['duration'][i] + r['duration'][i]))
        if extra:
            lines.append(' · '.join(extra))
        notes = ''.join(f'<span class="qnote">{x}</span>' for x in lines)
        kit = link.group(0).replace('yem-qi-049', r['kit']) if r.get('kit') and link else ''
        row = (f'          <tr id="{r["code"]}">\n'
               f'            <td><span class="pcard-code">{r["code"]}</span><strong class="qtitle">{escape(r["title"][i])}</strong>\n{notes}{kit}</td>\n'
               f'            <td class="num"><strong>${yemen_amount(r["price"])}</strong><span class="qunit">{escape(r["unit"][i])}</span></td>\n'
               f'            <td>{escape((r.get("min") or lab["flexible"])[i])}</td>\n'
               f'            <td class="num"><strong>${yemen_amount(r.get("funding", r["price"]), whole=True)}</strong></td>\n'
               f'          </tr>\n')
        m = re.search(r'<div class="qcat" id="%s">.*?(\s*</tbody>)' % re.escape(r['sector']), html, re.S)
        if not m:
            continue
        html = html[:m.start(1)] + '\n' + row.rstrip('\n') + html[m.start(1):]
        added += 1
    return html, added


def yemen_kits(Y, langs):
    """Create the "View contents" pages, copied from the YEM-QI-049 page in each language."""
    from html import escape, unescape
    made = 0
    for l in langs:
        src = os.path.join(OUT, l, 'kits', 'yem-qi-049', 'index.html')
        if not os.path.exists(src):
            continue
        base = open(src, encoding='utf-8').read()
        old_title = re.search(r'<h1>(.*?)</h1>', base, re.S).group(1)
        old_lead = re.search(r'<p class="lead">(.*?)</p>', base, re.S).group(1)
        i = LANG_INDEX[l]
        for k in Y.get('kits', []):
            row = next(r for r in Y['rows'] if r['code'] == k['code'])
            html = base.replace('yem-qi-049', k['slug']).replace('YEM-QI-049', k['code'])
            html = html.replace(old_title, escape(row['title'][i])).replace(old_lead, escape(k['lead'][i]))
            if unescape(old_lead) != old_lead:
                html = html.replace(unescape(old_lead), escape(k['lead'][i]))
            rows = []
            for names, size, unit, qty, price in k['items']:
                q = f'{qty:g}'.replace('.', ',') if l == 'tr' else f'{qty:g}'
                p = (f'${yemen_amount(price)}', f'${yemen_amount(qty * price)}') if price is not None else ('—', '—')
                rows.append(f'<tr><td>{escape(names[i])}</td><td>{escape(size[i])}</td><td>{escape(unit[i])}</td><td>{q}</td>'
                            f'<td class="num">{p[0]}</td><td class="num">{p[1]}</td></tr>')
            html = re.sub(r'(<tbody>).*?(\s*</tbody>)', lambda m: m.group(1) + '\n' + ''.join(rows) + m.group(2), html, count=1, flags=re.S)
            total = f'${yemen_amount(k["total"])}'
            html = re.sub(r'(<tfoot>.*?<td class="num">)\$[\d.,]+(</td>)', lambda m: m.group(1) + total + m.group(2), html, count=1, flags=re.S)
            html = re.sub(r'(<div class="kit-price"><span class="small-label">).*?(</span><strong>)\$[\d.,]+(</strong>)',
                          lambda m: m.group(1) + escape(k['label'][i]) + m.group(2) + total + m.group(3), html, count=1, flags=re.S)
            os.makedirs(os.path.join(OUT, l, 'kits', k['slug']), exist_ok=True)
            with open(os.path.join(OUT, l, 'kits', k['slug'], 'index.html'), 'w', encoding='utf-8') as fh:
                fh.write(html)
            made += 1
    return made


# Other countries' Quick Funding pages: price updates, extra rows and "View contents" pages from
# content/<country>-quick-funding.yml (update: / rows: / kits:), e.g. content/sudan-quick-funding.yml
QF_LIST_ICON = ('<svg class="icon " viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
                'stroke-linejoin="round" aria-hidden="true"><path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/></svg>')


def country_rows(html, lang, C):
    """Update rows already on the page, add the "View contents" links and the new rows. Returns (html, rows updated, rows added)."""
    from html import escape
    i = LANG_INDEX[lang]
    html, upd = gaza_rows(html, lang, {'rows': C.get('update') or []})
    for r in C.get('update') or []:
        if r.get('kit') and f'/kits/{r["kit"]}/' not in html:
            link = f'<a class="tbl-link" href="/{lang}/kits/{r["kit"]}/">{QF_LIST_ICON} {escape(C["link"][i])}</a>'
            html = re.sub(r'(<tr id="%s">\s*<td>.*?)(</td>)' % re.escape(r['code']), lambda m: m.group(1) + link + m.group(2), html, count=1, flags=re.S)
    added = 0
    for r in C.get('rows') or []:
        if f'<tr id="{r["code"]}">' in html:
            continue
        note = f'<span class="qnote">{escape(r["note"][i])}</span>' if r.get('note') else ''
        row = (f'          <tr id="{r["code"]}">\n'
               f'            <td><span class="pcard-code">{r["code"]}</span><strong class="qtitle">{escape(r["title"][i])}</strong>\n{note}</td>\n'
               f'            <td class="num"><strong>${r["price"]}</strong><span class="qunit">{escape(r["unit"][i])}</span></td>\n'
               f'            <td>{escape(r["min"][i])}</td>\n'
               f'            <td class="num"><strong>${r["funding"]}</strong></td>\n'
               f'          </tr>')
        m = re.search(r'<div class="qcat" id="%s">.*?(\s*</tbody>)' % re.escape(r['sector']), html, re.S)
        if not m:
            continue
        html = html[:m.start(1)] + '\n' + row + html[m.start(1):]
        added += 1
    return html, upd, added


def country_kits(C, langs, country, names=None):
    """Create the "View contents" pages, copied from the EGY-QI-016 page in each language. Table: item | quantity | unit price | total."""
    from html import escape
    made = 0
    for l in langs:
        src = os.path.join(OUT, l, 'kits', 'egy-qi-016', 'index.html')
        if not os.path.exists(src):
            continue
        base = open(src, encoding='utf-8').read()
        i = LANG_INDEX[l]
        for k in C.get('kits') or []:
            row = next((r for r in (C.get('update') or []) + (C.get('rows') or []) if r['code'] == k['code']), {})
            name = escape((row.get('title') or [''] * 3)[i], quote=False)
            page = os.path.join(OUT, l, 'quick-funding', country, 'index.html')
            if not name and os.path.exists(page):   # the name of the row on the price page
                mt = re.search(r'<tr id="%s">.*?<strong class="qtitle">(.*?)</strong>' % re.escape(k['code']), open(page, encoding='utf-8').read(), re.S)
                name = mt.group(1).strip() if mt else ''
            if not name:   # empty in the portfolio (Arabic): content/quick-funding-names.yml
                name = escape((((names or {}).get(l) or {}).get(k['code']) or {}).get('title') or k['code'], quote=False)
            html = base.replace('egy-qi-016', k['slug']).replace('EGY-QI-016', k['code'])
            html = re.sub(r'<h1>.*?</h1>', lambda m: f'<h1>{name}</h1>', html, count=1, flags=re.S)
            html = re.sub(r'<title>[^<]*</title>', lambda m: f'<title>{name} | İnsanlık Eli</title>', html, count=1)
            html = re.sub(r'(<meta property="og:title" content=")[^"]*(")', lambda m: m.group(1) + name.replace('"', '&quot;') + m.group(2), html, count=1)
            lead = escape(k['lead'][i])
            html = re.sub(r'(<p class="lead">).*?(</p>)', lambda m: m.group(1) + lead + m.group(2), html, count=1, flags=re.S)
            html = re.sub(r'(<meta (?:name="description"|property="og:description") content=")[^"]*(")', lambda m: m.group(1) + lead + m.group(2), html)
            html = html.replace("--bg:url('/img/countries/gaza.jpg')", f"--bg:url('/img/countries/{country}.jpg')", 1)
            html = re.sub(r'<thead>.*?</thead>', lambda m: '<thead><tr>' + ''.join(f'<th>{escape(h)}</th>' for h in k['head'][i]) + '</tr></thead>',
                          html, count=1, flags=re.S)
            rows = ''.join(f'<tr><td>{escape(n[i])}</td><td>{escape(q[i])}</td><td class="num">${p}</td><td class="num">${t}</td></tr>'
                           for n, q, p, t in k['items'])
            html = re.sub(r'(<tbody>).*?(\s*</tbody>)', lambda m: m.group(1) + '\n' + rows + m.group(2), html, count=1, flags=re.S)
            html = re.sub(r'(<tfoot><tr><td colspan=")\d+(">.*?<td class="num">)\$[\d.,]+(</td>)',
                          lambda m: m.group(1) + str(len(k['head'][i]) - 1) + m.group(2) + '$' + k['total'] + m.group(3), html, count=1, flags=re.S)
            html = re.sub(r'(<div class="kit-price"><span class="small-label">).*?(</span><strong>)\$[\d.,]+(</strong>)',
                          lambda m: m.group(1) + escape(k['label'][i]) + m.group(2) + '$' + k['price'] + m.group(3), html, count=1, flags=re.S)
            os.makedirs(os.path.join(OUT, l, 'kits', k['slug']), exist_ok=True)
            with open(os.path.join(OUT, l, 'kits', k['slug'], 'index.html'), 'w', encoding='utf-8') as fh:
                fh.write(html)
            made += 1
    return made


def qf_count(html, lang, slug, n):
    """Number of interventions on the tiles that open a country's price page (overview, Projects page). Returns (html, k)."""
    html, a = re.subn(r'(<a class="opp" href="/%s/quick-funding/%s/"[^>]*>(?:(?!</a>).)*?<strong>)\d+(</strong>)' % (lang, slug),
                      lambda m: m.group(1) + str(n) + m.group(2), html, flags=re.S)
    html, b = re.subn(r'(href="/%s/quick-funding/%s/"[^>]*>\s*<span class="tile-name">[^<]*</span>\s*<span class="tile-text">)\d+' % (lang, slug),
                      lambda m: m.group(1) + str(n), html)
    return html, a + b

# Project cards (Projects list, country pages, "related projects"): the short description is shown
# only on the project's own page; the cards show its Target Beneficiaries and Duration instead,
# copied from the figures strip at the top of that page (so they are always the same, in every language).
FACT_LABELS = {
    'beneficiaries': ('Target Beneficiaries', 'Hedef Faydalanıcı', 'المستفيدون المستهدفون'),
    'duration': ('Duration', 'Süre', 'مدة التنفيذ'),
}
FACT_ICONS = {
    'beneficiaries': '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    'duration': '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
}
# small grey line under a number that only repeats the label ("3000 · target beneficiaries") is left off the card
FACT_PLAIN_NOTES = ('target beneficiaries', 'hedef faydalanıcı', 'مستفيداً مستهدفاً')
# not filled in yet on the project page: the card shows nothing for it until it is
FACT_PLACEHOLDERS = ('TO BE ADDED', 'EKLENECEK', 'سيُضاف')


def project_facts(lang):
    """{project code: [(kind, label, value, note), ...]} read from each project page of one language."""
    facts = {}
    for f in glob.glob(os.path.join(OUT, lang, 'projects', '*', 'index.html')):
        code = os.path.basename(os.path.dirname(f))
        m = re.search(r'<section class="stats-strip">(.*?)</section>', open(f, encoding='utf-8').read(), re.S)
        if not m:
            continue
        found = {}
        for st in re.findall(r'<div class="st">(.*?)</div>', m.group(1), re.S):
            label = re.search(r'<span class="small-label">(.*?)</span>', st, re.S)
            value = re.search(r'<strong>(.*?)</strong>', st, re.S)
            note = re.search(r'<span class="st-note">(.*?)</span>', st, re.S)
            if not (label and value):
                continue
            label, value, note = label.group(1).strip(), value.group(1).strip(), (note.group(1).strip() if note else '')
            kind = next((k for k, names in FACT_LABELS.items() if label in names), None)
            if not kind or not value or value in FACT_PLACEHOLDERS:
                continue
            if not value[:1].isdigit() or note.lower() in FACT_PLAIN_NOTES:
                note = ''
            found[kind] = (kind, label, value, note)
        facts[code] = [found[k] for k in FACT_LABELS if k in found]
    return facts


def facts_html(rows):
    out = []
    for kind, label, value, note in rows:
        icon = ('<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" '
                'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + FACT_ICONS[kind] + '</svg>')
        val = f'<strong>{value}</strong>' + (f' <span class="pcard-fact-note">{note}</span>' if note else '')
        out.append(f'<div class="pcard-fact pcard-fact-{kind}">{icon}<div><span class="small-label">{label}</span>'
                   f'<span class="pcard-fact-val">{val}</span></div></div>')
    return '<div class="pcard-facts">' + ''.join(out) + '</div>' if out else ''


def cards_with_facts(html, lang, facts):
    """Every project card on the page: description out, beneficiaries + duration in. Returns (html, cards changed)."""
    n = [0]

    def card(m):
        rows = facts.get(m.group(2))
        if rows is None:
            print(f'  note: no project page found for card {m.group(2)} ({lang})')
        body, k = re.subn(r'<p class="pcard-text">.*?</p>', lambda _: facts_html(rows or []), m.group(3), count=1, flags=re.S)
        n[0] += k
        return m.group(1) + body + '</a>'
    out = re.sub(r'(<a class="pcard"[^>]*\bhref="/%s/projects/([^/"]+)/"[^>]*>)(.*?)</a>' % lang, card, html, flags=re.S)
    return out, n[0]


def project_country_tiles(html, lang, out):
    """Projects page: the projects are not listed at once. Under the Sector / Country boxes every country has a row with
    the same tiles as on its own page (36 Projects / 43 Quick Interventions / Humanitarian Situation Update) under the
    country name; the Projects tile opens the projects of that country. Choosing a sector or a country in the boxes
    narrows the rows (main.js also puts the number of matching projects on the Projects tile). A link that names a country
    or a sector (.../projects/?country=gaza) lists the projects straight away. Returns (html, number of rows)."""
    sel = re.search(r'<select data-filter="country">(.*?)</select>', html, re.S)
    names = dict(re.findall(r'<option value="([^"]+)">([^<]+)</option>', sel.group(1))) if sel else {}
    slugs = [os.path.basename(os.path.dirname(f)) for f in glob.glob(os.path.join(out, lang, 'areas', '*', 'index.html'))]
    rows = []
    for slug in sorted(slugs, key=region_pos):
        page = open(os.path.join(out, lang, 'areas', slug, 'index.html'), encoding='utf-8').read()
        m = re.search(r'<div class="opps">.*?</div>', page, re.S)
        h1 = re.search(r'<h1>(.*?)</h1>', page, re.S)
        name = (names.get(slug) or (h1.group(1) if h1 else '')).strip()
        if not m or not name:
            continue
        tiles = m.group(0).replace('href="#', f'href="/{lang}/areas/{slug}/#')   # "Learn more" opens that part of the country page
        rows.append(f'<div class="country-row" data-country="{slug}"><h2 class="bar-title">{name}</h2>{tiles}</div>')
    grid = re.search(r'<div class="grid g3" id="plist">', html)
    if not rows or not grid:
        return html, 0
    block = ('<script>if(/[?&](country|sector)=[^&]/.test(location.search)&&!/[?&]view=tiles/.test(location.search))'
             'document.documentElement.classList.add("plist-on")</script>'
             '<noscript><style>#ptiles{display:none}#ptiles~#plist{display:grid}</style></noscript>\n'
             '<div class="country-tiles" id="ptiles">' + ''.join(rows) + '</div>\n')
    return html[:grid.start()] + block + html[grid.start():], len(rows)


# New projects that are not in the Zoho portfolio yet (content/extra-projects.yml). Each page is a copy of a project page
# of the same country (same design) with the texts of the file; its card is put next to that project's card on the
# Projects page and the country's "Projects" tile counts it. Links may be written /tr/projects/X/ or X/index.html.
def extra_projects(EP, langs, out=None):
    """Make the pages and cards of content/extra-projects.yml. Returns the number of pages made."""
    from html import escape
    from urllib.parse import quote
    out = out or OUT
    esc = lambda v: escape(str(v), quote=True).replace('&#x27;', '&#39;')
    made = 0
    for p in EP.get('projects') or []:
        code, src_code = p['code'], p['copy_of']
        for l in langs:
            d = p.get(l) or {}
            src = os.path.join(out, l, 'projects', src_code, 'index.html')
            dst = os.path.join(out, l, 'projects', code, 'index.html')
            if not d or not os.path.exists(src) or os.path.exists(dst):
                continue
            html = open(src, encoding='utf-8').read()
            old_title = re.search(r'<h1>(.*?)</h1>', html, re.S).group(1)
            old_lead = re.search(r'<p class="lead">(.*?)</p>', html, re.S).group(1)
            check = re.search(r'<ul class="checks"><li>(<svg.*?</svg>)', html, re.S)
            check = check.group(1) if check else ''
            html = html.replace(src_code, code).replace(old_title, esc(d['title'])).replace(old_lead, esc(d['lead']))
            html = re.sub(r'(<div class="tags"><span class="tag">)[^<]*', lambda m: m.group(1) + esc(d['sector']), html, count=1)
            html = re.sub(r'(<p class="loc">.*?</svg>)[^<]*(</p>)', lambda m: m.group(1) + ' ' + esc(d['place']) + m.group(2), html, count=1, flags=re.S)
            # figures strip: the labels of the copied page, the values of the file (no Duration when the file gives none)
            labels = re.findall(r'<div class="st"><span class="small-label">(.*?)</span>', html)
            sts = re.findall(r'<div class="st">.*?</div>', re.search(r'<section class="stats-strip">.*?</section>', html, re.S).group(0), re.S)
            new_sts = []
            for k, st in enumerate(sts):
                if k == 0:
                    new_sts.append(re.sub(r'<strong>.*?</strong>', '<strong>' + esc(p['cost']) + '</strong>', st, count=1))
                elif k == 1 and d.get('beneficiaries'):
                    new_sts.append(re.sub(r'<strong>.*?</strong>', '<strong>' + esc(d['beneficiaries']) + '</strong>', st, count=1))
                elif k == 2 and d.get('duration'):
                    new_sts.append(re.sub(r'<strong>.*?</strong>', '<strong>' + esc(d['duration']) + '</strong>', st, count=1))
            html = re.sub(r'(<section class="stats-strip">\s*<div class="container stats-grid">).*?(\s*</div>\s*</section>)',
                          lambda m: m.group(1) + '\n    ' + '\n    '.join(new_sts) + m.group(2), html, count=1, flags=re.S)
            # page texts
            body = []
            for b in d.get('blocks') or []:
                if 'h' in b:
                    body.append(f'<h2 class="bar-title h3">{esc(b["h"])}</h2>')
                elif 'p' in b:
                    body.append(f'<p class="text-lg">{esc(b["p"])}</p>')
                elif 'ul' in b:
                    body.append('<ul class="checks">' + ''.join(f'<li>{check}<span>{esc(x)}</span></li>' for x in b['ul']) + '</ul>')
                elif 'table' in b:
                    t = b['table']
                    rows = ''.join('<tr>' + ''.join(f'<td data-label="{esc(h)}">{esc(c)}</td>' for h, c in zip(t['head'], r)) + '</tr>' for r in t['rows'])
                    body.append('<figure class="rtbl"><div class="tbl-wrap"><table class="tbl"><thead><tr>'
                                + ''.join(f'<th>{esc(h)}</th>' for h in t['head']) + f'</tr></thead><tbody>{rows}</tbody></table></div></figure>')
            html = re.sub(r'(<article>).*?(</article>)', lambda m: m.group(1) + '\n      ' + '\n      '.join(body) + '\n    ' + m.group(2), html, count=1, flags=re.S)
            html = re.sub(r'(https://wa\.me/\d+\?text=)[^"]*', lambda m: m.group(1) + quote(f'{code} – {d["title"]}', safe=''), html)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'w', encoding='utf-8') as fh:
                fh.write(html)
            made += 1
            # card on the Projects page, right after the card of p['after']
            idx = os.path.join(out, l, 'projects', 'index.html')
            if os.path.exists(idx):
                page = open(idx, encoding='utf-8').read()
                card_re = r'<a class="pcard"[^>]*href="[^"]*%s/[^"]*"[^>]*>.*?</a>'
                tpl = re.search(card_re % re.escape(p.get('after') or src_code), page, re.S)
                if tpl and not re.search(card_re % re.escape(code), page, re.S):
                    card = re.sub(r'\sdata-groups="[^"]*"', '', tpl.group(0)).replace(p.get('after') or src_code, code)
                    card = re.sub(r'data-sector="[^"]*"', f'data-sector="{p["sector"]}"', card, count=1)
                    card = re.sub(r'(<span class="pcard-tag">)[^<]*', lambda m: m.group(1) + esc(d['sector']), card, count=1)
                    icon = re.search(card_re % re.escape(p.get('icon_from') or ''), page, re.S) if p.get('icon_from') else None
                    icon = re.search(r'<span class="pcard-icon">.*?</span>', icon.group(0), re.S) if icon else None
                    if icon:
                        card = re.sub(r'<span class="pcard-icon">.*?</span>', lambda m: icon.group(0), card, count=1, flags=re.S)
                    card = re.sub(r'(<h3 class="bar-title">).*?(</h3>)', lambda m: m.group(1) + esc(d['title']) + m.group(2), card, count=1, flags=re.S)
                    card = re.sub(r'(<p class="meta">.*?</svg>)[^<]*(</p>)', lambda m: m.group(1) + ' ' + esc(d['place']) + m.group(2), card, count=1, flags=re.S)
                    card = re.sub(r'(<p class="pcard-text">).*?(</p>)', lambda m: m.group(1) + esc(d['lead']) + m.group(2), card, count=1, flags=re.S)
                    if '<div class="pcard-facts">' in card:   # page already built: the card shows the figures of the new page
                        lab = lambda kind: next((v for v in labels if v in FACT_LABELS[kind]), FACT_LABELS[kind][LANG_INDEX[l]])
                        rows = [('beneficiaries', lab('beneficiaries'), d['beneficiaries'], '')] if d.get('beneficiaries') else []
                        if d.get('duration'):
                            rows.append(('duration', lab('duration'), d['duration'], ''))
                        card = re.sub(r'<div class="pcard-facts">.*?</div></div></div>(?=\s*<div class="pcard-foot">)', lambda m: facts_html(rows), card, count=1, flags=re.S)
                    card = re.sub(r'(<div class="pcard-foot">\s*<div><span class="small-label">[^<]*</span><strong>).*?(</strong>)',
                                  lambda m: m.group(1) + esc(p['cost']) + m.group(2), card, count=1, flags=re.S)
                    page = page[:tpl.end()] + card + page[tpl.end():]
                    # Projects tile of the country on the Projects page (when the country rows are already there)
                    page = re.sub(r'(<div class="country-row" data-country="%s">.*?<strong>)(\d+)(</strong>)' % re.escape(p['country']),
                                  lambda m: m.group(1) + str(int(m.group(2)) + 1) + m.group(3), page, count=1, flags=re.S)
                    with open(idx, 'w', encoding='utf-8') as fh:
                        fh.write(page)
            # Projects tile on the country page
            area = os.path.join(out, l, 'areas', p['country'], 'index.html')
            if os.path.exists(area):
                page = open(area, encoding='utf-8').read()
                page = re.sub(r'(<a class="opp" href="[^"]*projects[^"]*country=%s"[^>]*>.*?<strong>)(\d+)(</strong>)' % re.escape(p['country']),
                              lambda m: m.group(1) + str(int(m.group(2)) + 1) + m.group(3), page, count=1, flags=re.S)
                with open(area, 'w', encoding='utf-8') as fh:
                    fh.write(page)
    return made


def rename_projects(EP, langs, out=None):
    """New names for projects of the portfolio (content/extra-projects.yml, rename:): the page (title, heading,
    WhatsApp text) and every card of the project get the new name. Returns the number of pages renamed."""
    from html import escape
    from urllib.parse import quote
    out = out or OUT
    esc = lambda v: escape(str(v), quote=True).replace('&#x27;', '&#39;')
    done = 0
    for r in EP.get('rename') or []:
        code = r['code']
        for l in langs:
            new = r.get(l)
            page_f = os.path.join(out, l, 'projects', code, 'index.html')
            if not new or not os.path.exists(page_f):
                continue
            page = open(page_f, encoding='utf-8').read()
            old = re.search(r'<h1>(.*?)</h1>', page, re.S).group(1)
            if old == esc(new):
                continue
            for f in glob.glob(os.path.join(out, l, '**', '*.html'), recursive=True):
                html = open(f, encoding='utf-8').read()
                if old not in html and f != page_f:
                    continue
                html = html.replace(old, esc(new))
                if f == page_f:
                    html = re.sub(r'(https://wa\.me/\d+\?text=)[^"]*', lambda m: m.group(1) + quote(f'{code} – {new}', safe=''), html)
                with open(f, 'w', encoding='utf-8') as fh:
                    fh.write(html)
            done += 1
    return done


def gaza_count(html, lang, n):
    """Number of Gaza quick interventions on the tiles that open the Gaza price page (Acil Müdahaleler overview, Gaza
    country page, Projects page), so it follows rows taken off / added in content/gaza-quick-funding.yml. Returns (html, k)."""
    html, a = re.subn(r'(<a class="opp" href="/%s/quick-funding/gaza/"[^>]*>(?:(?!</a>).)*?<strong>)\d+(</strong>)' % lang,
                      lambda m: m.group(1) + str(n) + m.group(2), html, flags=re.S)
    html, b = re.subn(r'(href="/%s/quick-funding/gaza/"[^>]*>\s*<span class="tile-name">[^<]*</span>\s*<span class="tile-text">)\d+' % lang,
                      lambda m: m.group(1) + str(n), html)
    return html, a + b


def phone_change(html, changes):
    """New phone number on every page (shown number and WhatsApp / tel links), from "phone_changes:" in settings.yml.
    Returns (html, n)."""
    n = 0
    for c in changes or []:
        old, new = str(c.get('old') or ''), str(c.get('new') or '')
        od, nd = re.sub(r'\D', '', old), re.sub(r'\D', '', new)
        if not od or not nd:
            continue
        html, a = re.subn(re.escape(old), lambda m: new, html)
        html, b = re.subn(r'(?<!\d)%s(?!\d)' % od, nd, html)
        n += a + b
    return html, n


def card_images(html, EP):
    """A photo on the project CARD instead of the blue box icon (content/extra-projects.yml, card_images: CODE: /img/...).
    The code and the sector tag stay on the photo. Returns (html, n)."""
    imgs = EP.get('card_images') or {}
    n = 0

    def fix(m):
        nonlocal n
        src = imgs.get(m.group(2))
        if not src or not os.path.exists(os.path.join(ROOT, 'static', src.lstrip('/'))):   # no photo yet: the box icon stays
            return m.group(0)
        card = m.group(0)
        title = re.search(r'<h3 class="bar-title">(.*?)</h3>', card, re.S)
        alt = re.sub(r'<[^>]+>', '', title.group(1)).strip().replace('"', '&quot;') if title else ''
        new = re.sub(r'<div class="pcard-media ?">\s*<span class="pcard-icon">.*?</span>',
                     lambda k: f'<div class="pcard-media has-photo"><img src="{src}" alt="{alt}" loading="lazy">', card, count=1, flags=re.S)
        if new != card:
            n += 1
        return new
    html = re.sub(r'<a class="pcard"[^>]*\bhref="[^"]*/projects/(([A-Z]{3}-P\d+))/"[^>]*>.*?</a>', fix, html, flags=re.S)
    return html, n


def card_titles(html, lang, EP):
    """Short names on the project CARDS only (content/extra-projects.yml, card_titles:). Only the <h3> inside
    <a class="pcard" href=".../projects/CODE/"> changes; the project's own page keeps its full name. Returns (html, n)."""
    from html import escape
    n = 0
    for c in EP.get('card_titles') or []:
        new = c.get(lang)
        if not new:
            continue
        pat = re.compile(r'(<a class="pcard"[^>]*\bhref="[^"]*/projects/%s/"[^>]*>(?:(?!</a>).)*?<h3 class="bar-title">)(?:(?!</h3>).)*(</h3>)'
                         % re.escape(c['code']), re.S)
        html, k = pat.subn(lambda m: m.group(1) + escape(str(new), quote=False) + m.group(2), html)
        n += k
    return html, n


QN_UNIT = {'ar': 'لكل {}', 'en': 'per {}', 'tr': '{} başına'}


def qf_names(html, lang, names):
    """Names on the Emergency Response price pages where the portfolio left them empty (content/quick-funding-names.yml):
    product name, the unit after "لكل" and the unit of the minimum quantity. Only EMPTY cells are filled, and the minimum
    only when its number is the same as on the page. Returns (html, n)."""
    from html import escape
    n = 0

    def fix(m):
        nonlocal n
        row, d = m.group(0), names.get(m.group(1)) or {}
        new = row
        if d.get('title'):
            new = new.replace('<strong class="qtitle"></strong>', '<strong class="qtitle">%s</strong>' % escape(str(d['title']), quote=False), 1)
        if d.get('unit'):
            new = re.sub(r'(<span class="qunit">)\s*(?:لكل|per|başına)?\s*(</span>)',
                         lambda u: u.group(1) + escape(QN_UNIT.get(lang, '{}').format(d['unit']), quote=False) + u.group(2), new, count=1)
        if d.get('min'):
            num = re.match(r'[\d.,]+', str(d['min']))
            new = re.sub(r'(<td class="num">(?:(?!</td>).)*</td>\s*<td>)\s*([\d.,]+)\s*(</td>)',
                         lambda c: c.group(1) + escape(str(d['min']), quote=False) + c.group(3) if num and c.group(2) == num.group(0) else c.group(0),
                         new, count=1, flags=re.S)
        if new != row:
            n += 1
        return new
    html = re.sub(r'<tr id="([A-Z]{3}-[A-Z]*-?\d+)"[^>]*>(?:(?!</tr>).)*</tr>', fix, html, flags=re.S)
    return html, n


def kit_name(html, name, site):
    """Name on a package's "View contents" page when the portfolio left it empty (<h1></h1>): heading, tab title and
    og:title. Returns (html, n)."""
    from html import escape
    if not name or '<h1></h1>' not in html:
        return html, 0
    e = escape(str(name), quote=False)
    html = html.replace('<h1></h1>', '<h1>%s</h1>' % e, 1)
    html = re.sub(r'<title>[^<]*</title>', lambda m: '<title>%s | %s</title>' % (e, site), html, count=1)
    html = re.sub(r'(<meta property="og:title" content=")[^"]*(")', lambda m: m.group(1) + escape(str(name)) + m.group(2), html, count=1)
    return html, 1


# Google Analytics on every page (content/settings.yml: google_analytics = the Measurement ID "G-...")
GA_MARK = '<!--google-analytics-->'


def google_analytics(html, mid):
    """Put the Google tag at the top of <head> (once). Returns the page."""
    mid = str(mid or '').strip()
    if not re.fullmatch(r'G-[A-Z0-9]{4,20}', mid) or GA_MARK in html or '<head' not in html:
        return html
    tag = (GA_MARK + f'<script async src="https://www.googletagmanager.com/gtag/js?id={mid}"></script>'
           '<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments);}'
           f"gtag('js',new Date());gtag('config','{mid}');</script>")
    return re.sub(r'(<head[^>]*>)', lambda m: m.group(1) + tag, html, count=1)


# Password screen for the whole site (content/settings.yml: password, password_tries, password_wait_minutes).
# Every page asks for the password once; after the right password the browser remembers it (localStorage) and the other
# pages open straight away. After too many wrong tries the form is closed for some minutes (in that browser).
# Only the SHA-256 of the password is written into the pages. It keeps visitors out; it is not strong security.
LOCK_TEXT = {
    'tr': {'title': 'Bu site şifre ile korunmaktadır', 'sub': 'Devam etmek için şifreyi girin.', 'ph': 'Şifre', 'btn': 'Giriş',
           'err': 'Şifre yanlış. Kalan deneme hakkı: {n}',
           'wait': '{k} kez yanlış şifre girildi. {m} dakika sonra tekrar deneyebilirsiniz. Kalan süre: {t}',
           'nojs': 'Bu siteyi görmek için tarayıcınızda JavaScript açık olmalıdır.'},
    'en': {'title': 'This website is password protected', 'sub': 'Please enter the password to continue.', 'ph': 'Password', 'btn': 'Enter',
           'err': 'Wrong password. Attempts left: {n}',
           'wait': 'The wrong password was entered {k} times. You can try again in {m} {mu}. Time left: {t}',
           'nojs': 'Please turn on JavaScript in your browser to view this website.'},
    'ar': {'title': 'هذا الموقع محمي بكلمة مرور', 'sub': 'يرجى إدخال كلمة المرور للمتابعة.', 'ph': 'كلمة المرور', 'btn': 'دخول',
           'err': 'كلمة المرور غير صحيحة. المحاولات المتبقية: {n}',
           'wait': 'تم إدخال كلمة مرور خاطئة {k} مرات. يمكنك المحاولة مرة أخرى بعد {m} {mu}. الوقت المتبقي: {t}',
           'nojs': 'يرجى تفعيل JavaScript في المتصفح لعرض هذا الموقع.'},
}
LOCK_SALT = 'insanlik-site:'
LOCK_KEY = 'insanlik-site-lock'
LOCK_MARK = '<!--site-lock-->'

LOCK_CSS = (
    '<style>html.site-locked body>*:not(#site-lock){display:none!important}html.site-locked body{overflow:hidden}'
    '#site-lock{display:none}html.site-locked #site-lock{position:fixed;inset:0;z-index:99999;display:flex;align-items:center;justify-content:center;padding:24px;'
    'background:linear-gradient(135deg,#2d5f97,#2a66ab 55%,#3a78c0);font-family:Outfit,system-ui,-apple-system,"Segoe UI",Roboto,Arial,sans-serif}'
    '#site-lock form{background:#fff;border-radius:14px;box-shadow:0 20px 60px rgba(0,0,0,.25);padding:34px 30px;width:100%;max-width:400px;text-align:center}'
    '#site-lock .sl-name{color:#2a66ab;font-weight:800;letter-spacing:.02em;font-size:18px;margin:0 0 14px}'
    '#site-lock .sl-bar{display:block;width:48px;height:4px;border-radius:2px;background:#e8bc69;margin:0 auto 18px}'
    '#site-lock h1{font-size:21px;line-height:1.3;color:#23262d;margin:0 0 8px;text-transform:none;letter-spacing:normal}'
    '#site-lock p{color:#687080;font-size:15px;margin:0 0 20px}'
    '#site-lock input{width:100%;box-sizing:border-box;font:inherit;font-size:16px;padding:12px 14px;border:1px solid #cfd5de;border-radius:8px;margin:0 0 12px;text-align:center}'
    '#site-lock input:focus{outline:2px solid #2a66ab;border-color:#2a66ab}'
    '#site-lock button{width:100%;font:inherit;font-weight:700;font-size:16px;padding:12px;border:0;border-radius:8px;background:#2a66ab;color:#fff;cursor:pointer}'
    '#site-lock button:hover{background:#2d5f97}'
    '#site-lock input:disabled,#site-lock button:disabled{opacity:.5;cursor:not-allowed}'
    '#site-lock .sl-err{color:#c0392b;font-size:14px;line-height:1.5;margin:12px 0 0;min-height:1em}'
    '</style>')

# __CFG__ is replaced by the settings of the page (hash, texts, tries, minutes)
LOCK_JS = r'''<script>(function(){var R=document.documentElement,box=document.getElementById("site-lock");
if(!/\bsite-locked\b/.test(R.className)){if(box)box.parentNode.removeChild(box);return}
var C=__CFG__,mem={},timer=null;
function sha(s){s=unescape(encodeURIComponent(s));var K=[],H=[],i,j,p=2,c=0;function f(x){return(x-(x|0))*4294967296|0}
for(;c<64;p++){for(j=2;j*j<=p;j++)if(p%j==0)break;if(j*j>p){if(c<8)H[c]=f(Math.pow(p,1/2));K[c++]=f(Math.pow(p,1/3))}}
var w=[],l=s.length*8;s+="\x80";while(s.length%64-56)s+="\x00";
for(i=0;i<s.length;i++)w[i>>2]|=s.charCodeAt(i)<<(24-(i%4)*8);w[w.length]=(l/4294967296)|0;w[w.length]=l|0;
function r(x,n){return x>>>n|x<<(32-n)}
for(j=0;j<w.length;j+=16){var a=H.slice(0),W=w.slice(j,j+16);for(i=0;i<64;i++){
if(i>15){var x=W[i-15],y=W[i-2];W[i]=(W[i-16]+(r(x,7)^r(x,18)^x>>>3)+W[i-7]+(r(y,17)^r(y,19)^y>>>10))|0}
var e=a[4],t1=a[7]+(r(e,6)^r(e,11)^r(e,25))+(e&a[5]^~e&a[6])+K[i]+(W[i]|0),A=a[0],t2=(r(A,2)^r(A,13)^r(A,22))+(A&a[1]^A&a[2]^a[1]&a[2]);
a=[(t1+t2)|0].concat(a);a[4]=(a[4]+t1)|0;a.pop()}for(i=0;i<8;i++)H[i]=(H[i]+a[i])|0}
var o="";for(i=0;i<8;i++)o+=("00000000"+(H[i]>>>0).toString(16)).slice(-8);return o}
function get(k){try{var v=localStorage.getItem(k);if(v!==null)return v}catch(e){}return mem[k]||null}
function put(k,v){mem[k]=v;try{localStorage.setItem(k,v)}catch(e){}}
function del(k){delete mem[k];try{localStorage.removeItem(k)}catch(e){}}
var fm=box.querySelector("form"),inp=fm.pw,btn=fm.querySelector("button"),er=fm.querySelector(".sl-err"),
FK=C.key+"-fails",UK=C.key+"-until",MAX=C.wait*60000;
function left(){var u=+get(UK)||0;return Math.min(MAX,Math.max(0,u-Date.now()))}
function fmt(ms){var s=Math.ceil(ms/1000),m=Math.floor(s/60);s%=60;return m+":"+(s<10?"0":"")+s}
function tick(){var ms=left();
if(ms>0){inp.disabled=btn.disabled=true;er.textContent=C.t.wait.replace("{t}",fmt(ms));if(!timer)timer=setInterval(tick,1000)}
else{if(timer){clearInterval(timer);timer=null}if(get(UK))del(UK);if(inp.disabled){inp.disabled=btn.disabled=false;er.textContent="";inp.focus()}}}
box.hidden=false;tick();if(!inp.disabled)inp.focus();
fm.addEventListener("submit",function(ev){ev.preventDefault();if(left()>0){tick();return}
var v=inp.value;if(v.normalize)v=v.normalize("NFC");inp.value="";
if(sha(C.salt+v)===C.h){put(C.key,C.h);del(FK);del(UK);if(timer)clearInterval(timer);R.className=R.className.replace(/\s*site-locked/g,"");box.parentNode.removeChild(box);return}
var n=(+get(FK)||0)+1;
if(n>=C.tries){del(FK);put(UK,String(Date.now()+MAX));tick()}
else{put(FK,String(n));er.textContent=C.t.err.replace("{n}",C.tries-n);inp.focus()}})})()</script>'''


def site_lock(html, lang, password, site_name='İnsanlık Eli', tries=5, wait_minutes=5):
    """Put the password screen into one page (once). Returns the page."""
    import hashlib
    import json
    import unicodedata
    if LOCK_MARK in html or '<head' not in html or '</body>' not in html:
        return html
    m = re.search(r'<html[^>]*\blang="(\w\w)"', html)
    lg = m.group(1) if m and m.group(1) in LOCK_TEXT else (lang if lang in LOCK_TEXT else 'tr')
    T = LOCK_TEXT[lg]
    h = hashlib.sha256((LOCK_SALT + unicodedata.normalize('NFC', str(password))).encode('utf-8')).hexdigest()
    head = (LOCK_MARK + '<meta name="robots" content="noindex, nofollow">'
            f'<script>(function(){{try{{if(localStorage.getItem("{LOCK_KEY}")==="{h}")return}}catch(e){{}}'
            'document.documentElement.className+=" site-locked"})()</script>' + LOCK_CSS +
            '<noscript><style>body>*{display:none!important}body:before{content:' + json.dumps(T['nojs']) +
            ';display:block;padding:40px;text-align:center;font-family:sans-serif}</style></noscript>')
    form = ('<div id="site-lock" role="dialog" aria-modal="true" aria-labelledby="sl-title" hidden><form autocomplete="off">'
            f'<p class="sl-name">{escape_html(site_name)}</p><span class="sl-bar"></span>'
            f'<h1 id="sl-title">{escape_html(T["title"])}</h1><p>{escape_html(T["sub"])}</p>'
            f'<input type="password" name="pw" placeholder="{escape_html(T["ph"])}" aria-label="{escape_html(T["ph"])}" '
            'autocapitalize="off" autocorrect="off" spellcheck="false" required>'
            f'<button type="submit">{escape_html(T["btn"])}</button><p class="sl-err" aria-live="polite"></p></form></div>')
    tries, wait_minutes = max(1, int(tries)), max(0.1, float(wait_minutes))
    mins = int(wait_minutes) if wait_minutes == int(wait_minutes) else wait_minutes
    unit = {'en': 'minute' if mins == 1 else 'minutes', 'ar': 'دقائق' if 3 <= mins <= 10 else 'دقيقة'}.get(lg, '')
    wait = T['wait'].replace('{k}', str(tries)).replace('{m}', str(mins)).replace('{mu}', unit)
    cfg = {'h': h, 'key': LOCK_KEY, 'salt': LOCK_SALT, 'tries': tries, 'wait': wait_minutes, 't': {'err': T['err'], 'wait': wait}}
    js = LOCK_JS.replace('__CFG__', json.dumps(cfg, ensure_ascii=False).replace('</', '<\\/'))
    html = re.sub(r'(<head[^>]*>)', lambda mm: mm.group(1) + head, html, count=1)
    html = re.sub(r'(<body[^>]*>)', lambda mm: mm.group(1) + form, html, count=1)
    html = html.replace('</body>', js + '</body>', 1)
    return html


def escape_html(v):
    from html import escape
    return escape(str(v), quote=True)


HDR_MARK = '<!--projects-top-bar-->'


def home_nav(lang, t, areas):
    """Start page top bar: the same headings as the Projects top bar; each one opens the main contents of its page.
    Read from the project pages already written to _site (so titles and links are always the current ones)."""
    import html as H

    def page(name):
        f = os.path.join(OUT, lang, name, 'index.html')
        return open(f, encoding='utf-8').read() if os.path.exists(f) else ''

    def txt(v):
        return H.unescape(re.sub(r'<[^>]+>', '', v)).strip()
    slug = {a['title']: a['url'].rstrip('/').split('/')[-1] for a in areas}
    kids = {'areas': [dict(title=a['title'], url=a['url']) for a in areas]}
    sel = re.search(r'<select data-filter="sector">(.*?)</select>', page('projects'), re.S)
    kids['projects'] = [dict(title=txt(n), url=f'/{lang}/projects/?sector={v}') for v, n in
                        re.findall(r'<option value="([^"]+)">([^<]*)</option>', sel.group(1))] if sel else []
    kids['seasonal'] = [dict(title=txt(n), url=u) for u, n in re.findall(
        r'<a class="ccard" href="(/%s/seasonal/[^"]+/)">.*?<h3[^>]*>(.*?)</h3>' % lang, page('seasonal'), re.S)]
    kids['quick-funding'] = [dict(title=txt(n), url=u) for u, n in re.findall(
        r'<a class="tile[^"]*" href="(/%s/quick-funding/[^"]+/)"[^>]*>\s*<span class="tile-name">([^<]+)</span>' % lang,
        page('quick-funding'), re.S)]
    # Yetim Destek: one entry per country card; each card gets an id so the link goes straight to it
    f = os.path.join(OUT, lang, 'orphan-sponsorship', 'index.html')
    kids['orphan-sponsorship'] = []
    if os.path.exists(f):
        src = open(f, encoding='utf-8').read()

        def card(m):
            name = txt(m.group(2))
            sid = slug.get(name)
            if not sid:
                return m.group(0)
            kids['orphan-sponsorship'].append(dict(title=name, url=f'/{lang}/orphan-sponsorship/#{sid}'))
            return f'<div class="ocard orphan-card" id="{sid}">' + m.group(1)
        src = re.sub(r'<div class="ocard orphan-card">(\s*<h3 class="bar-title">(.*?)</h3>)', card, src, flags=re.S)
        with open(f, 'w', encoding='utf-8') as fh:
            fh.write(src)
    for k in ('quick-funding', 'orphan-sponsorship'):   # regions: same order as in the other menus
        kids[k].sort(key=lambda c: region_pos(c['url'].rstrip('/').split('/')[-1].lstrip('#').split('#')[-1]))
    out = []
    for it in t.get('projects_nav') or []:
        k = kids.get(it['page']) or []
        out.append(dict(title=it['title'], url=f"/{lang}/{it['page']}/", page=it['page'], children=k, drop=bool(k), all=t.get('all')))
    return out


def main():
    S = read(os.path.join(CONTENT, 'settings.yml'))
    REGION_ORDER[:] = S.get('region_order') or []
    langs = S.get('languages', ['tr', 'en', 'ar'])
    cats = S.get('categories', ['country', 'sectoral', 'needs', 'emergency', 'data'])
    T = {l: read(os.path.join(CONTENT, 'text', f'{l}.yml')) for l in langs}
    impact = read(os.path.join(CONTENT, 'data', 'impact.yml'))
    reports = []
    for p in sorted(glob.glob(os.path.join(CONTENT, 'reports', '*.yml'))):
        name = os.path.basename(p)[:-4]
        if name.startswith('_'):
            continue
        r = read(p)
        rel = os.path.relpath(p, ROOT)
        if not r or r.get('draft'):
            continue
        if r.get('category') not in cats or r.get('category') == 'data':
            errors.append(f'{rel}: "category:" must be one of: country, sectoral, needs, emergency')
            continue
        for l in langs:
            if not (r.get(l) or {}).get('title'):
                errors.append(f'{rel}: the "{l}" part has no title.')
        if r.get('image') and not os.path.exists(os.path.join(ROOT, 'static', r['image'].lstrip('/'))):
            errors.append(f'{rel}: image "{r["image"]}" not found. Upload it to static{r["image"]}')
        r['slug'] = name
        reports.append(r)
    if errors:
        report()
    reports.sort(key=lambda r: (str(r.get('updated') or r.get('period') or ''), -(r.get('order') or 0)), reverse=True)

    env = Environment(loader=FileSystemLoader(os.path.join(ROOT, 'templates')), autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.globals['S'] = S
    env.globals['cats'] = cats
    env.filters['period'] = fmt_period
    env.filters['by_region'] = by_region
    env.filters['date'] = fmt_date
    env.filters['loc'] = lambda v, lang='en': str(v).replace(',', '.') if lang == 'tr' and str(v).replace(',', '').isdigit() else v
    env.filters['num'] = lambda n, lang='en': f'{n:,}'.replace(',', '.' if lang == 'tr' else ',')

    if os.path.exists(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(os.path.join(ROOT, 'static'), OUT)
    # project pages (built earlier from the Zoho portfolio): copied, with the Projects top bar put in
    has_projects = True
    HN = {}  # start page top bar: the Projects headings and the main contents of each
    if os.path.isdir(os.path.join(ROOT, 'portfolio')):
        shutil.copytree(os.path.join(ROOT, 'portfolio'), OUT, dirs_exist_ok=True)
    elif os.path.exists(os.path.join(ROOT, 'portfolio.zip')):
        with zipfile.ZipFile(os.path.join(ROOT, 'portfolio.zip')) as z:
            z.extractall(OUT)
    else:
        has_projects = False
    YQ = read(os.path.join(CONTENT, 'yemen-quick-funding.yml')) if os.path.exists(os.path.join(CONTENT, 'yemen-quick-funding.yml')) else {}
    GQ = read(os.path.join(CONTENT, 'gaza-quick-funding.yml')) if os.path.exists(os.path.join(CONTENT, 'gaza-quick-funding.yml')) else {}
    QD = read(os.path.join(CONTENT, 'quick-funding-dates.yml')) if os.path.exists(os.path.join(CONTENT, 'quick-funding-dates.yml')) else {}
    EP = read(os.path.join(CONTENT, 'extra-projects.yml')) if os.path.exists(os.path.join(CONTENT, 'extra-projects.yml')) else {}
    QN = read(os.path.join(CONTENT, 'quick-funding-names.yml')) if os.path.exists(os.path.join(CONTENT, 'quick-funding-names.yml')) else {}
    CQ = {c: read(os.path.join(CONTENT, f'{c}-quick-funding.yml')) for c in ('sudan', 'egypt') if os.path.exists(os.path.join(CONTENT, f'{c}-quick-funding.yml'))}
    if has_projects:
        if EP:
            print(f'EXTRA PROJECTS: {extra_projects(EP, langs)} pages made (content/extra-projects.yml)')
            print(f'RENAMED PROJECTS: {rename_projects(EP, langs)} pages (content/extra-projects.yml)')
        if YQ:
            print(f'YEMEN: {yemen_kits(YQ, langs)} "View contents" pages made')
        for c, C in CQ.items():
            print(f'{c.upper()}: {country_kits(C, langs, c, QN)} "View contents" pages made')
        hdr_tpl = env.get_template('proj_header.html')
        WC = read(os.path.join(CONTENT, 'women-children.yml'))
        for l in langs:
            facts = project_facts(l)
            cards_done = 0
            pending = []
            areas = []
            ai = os.path.join(OUT, l, 'areas', 'index.html')
            if os.path.exists(ai):
                areas = [dict(url=u.replace('/areas//', '/areas/africa/'), title=n.strip()) for u, n in re.findall(
                    r'<a class="tile[^"]*" href="(/%s/areas/[^"]*)"[^>]*>(?:(?!</a>).)*?<span class="tile-name">([^<]+)</span>' % l,
                    open(ai, encoding='utf-8').read(), re.S)]
                areas.sort(key=lambda a: region_pos(a['url'].rstrip('/').split('/')[-1]))   # top-bar menus: region order
            for f in glob.glob(os.path.join(OUT, l, '**', '*.html'), recursive=True):
                html = open(f, encoding='utf-8').read()
                m = re.search(r'<header class="hdr" id="top">.*?</header>', html, re.S)
                if not m:
                    continue
                alt = {lg: href for href, lg in re.findall(r'<a href="([^"]+)" hreflang="(\w\w)"', m.group(0))}
                alt = {lg: alt.get(lg, f'/{lg}/projects/') for lg in langs}
                section = os.path.relpath(f, os.path.join(OUT, l)).split(os.sep)[0]
                section = {'kits': 'quick-funding', 'about': '', 'achievements': ''}.get(section, section)
                html = html[:m.start()] + HDR_MARK + html[m.end():]   # the top bar itself is written below, once its menus are known
                pending.append((f, alt, section))
                html = html.replace('/img/brand/logo-ar.png', '/img/brand/logo-en.png')
                html = html.replace(f'href="/{l}/areas//"', f'href="/{l}/areas/africa/"')  # Africa tile link
                # same photo banner as the Reports pages
                html = html.replace('<section class="phero "', f'<section class="phero has-img" style="--bg:url(\'{S.get("projects_image", "")}\')"')
                if WC.get('wash_label', {}).get(l):
                    html = html.replace('>WASH<', '>' + WC['wash_label'][l] + '<')
                if section == 'projects' and f.endswith(os.path.join('projects', 'index.html')):
                    label = (WC.get('label') or {}).get(l, 'Women & Children')
                    html = re.sub(r'(<select data-filter="sector">.*?)(</select>)', lambda mm: mm.group(1) + f'<option value="women-children">{label}</option>' + mm.group(2), html, count=1, flags=re.S)
                    for code in WC.get('projects', []):
                        html = html.replace(f'<a class="pcard" href="/{l}/projects/{code}/"', f'<a class="pcard" data-groups="women-children" href="/{l}/projects/{code}/"')
                    html, n_tiles = project_country_tiles(html, l, OUT)
                    print(f'PROJECTS {l}: {n_tiles} country rows of tiles on the Projects page, under the Sector / Country boxes')
                html, k = cards_with_facts(html, l, facts)
                cards_done += k
                with open(f, 'w', encoding='utf-8') as fh:
                    fh.write(html)
            print(f'CARDS {l}: {cards_done} project cards now show beneficiaries + duration ({len(facts)} project pages read)')
            HN[l] = home_nav(l, T[l], areas)
            # Projects top bar: every heading opens its contents (regions, fields of work, programmes, countries),
            # the same on wide (Mac) and narrower (Windows) screens
            for f, alt, section in pending:
                html = open(f, encoding='utf-8').read()
                new = hdr_tpl.render(lang=l, t=T[l], T=T, langs=langs, alt=alt, section=section, areas=areas, nav=HN[l])
                with open(f, 'w', encoding='utf-8') as fh:
                    fh.write(html.replace(HDR_MARK, new, 1))

    pages, refs = [], {}
    for l in langs:
        t = T[l]
        R = []
        for r in reports:
            x = {k: v for k, v in r.items() if k not in langs}
            x.update(r.get(l) or r.get('en') or {})
            x['url'] = f'/{l}/reports/{r["category"]}/{r["slug"]}/'
            R.append(x)
        imp = dict(impact.get(l) or {})
        base = dict(lang=l, t=t, dir='rtl' if l == 'ar' else 'ltr', langs=langs, T=T, reports=R, menu_imp=imp,
                    contact=(S.get('contacts') or {}).get(l, {}))

        def add(tpl, url, ref, **kw):
            pages.append((tpl, url, ref, dict(base, **kw)))
            refs.setdefault(ref, {})[l] = url

        add('landing.html', f'/{l}/', 'home', home_nav=HN.get(l, []))
        add('reports_home.html', f'/{l}/reports/', 'reports')
        for c in cats:
            if c == 'data':
                add('data.html', f'/{l}/reports/data/', 'reports/data', imp=imp,
                    country_reports=[r for r in R if r['category'] == 'country'])
            elif c == 'needs':
                add('needs.html', f'/{l}/reports/needs/', 'reports/needs', items=[r for r in R if r['category'] == 'needs'],
                    country_reports=[r for r in R if r['category'] == 'country'])
            else:
                add('report_list.html', f'/{l}/reports/{c}/', f'reports/{c}', cat=c, items=[r for r in R if r['category'] == c])
        for r in R:
            add('report.html', r['url'], 'reports/' + r['slug'], r=r,
                more=[x for x in R if x['category'] == r['category'] and x['slug'] != r['slug']][:3])

    for tpl, url, ref, ctx in pages:
        alt = {ll: refs.get(ref, {}).get(ll) or f'/{ll}/' for ll in langs}
        write(url, env.get_template(tpl).render(**ctx, alt=alt, ref=ref, page_url=url))
    write('/', env.get_template('root.html').render(langs=langs, default=S.get('default_lang', 'tr'), T=T))
    base_url = S.get('url', '').rstrip('/')
    urls = [p[1] for p in pages] + sorted('/' + os.path.relpath(os.path.dirname(f), OUT).replace(os.sep, '/') + '/'
                                          for f in glob.glob(os.path.join(OUT, '*', '**', 'index.html'), recursive=True)
                                          if '/reports/' not in f and os.path.dirname(os.path.dirname(f)) != OUT)
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm += [f'  <url><loc>{base_url}{u}</loc></url>' for u in dict.fromkeys(urls)]
    write('/sitemap.xml', '\n'.join(sm + ['</urlset>']) + '\n')
    write('/robots.txt', f'User-agent: *\nAllow: /\nSitemap: {base_url}/sitemap.xml\n')
    # cache-busting: browsers fetch the new CSS/JS/logos after every change
    import hashlib
    ver = {u: hashlib.md5(open(os.path.join(OUT, u.lstrip('/')), 'rb').read()).hexdigest()[:8]
           for u in ['/css/style.css', '/js/main.js'] + ['/img/brand/' + n for n in os.listdir(os.path.join(OUT, 'img', 'brand')) if n.endswith('.png')]}
    GN = {}   # Gaza: number of rows on the price page after the rows taken off / added in the file
    for l in langs:
        gp = os.path.join(OUT, l, 'quick-funding', 'gaza', 'index.html')
        if GQ and os.path.exists(gp):
            ids = set(re.findall(r'<tr id="([^"]+)"', open(gp, encoding='utf-8').read()))
            ids -= {r['code'] for r in GQ.get('rows', []) if r.get('remove')}
            ids |= {r['code'] for r in GQ.get('rows', []) if r.get('after')}
            GN[l] = len(ids)
    CN = {}   # other countries: number of rows on the price page with the new rows of the file
    for c, C in CQ.items():
        for l in langs:
            cp = os.path.join(OUT, l, 'quick-funding', c, 'index.html')
            if os.path.exists(cp):
                CN[(c, l)] = len(set(re.findall(r'<tr id="([^"]+)"', open(cp, encoding='utf-8').read())) | {r['code'] for r in C.get('rows') or []})
    # prices: thousands written with dots ($10.000 instead of $10,000)
    price = re.compile(r'(?:\$|USD\s?)\d{1,3}(?:,\d{3})+|\d{1,3}(?:,\d{3})+(?=\s?(?:\$|USD))')
    for f in glob.glob(os.path.join(OUT, '**', '*.html'), recursive=True):
        html = open(f, encoding='utf-8').read()
        rel = os.path.relpath(f, OUT).replace(os.sep, '/')
        mm = re.match(r'(tr|en|ar)/(quick-funding/gaza/|kits/gaz-)', rel)
        if mm and GQ:   # Gaza: every number exactly as in the Excel file (content/gaza-quick-funding.yml)
            if mm.group(2) == 'quick-funding/gaza/':
                html, n = gaza_rows(html, mm.group(1), GQ)
                print(f'GAZA {rel}: {n} of {len(GQ.get("rows", []))} rows written from the file')
                html, k = replace_hero_text(html, mm.group(1))
                print(f'HERO {rel}: ' + ('replaced' if k else 'NOT FOUND'))
            else:
                slug = rel.split('/')[2]
                if slug in GQ.get('kits', {}):
                    html, ok = gaza_kit(html, mm.group(1), GQ['kits'][slug], GQ.get('kit_head'))
                    print(f'KIT {rel}: ' + ('written from the file' if ok else 'NOT UPDATED (table not found)'))
        elif mm:
            if mm.group(2) == 'quick-funding/gaza/':
                html, n = override_prices(html, GAZA_FOOD)
                print(f'PRICES {rel}: {n} of {len(GAZA_FOOD)} updated')
                html, k = replace_hero_text(html, mm.group(1))
                print(f'HERO {rel}: ' + ('replaced' if k else 'NOT FOUND'))
                for code, (unit, funding) in GAZA_ROWS.items():
                    html, k = set_row_prices(html, code, unit, funding)
                    print(f'ROW {rel} {code}: ' + ('updated' if k else 'NOT FOUND'))
            else:
                slug = rel.split('/')[2]
                if slug in GAZA_KITS:
                    html, ok = update_kit(html, mm.group(1), GAZA_KITS[slug])
                    print(f'KIT {rel}: ' + ('updated' if ok else 'NOT UPDATED (table did not match)'))
            html = localize_prices(html, mm.group(1))
        ym = re.match(r'(tr|en|ar)/quick-funding/(yemen/)?index\.html$', rel)
        if ym and YQ:
            if ym.group(2):
                html, k = yemen_rows(html, ym.group(1), YQ)
                print(f'YEMEN {rel}: {k} rows added')
            else:   # Quick Funding overview: number of interventions on the Yemen tile
                yp = os.path.join(OUT, ym.group(1), 'quick-funding', 'yemen', 'index.html')
                n = len(set(re.findall(r'<tr id="(YEM-[^"]+)"', open(yp, encoding='utf-8').read())) | {r['code'] for r in YQ.get('rows', [])})
                html, k = re.subn(r'(href="/%s/quick-funding/yemen/"[^>]*>\s*<span class="tile-name">[^<]*</span>\s*<span class="tile-text">)\d+' % ym.group(1),
                                  lambda mm: mm.group(1) + str(n), html, count=1)
                print(f'YEMEN {rel}: tile count ' + (f'set to {n}' if k else 'NOT FOUND'))
        cm = re.match(r'(tr|en|ar)/quick-funding/([^/]+)/index\.html$', rel)
        if cm and cm.group(2) in CQ:   # content/<country>-quick-funding.yml
            html, u, a = country_rows(html, cm.group(1), CQ[cm.group(2)])
            print(f'{cm.group(2).upper()} {rel}: {u} rows updated, {a} rows added')
        qd = re.match(r'(tr|en|ar)/quick-funding/(?:([^/]+)/)?index\.html$', rel)
        if qd and QD:   # Acil Müdahaleler: update date + validity date of the prices (a country can have its own, "pages:")
            html, k = qf_validity(html, qd.group(1), dict(QD, **((QD.get('pages') or {}).get(qd.group(2)) or {})))
            print(f'DATES {rel}: ' + ('added' if k else 'no prices on this page'))
        nm = re.match(r'(tr|en|ar)/(quick-funding|kits)/([^/]+)/index\.html$', rel)
        if nm and (QN.get(nm.group(1)) or {}):   # names the portfolio left empty (content/quick-funding-names.yml)
            if nm.group(2) == 'quick-funding':
                html, k = qf_names(html, nm.group(1), QN[nm.group(1)])
            else:
                html, k = kit_name(html, (QN[nm.group(1)].get(nm.group(3).upper()) or {}).get('title'), S.get('site_name') or 'İnsanlık Eli')
            if k:
                print(f'NAMES {rel}: {k} filled')
        cl = rel.split('/')[0]
        if S.get('phone_changes'):
            html, k = phone_change(html, S['phone_changes'])
            if k:
                print(f'PHONE {rel}: {k} changed')
        if EP.get('card_images') and 'class="pcard"' in html:   # photos on the project cards
            html, k = card_images(html, EP)
            if k:
                print(f'CARD PHOTOS {rel}: {k}')
        if cl in langs and EP.get('card_titles') and 'class="pcard"' in html:   # short names on the project cards only
            html, k = card_titles(html, cl, EP)
            if k:
                print(f'CARD TITLES {rel}: {k} shortened')
        for (c, l), n in CN.items():
            if l == cl and f'/{cl}/quick-funding/{c}/"' in html:
                html, k = qf_count(html, cl, c, n)
                if k:
                    print(f'{c.upper()} COUNT {rel}: {n} on {k} tile(s)')
        if cl in GN and f'/{cl}/quick-funding/gaza/"' in html:
            html, k = gaza_count(html, cl, GN[cl])
            if k:
                print(f'GAZA COUNT {rel}: {GN[cl]} on {k} tile(s)')
        if not (mm and GQ):   # Gaza pages keep the commas of the file
            html = price.sub(lambda m2: m2.group(0).replace(',', '.'), html)
        html = dollar_right(html, rel.split('/')[0] if rel.split('/')[0] in langs else 'en')
        if S.get('google_analytics'):   # visitor statistics (content/settings.yml)
            html = google_analytics(html, S['google_analytics'])
        if S.get('password'):   # password screen on every page (content/settings.yml)
            html = site_lock(html, rel.split('/')[0] if rel.split('/')[0] in langs else S.get('default_lang', 'tr'), S['password'],
                             S.get('site_name', 'İnsanlık Eli'), S.get('password_tries', 5), S.get('password_wait_minutes', 5))
        new = re.sub(r'(["\'(])(' + '|'.join(re.escape(u) for u in ver) + r')(?=["\')])', lambda mm: mm.group(1) + mm.group(2) + '?v=' + ver[mm.group(2)], html)
        with open(f, 'w', encoding='utf-8') as fh:
            fh.write(new)
    print(f'Built {len(pages)} report pages (+ project pages) into _site/')


def write(url, content):
    path = url.lstrip('/')
    if path == '' or path.endswith('/'):
        path += 'index.html'
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, 'w', encoding='utf-8') as f:
        f.write(content)


def report():
    print('\nThe site was NOT updated because of these problems:\n', file=sys.stderr)
    for e in errors:
        print('  - ' + e, file=sys.stderr)
    sys.exit(1)


if __name__ == '__main__':
    main()
