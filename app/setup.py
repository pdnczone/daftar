#!/usr/bin/env python3
"""First-run setup, called by install.sh. Safe to run again: it only adds what is missing.

  setup.py prefs USER   (core stopped) Persian calendar, Saturday first, rial as the main currency
  setup.py seed         (core running) categories and accounts through the API
  setup.py finish USER  (core running) dollar rate and which accounts the total leaves out
"""
import json, os, sqlite3, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from panel import HOME, CONFIG  # noqa: E402

DB = os.path.join(HOME, 'data', 'ezbookkeeping.db')
NOW = int(time.time())


def uid(db, user):
    return db.execute('select uid from user where username = ? and deleted = 0', (user,)).fetchone()[0]


def prefs(user):
    db = sqlite3.connect(DB)
    # 4/3: Persian (Solar Hijri) calendar and dates; 6: week starts on Saturday; 257: fiscal year from 1 Farvardin.
    db.execute('update user set calendar_display_type = 4, date_display_type = 3, first_day_of_week = 6, '
               "fiscal_year_start = 257, default_currency = 'IRR' where username = ?", (user,))
    db.commit()
    db.close()


def seed():
    from web import api, accounts
    defaults = json.load(open(os.path.join(HOME, 'app', 'categories.json'), encoding='utf-8'))
    existing = api('transaction/categories/list.json')
    for kind, key in ((1, 'income'), (2, 'expense'), (3, 'transfer')):
        have = {p['name']: p for p in existing.get(str(kind), [])}
        for group in defaults[key]:
            parent = have.get(group['name'])
            pid = parent['id'] if parent else api('transaction/categories/add.json', {
                'name': group['name'], 'type': kind, 'parentId': '0', 'icon': '1', 'color': group['color'], 'comment': ''})['id']
            children = {c['name'] for c in (parent or {}).get('subCategories') or []}
            for name in group['children']:
                if name not in children:
                    api('transaction/categories/add.json', {
                        'name': name, 'type': kind, 'parentId': pid, 'icon': '1', 'color': group['color'], 'comment': ''})
    have = accounts()
    wanted = [(name, 2, '2196f3', False) for name in CONFIG['banks'].values() if name]
    if not wanted:
        wanted.append(('حساب بانکی', 2, '2196f3', False))
    acc = CONFIG['accounts']
    wanted += [('نقد', 1, '4caf50', False), (acc['savings'], 8, 'ff2d55', False), (acc['other'], 2, '9e9e9e', True)]
    for name, category, color, hidden in wanted:
        if name not in have:
            new = api('accounts/add.json', {'name': name, 'category': category, 'type': 1, 'icon': '100', 'color': color,
                                            'currency': 'IRR', 'balance': '0', 'balanceTime': NOW, 'comment': ''})
            if hidden:
                api('accounts/hide.json', {'id': new['id'], 'hidden': True})


def finish(user):
    from web import accounts
    accs = accounts()
    db = sqlite3.connect(DB)
    me = uid(db, user)
    rate = CONFIG.get('usd_rate_toman') or 0
    if rate:  # stored with 8 decimals: dollars per rial
        db.execute('delete from user_custom_exchange_rate where uid = ?', (me,))
        for currency, value in (('IRR', 100_000_000), ('USD', round(1e8 / (rate * 10)))):
            db.execute('insert into user_custom_exchange_rate (uid, deleted_unix_time, currency, rate, created_unix_time, '
                       'updated_unix_time) values (?, 0, ?, ?, ?, ?)', (me, currency, value, NOW, NOW))
    # The phone's total shows only spendable money: savings and the placeholder account are left out.
    leave_out = {accs[n]['id']: True for n in (CONFIG['accounts']['savings'], CONFIG['accounts']['other']) if n in accs}
    settings = [{'settingKey': 'totalAmountExcludeAccountIds', 'settingValue': json.dumps(leave_out, separators=(',', ':'))}]
    db.execute('delete from user_application_cloud_setting where uid = ?', (me,))
    db.execute('insert into user_application_cloud_setting (uid, settings, updated_unix_time) values (?, ?, ?)',
               (me, json.dumps(settings, separators=(',', ':')).encode(), NOW))
    db.commit()
    db.close()


if __name__ == '__main__':
    {'prefs': prefs, 'seed': seed, 'finish': finish}[sys.argv[1]](*sys.argv[2:])
