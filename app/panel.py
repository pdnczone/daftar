#!/usr/bin/env python3
"""Daftar panel: savings, debts, limits and minimums for this Persian month. Reads the database read-only."""
import datetime as dt, html, json, os, secrets, sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOME = os.environ.get('DAFTAR_HOME') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = json.load(open(os.path.join(HOME, 'config.json'), encoding='utf-8'))


def secret(name):
    return open(os.path.join(HOME, 'secret', name)).read().strip()


TEHRAN = dt.timezone(dt.timedelta(minutes=210))
MONTHS = 'فروردین اردیبهشت خرداد تیر مرداد شهریور مهر آبان آذر دی بهمن اسفند'.split()


def jalali(d):
    gy, gm, gd = d.year, d.month, d.day
    g = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    y2 = gy + 1 if gm > 2 else gy
    days = 355666 + 365 * gy + (y2 + 3) // 4 - (y2 + 99) // 100 + (y2 + 399) // 400 + gd + g[gm - 1]
    jy = -1595 + 33 * (days // 12053); days %= 12053
    jy += 4 * (days // 1461); days %= 1461
    if days > 365:
        jy += (days - 1) // 365; days = (days - 1) % 365
    if days < 186:
        return jy, 1 + days // 31, 1 + days % 31
    return jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def read_json(name, default):
    try:
        return json.load(open(os.path.join(HOME, name), encoding='utf-8'))
    except FileNotFoundError:
        return default


def installments(jy, jm):
    """Installments due in this Persian month: (name, amount in toman or None, which one, of how many, paid)."""
    paid = read_json('data/paid.json', [])
    for d in read_json('debts.json', []):
        n = (jy - d['start'][0]) * 12 + jm - d['start'][1] + 1
        if 1 <= n <= d['count']:
            yield d['name'], d['amount'], n, d['count'], f'{jy}-{jm}:{d["name"]}' in paid


def page():
    today = dt.datetime.now(TEHRAN).date()
    jy, jm, jd = jalali(today)
    start = dt.datetime.combine(today - dt.timedelta(jd - 1), dt.time(), TEHRAN)
    since = int(start.timestamp()) * 1000
    db = sqlite3.connect(f'file:{HOME}/data/ezbookkeeping.db?mode=ro', uri=True)
    rows = db.execute(
        'select c.name, a.currency, sum(t.amount), t.type from "transaction" t '
        'join transaction_category c on c.category_id = t.category_id '
        'join account a on a.account_id = t.account_id '
        'where t.deleted = 0 and t.type in (2, 3) and t.transaction_time >= ? '
        'group by 1, 2, 4', (since,)).fetchall()
    db.close()
    sums = {(n, cur): v / 100 for n, cur, v, _ in rows}
    targets = json.load(open(os.path.join(HOME, 'targets.json'), encoding='utf-8'))
    out = [f'<h1>{MONTHS[jm - 1]} {jy}</h1>']
    pct = targets['savings_percent']
    days = (31 if jm <= 6 else 30 if jm <= 11 else 29) - jd + 1
    out.append(f'<h2>پس‌انداز ({pct}٪ درآمد)</h2>')
    for cur, unit, div in (('IRR', 'تومان', 1000), ('USD', '$', 100)):  # amounts are in 1/100; rial -> toman
        if cur == 'USD' and not any(c == cur for _, c, _, _ in rows):
            continue
        income = sum(v for _, c, v, k in rows if c == cur and k == 2) / div
        spent = sum(v for _, c, v, k in rows if c == cur and k == 3) / div
        save = income * pct / 100
        due = sum(a or 0 for _, a, _, _, done in installments(jy, jm) if not done) if cur == 'IRR' else 0
        left = income - save - spent - due
        out.append(f'<div class=c><b>{unit}</b><br>درآمد این ماه: {income:,.0f}<br>باید پس‌انداز بشه: <b>{save:,.0f}</b><br>'
                   f'خرج‌شده: {spent:,.0f}<br>' + (f'بدهی‌های پرداخت‌نشده: {due:,.0f}<br>' if due else '') + f'<b style="color:{"#d33" if left < 0 else "#2a8"}">'
                   + (f'می‌تونی خرج کنی: {left:,.0f}' if left >= 0 else f'{-left:,.0f} بیشتر از حد مجاز خرج شده') + '</b>'
                   + (f'<br><small>روزی {left / days:,.0f} تا آخر ماه ({days} روز)</small>' if left > 0 and cur == 'IRR' else '') + '</div>')
    out.append('<h2>بدهی‌های این ماه</h2>')
    items = list(installments(jy, jm))
    out.append(f'<p>جمع این ماه: <b>{sum(a or 0 for _, a, _, _, _ in items):,.0f}</b> · '
               f'پرداخت‌نشده: <b>{sum(a or 0 for _, a, _, _, d in items if not d):,.0f}</b> تومان</p>')
    for name, amount, n, count, done in installments(jy, jm):
        money = f'{amount:,.0f} تومان' if amount else 'مبلغ ثبت نشده'
        out.append(f'<div class=c><b>{"✅" if done else "⏳"} {html.escape(name)}</b><br><small>{money} · {"ماهانه" if count > 999 else f"قسط {n} از {count}"}</small></div>')
    for key, title, is_limit in (('limits', 'سقف هزینه', True), ('minimums', 'حداقل درآمد', False)):
        out.append(f'<h2>{title}</h2>')
        for t in targets[key]:
            usd = t['currency'] == 'USD'
            got = sums.get((t['category'], t['currency']), 0) / (1 if usd else 10)  # rial -> toman
            rate = CONFIG.get('usd_rate_toman') or 0
            if not usd and not is_limit and rate:  # income paid in dollars counts at the configured rate
                got += sums.get((t['category'], 'USD'), 0) * rate
            goal = t.get('amount')
            unit = '$' if usd else 'تومان'
            fmt = lambda v: f'{v:,.2f}' if usd else f'{v:,.0f}'
            if goal:
                ratio = got / goal
                color = ('#d33' if ratio > 1 else '#e90' if ratio > .8 else '#2a8') if is_limit else ('#2a8' if ratio >= 1 else '#e90')
                note = (f'مانده {fmt(goal - got)}' if got <= goal else f'{fmt(got - goal)} بیشتر از سقف') if is_limit \
                    else (f'{fmt(goal - got)} تا هدف' if got < goal else 'رسید ✓')
                text = f'{fmt(got)} از {fmt(goal)} {unit} · {note}'
            else:
                ratio, color, text = 0, '#888', f'{fmt(got)} {unit} · هدف تعیین نشده'
            out.append(f'<div class=c><b>{html.escape(t["category"])}</b><div class=b><i style="width:{min(ratio, 1) * 100:.0f}%;'
                       f'background:{color}"></i></div><small>{text}</small></div>')
    return ('<!doctype html><html lang=fa dir=rtl><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">'
            '<title>دفتر</title><style>:root{color-scheme:light dark}body{font-family:system-ui;max-width:480px;margin:auto;padding:16px}'
            '.c{margin:14px 0}.b{height:10px;background:#8883;border-radius:5px;margin:5px 0;overflow:hidden}.b i{display:block;height:100%}</style>'
            + ''.join(out))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        # The secret path keeps others on the same Wi-Fi from reading the page.
        if not secrets.compare_digest(self.path.encode(), f'/{secret("panel.key")}'.encode()):
            return self.send_error(404)
        body = page().encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    assert jalali(dt.date(2026, 3, 21)) == (1405, 1, 1) and jalali(dt.date(2026, 12, 7)) == (1405, 9, 16)
    ThreadingHTTPServer(('127.0.0.1', CONFIG['ports']['panel']), Handler).serve_forever()
