#!/usr/bin/env python3
"""Daftar: quick entry page and bank SMS receiver on top of ezBookkeeping.

GET  /<key>      the quick entry page
POST /<key>      {"text": sms}            records it under "other" and returns the category list
POST /<key>/set  {"id": id, "choice": c}  files it under the chosen category
The SMS is recorded on the first call, so closing the list on the phone loses nothing.
"""
import contextlib, datetime as dt, json, os, re, secrets, sqlite3, urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
import html, urllib.parse
from panel import jalali, page as budget_page, installments, read_json, MONTHS, TEHRAN, HOME, CONFIG, secret

ACC = CONFIG['accounts']
OTHER, SAVINGS, CARD, DEBT = ACC['other'], ACC['savings'], ACC.get('dollar_card') or '', ACC['debt']
BANK_NAMES = {'blu': 'بلو', 'en': 'اقتصاد نوین'}
# Parser id -> (account name, label); only the banks chosen at install time.
BANKS = {b: (a, BANK_NAMES[b]) for b, a in CONFIG['banks'].items() if a}
TRANSFER = 'انتقال به حساب دیگهٔ خودم'
INSTALLMENT = 'پرداخت '
SAVE = 'انتقال به پس‌انداز'
PASS = 'پول رد شدنی (نه خرج، نه درآمد)'
BUCKETS = ('واریز به اشخاص', 'سایر درآمد', 'سایر هزینه')
DIGITS = str.maketrans('۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩', '01234567890123456789')


def bank_accounts():
    """Names of the accounts whose money is "on the cards": the SMS banks, else every visible rial account."""
    names = [a for a, _ in BANKS.values()]
    return names or [n for n, a in accounts().items()
                     if a['currency'] == 'IRR' and not a['hidden'] and n not in (SAVINGS, DEBT, OTHER)]


def api(path, body=None):
    req = urllib.request.Request(
        f'http://127.0.0.1:{CONFIG["ports"]["core"]}/api/v1/' + path, data=json.dumps(body).encode() if body else None,
        headers={'Authorization': 'Bearer ' + secret('api.token'), 'Content-Type': 'application/json',
                 'X-Timezone-Offset': '210', 'X-Timezone-Name': 'Asia/Tehran'})
    return json.load(urllib.request.urlopen(req, timeout=15))['result']


def when_is(want, clock):
    """Unix time of a Persian date (year, month, day) at (hour, minute) in Tehran."""
    d = dt.date(want[0] + 621, 3, 15)
    for _ in range(380):
        if jalali(d) == want:
            return int(dt.datetime(d.year, d.month, d.day, *clock, tzinfo=TEHRAN).timestamp())
        d += dt.timedelta(1)
    return int(dt.datetime.now(TEHRAN).timestamp())


def parse(text):
    """Return the transaction in a bank SMS, or None: codes, one-time passwords and ads are ignored and not stored."""
    t = text.translate(DIGITS).replace('ي', 'ی').replace('ك', 'ک').replace('\u200f', '').replace('\u200e', '')
    num = lambda v: int(re.sub(r'\D', '', v))
    now = dt.datetime.now(TEHRAN)
    amount = re.search(r'([\d,٬]+)\s*ریال\s*(?:به حساب شما نشست|از حساب شما پرید)', t)
    balance = re.search(r'موجودی:\s*([\d,٬]+)', t)
    if amount and balance:
        day = re.search(r'(14\d\d)[./](\d\d)[./](\d\d)', t)
        clock = re.search(r'\b(\d\d):(\d\d)\b', t)
        when = when_is(tuple(map(int, day.groups())), tuple(map(int, clock.groups()))) if day and clock else int(now.timestamp())
        return {'bank': 'blu', 'income': 'نشست' in amount[0], 'amount': num(amount[1]), 'balance': num(balance[1]), 'time': when}
    # Eghtesad Novin: "برداشت:1234-567-...  -20,000,000ریال  مانده:18,867ریال  9/16-13:02"
    head = re.search(r'(واریز|برداشت)\s*:\s*\d[\d-]+\s+[+-]?\s*([\d,٬]+)\s*[+-]?\s*ریال', t)
    balance = re.search(r'مانده\s*:\s*([\d,٬]+)', t)
    stamp = re.search(r'\b(\d{1,2})/(\d{1,2})-(\d{1,2}):(\d\d)', t)
    if head and balance and stamp:
        month, day, hour, minute = map(int, stamp.groups())
        jy, jm, _ = jalali(now.date())
        year = jy - 1 if month > jm else jy  # the SMS has no year
        return {'bank': 'en', 'income': head[1] == 'واریز', 'amount': num(head[2]), 'balance': num(balance[1]),
                'time': when_is((year, month, day), (hour, minute))}
    return None


def accounts():
    return {a['name']: a for a in api('accounts/list.json')}


def categories(kind):
    return {c['name']: c['id'] for p in api('transaction/categories/list.json')[str(kind)] for c in p['subCategories']}


def body(sms, acc, category, note):
    return {'type': 2 if sms['income'] else 3, 'categoryId': category, 'time': sms['time'], 'utcOffset': 210,
            'sourceAccountId': acc, 'sourceAmount': sms['amount'] * 100, 'destinationAccountId': '0',
            'destinationAmount': 0, 'tagIds': [], 'pictureIds': [], 'comment': note, 'hideAmount': False}


def load_state():
    try:
        return json.load(open(os.path.join(HOME, 'data/sms.json')))
    except FileNotFoundError:
        return {}


def save_state(state):
    json.dump(state, open(os.path.join(HOME, 'data/sms.json'), 'w'))


def existing(sms, acc, state):
    """A row for this SMS that is already there (statement import, or a transfer chosen from the other bank's SMS).

    Returns (id, is_transfer); a transfer is always identified by its outgoing side.
    """
    claimed = {v['id'] for v in state.values() if v['bank'] == sms['bank']}
    db = sqlite3.connect(f'file:{HOME}/data/ezbookkeeping.db?mode=ro', uri=True)
    rows = db.execute(
        'select transaction_id, type, related_id from "transaction" where deleted = 0 and account_id = ? and amount = ? '
        'and type in (?, ?) and transaction_time between ? and ? order by abs(transaction_time - ?)',
        (int(acc), sms['amount'] * 100, *((2, 5) if sms['income'] else (3, 4)),
         (sms['time'] - 120) * 1000, (sms['time'] + 180) * 1000, sms['time'] * 1000)).fetchall()
    db.close()
    for txid, kind, related in rows:
        found = str(related if kind == 5 else txid)
        if found not in claimed:
            return found, kind in (4, 5)
    return None


def due_installments():
    jy, jm, _ = jalali(dt.datetime.now(TEHRAN).date())
    return [name for name, _, _, _, done in installments(jy, jm) if not done]


def debt_info(name):
    return next((d for d in read_json('debts.json', []) if d['name'] == name), {})


def record(text):
    sms = parse(text)
    if not sms or sms['bank'] not in BANKS:
        return None
    account, bank = BANKS[sms['bank']]
    acc = accounts()[account]['id']
    state = load_state()
    key = f"{sms['bank']}:{sms['time']}:{sms['income']}:{sms['amount']}:{sms['balance']}"
    cats = categories(1 if sms['income'] else 2)
    if key not in state:
        found = existing(sms, acc, state)
        if not found:
            other = cats['سایر درآمد' if sms['income'] else 'سایر هزینه']
            found = api('transactions/add.json', body(sms, acc, other, 'پیامک ' + bank))['id'], False
        state[key] = {**sms, 'id': found[0], 'transfer': found[1]}
        save_state(state)
    sign = 'واریز' if sms['income'] else 'برداشت'
    title = f"{sign} {sms['amount'] // 10:,} تومان ({bank})"
    transfers = [f"انتقال {'از' if sms['income'] else 'به'} {label}" for b, (_, label) in BANKS.items() if b != sms['bank']]
    transfers.append(TRANSFER)
    if state[key]['transfer']:
        return {'id': key, 'title': title + '، قبلاً انتقال ثبت شده', 'options': ['باشه']}
    if sms['income']:
        first = [c for c in CONFIG.get('income_first', []) if c in cats]
        options = first + [c for c in cats if c not in first] + transfers
    else:
        saving = [SAVE] if SAVINGS in accounts() else []
        options = [INSTALLMENT + n for n in due_installments() if not debt_info(n).get('dollar')] + list(cats) + saving + transfers
    return {'id': key, 'title': title + '، برای چی بود؟', 'options': options}


@contextlib.contextmanager
def shown(account):
    """ezBookkeeping refuses changes on a hidden account, so unhide it just for the change."""
    hidden = any(a['id'] == account and a['hidden'] for a in accounts().values())
    if hidden:
        api('accounts/hide.json', {'id': account, 'hidden': False})
    try:
        yield
    finally:
        if hidden:
            api('accounts/hide.json', {'id': account, 'hidden': True})


def make_transfer(sms, state, choice):
    accs = accounts()
    acc = accs[BANKS[sms['bank']][0]]['id']
    partner = next((b for b, (_, label) in BANKS.items() if b != sms['bank'] and choice.endswith(' ' + label)), None)
    other_account = accs[OTHER]['id']
    far = other_account if choice == TRANSFER else accs[SAVINGS if choice == SAVE else BANKS[partner][0]]['id']
    src, dst = (far, acc) if sms['income'] else (acc, far)
    new = body(sms, src, categories(3)['بین حساب‌های خودم'], 'انتقال بین حساب‌ها')
    new.update(type=4, destinationAccountId=dst, destinationAmount=sms['amount'] * 100)
    with shown(other_account):
        new_id = api('transactions/add.json', new)['id']
    api('transactions/delete.json', {'id': sms['id']})
    sms.update(id=new_id, transfer=True)
    if choice in (TRANSFER, SAVE):
        return
    # The other bank's SMS may have arrived first and been recorded on its own: the transfer replaces it.
    for key, twin in list(state.items()):
        if (twin['bank'] == partner and not twin['transfer'] and twin['income'] != sms['income']
                and twin['amount'] == sms['amount'] and abs(twin['time'] - sms['time']) <= 180):
            api('transactions/delete.json', {'id': twin['id']})
            twin.update(id=new_id, transfer=True)
            break


def choose(key, choice):
    state = load_state()
    sms = state[key]
    account = BANKS[sms['bank']][0]
    if not sms['transfer']:
        if choice.startswith('انتقال'):
            make_transfer(sms, state, choice)
        else:
            installment = choice[len(INSTALLMENT):] if choice.startswith(INSTALLMENT) else None
            cat = categories(1 if sms['income'] else 2)[debt_info(installment).get('category', 'قسط وام') if installment else choice]
            old = api('transactions/get.json?id=' + sms['id'])
            api('transactions/modify.json', {**body(sms, accounts()[account]['id'], cat, installment or old.get('comment', '')),
                                             'id': sms['id'], 'time': old['time']})
            if installment in due_installments():
                toggle_paid(installment)
        save_state(state)
    diff = (int(accounts()[account]['balance']) // 100 - sms['balance']) // 10
    note = '' if not diff else f' (اختلاف مانده با بانک: {diff:,} تومان)'
    return {'message': f'ثبت شد: {choice}{note}'}


def add_manual(form):
    kind = 1 if form['kind'] == 'income' else 2
    acc = next(a for a in accounts().values() if a['id'] == form['account'] and not a['hidden'])
    value = float(re.sub(r'[,٬\s]', '', form['amount'].translate(DIGITS).replace('٫', '.')))
    if not 0 < value < 1e10:
        raise ValueError('amount')
    amount = round(value * (1000 if acc['currency'] == 'IRR' else 100))  # toman or dollar -> stored units
    entry = body({'income': kind == 1, 'amount': 0, 'time': int(dt.datetime.now(TEHRAN).timestamp())},
                 acc['id'], categories(kind)[form['category']], form.get('note', '')[:200])
    entry['sourceAmount'] = amount
    api('transactions/add.json', entry)
    for name in due_installments():  # rent, bills and subscriptions tick themselves; loans share one category
        if kind == 2 and debt_info(name).get('category') == form['category']:
            toggle_paid(name)


def manual_page(key, message):
    esc = html.escape
    opts = ''.join(f'<option value="{a["id"]}">{esc(n)} ({"تومان" if a["currency"] == "IRR" else "دلار"})</option>'
                   for n, a in sorted(accounts().items(), key=lambda x: x[0] not in bank_accounts())
                   if not a['hidden'] and n != DEBT)
    cats = json.dumps({'expense': list(categories(2)), 'income': list(categories(1))}, ensure_ascii=False)
    jy, jm, _ = jalali(dt.datetime.now(TEHRAN).date())
    pay = ''.join(f'<form method=post action="/{key}/pay"><input type=hidden name=name value="{esc(n)}">'
                  f'<button>{"برداشتن تیک" if done else "پرداخت شد"}: {esc(n)}</button></form>'
                  for n, _, _, _, done in installments(jy, jm))
    accs = accounts()
    # Buttons for regular payments from one account, set in config.json under "quick_pay".
    pay_card = ''.join(
        f'<form method=post action="/{key}/add"><input type=hidden name=kind value=expense>'
        f'<input type=hidden name=account value="{accs[q["account"]]["id"]}"><input type=hidden name=category value="{esc(q["category"])}">'
        f'<input type=hidden name=note value="{esc(q["label"])}"><input name=amount inputmode=decimal value="{q.get("amount", "")}" aria-label="مبلغ">'
        f'<button>پرداخت {esc(q["label"])} از {esc(q["account"])}</button></form>'
        for q in CONFIG.get('quick_pay', []) if q.get('account') in accs)
    quick = f'<details><summary>پرداخت‌های سریع</summary>{pay_card}</details>' if pay_card else ''
    ticks = f'<details><summary>تیک پرداخت بدهی‌ها</summary>{pay}</details>' if pay else ''
    form = f'''<meta name=apple-mobile-web-app-title content="ثبت خرج">
<form method=post action="/{key}/add" id=main>
<div class=seg><label><input type=radio name=kind value=expense checked><span>هزینه</span></label>
<label><input type=radio name=kind value=income><span>درآمد</span></label></div>
<div class=amt><input name=amount inputmode=decimal autocomplete=off placeholder="0" aria-label="مبلغ" required><button type=button id=zeros>000+</button></div>
<label class=f>دسته<select name=category id=c></select></label><label class=f>از / به حساب<select name=account>{opts}</select></label>
<input name=note placeholder="توضیح (اختیاری)"><button>ثبت</button></form>
<script>const C={cats},F=document.getElementById('main');function f(){{c.replaceChildren(...C[F.kind.value].map(n=>new Option(n)))}}const c=document.getElementById('c');F.addEventListener('change',e=>{{if(e.target.name==='kind')f()}});f()</script>
{quick}{ticks}<p class=link><a href="/">باز کردن برنامهٔ کامل ←</a></p>'''
    return compose(form, message, key)


def toggle_paid(name):
    jy, jm, _ = jalali(dt.datetime.now(TEHRAN).date())
    if name in [d[0] for d in installments(jy, jm)]:
        paid = set(read_json('data/paid.json', [])) ^ {f'{jy}-{jm}:{name}'}
        json.dump(sorted(paid), open(os.path.join(HOME, 'data/paid.json'), 'w'), ensure_ascii=False)
        sync_debt()


def balances():
    """Money on the bank cards; savings accounts are left out."""
    accs = accounts()
    toman = sum(int(accs[n]['balance']) for n in bank_accounts() if n in accs) / 1000
    dollar = (f'<small>{html.escape(CARD)}: <bdi dir=ltr>${int(accs[CARD]["balance"]) / 100:,.2f}</bdi></small>'
              if CARD in accs else '')
    return f'<header class=hero><span>موجودی کارت‌ها</span><div><b>{toman:,.0f}</b> تومان</div>{dollar}</header>'


def sync_debt():
    """Keep the app's "Total liabilities" equal to this month's unpaid installments."""
    jy, jm, _ = jalali(dt.datetime.now(TEHRAN).date())
    owed = -sum(a or 0 for _, a, _, _, done in installments(jy, jm) if not done) * 1000  # toman -> stored rial units
    accs = accounts()
    if DEBT not in accs:
        if owed:
            api('accounts/add.json', {'name': DEBT, 'category': 5, 'type': 1, 'icon': '100', 'color': 'f44336', 'currency': 'IRR',
                                      'balance': str(owed), 'balanceTime': int(dt.datetime.now(TEHRAN).timestamp())})
        return
    acc = accs[DEBT]
    if int(acc['balance']) == owed:
        return
    db = sqlite3.connect(f'file:{HOME}/data/ezbookkeeping.db?mode=ro', uri=True)
    txid, when = db.execute('select transaction_id, transaction_time / 1000 from "transaction" '
                            'where deleted = 0 and type = 1 and account_id = ?', (int(acc['id']),)).fetchone()
    db.close()
    api('transactions/modify.json', {'id': str(txid), 'type': 1, 'categoryId': '0', 'time': when, 'utcOffset': 210,
                                     'sourceAccountId': acc['id'], 'sourceAmount': owed, 'destinationAccountId': '0',
                                     'destinationAmount': 0, 'tagIds': [], 'pictureIds': [], 'comment': '', 'hideAmount': False})


CSS = """<meta name=theme-color content="#f4f3ef" media="(prefers-color-scheme:light)"><meta name=theme-color content="#0e0f11" media="(prefers-color-scheme:dark)">
<style>
:root{--bg:#f4f3ef;--card:#fff;--ink:#17181a;--mute:#74767c;--line:#17181a14;--field:#f4f3ef;--accent:#0f6b54;--on:#fff}
@media(prefers-color-scheme:dark){:root{--bg:#0e0f11;--card:#18191d;--ink:#f1f1ee;--mute:#9a9ca3;--line:#ffffff17;--field:#222429;--accent:#2fb391;--on:#06231b}}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
body{background:var(--bg);color:var(--ink);font:15px/1.8 system-ui;max-width:480px;margin:auto;padding:14px 14px calc(40px + env(safe-area-inset-bottom));font-variant-numeric:tabular-nums}
h1{font-size:25px;font-weight:800;margin:6px 4px 12px}
.hero{background:linear-gradient(135deg,#0c3f33,#13795e);color:#fff;border-radius:24px;padding:18px 22px;margin:0 0 14px;box-shadow:0 12px 28px -14px #0c3f33}
.hero span,.hero small{color:#fff;opacity:.8;font-size:13px}.hero div{font-size:15px;line-height:1.5;margin:4px 0 8px}.hero b{font-size:38px;font-weight:800}
.card{background:var(--card);border:1px solid var(--line);border-radius:20px;padding:6px 18px 14px;margin:0 0 12px}
.card h2,.card>summary{font-size:16px;font-weight:800;margin:10px 0 8px}
summary{cursor:pointer;list-style:none;display:flex;justify-content:space-between;align-items:center}summary::-webkit-details-marker{display:none}
summary::after{content:"‹";color:var(--mute);font-size:22px;line-height:1;transition:transform .2s}details[open]>summary::after{transform:rotate(-90deg)}
.tx summary{gap:10px}details details.tx>summary{font-weight:400}details details{border-top:1px solid var(--line);padding:8px 0}details details>summary{font-weight:600}
input,select,button{font:inherit;font-size:16px;width:100%;min-height:48px;padding:10px 14px;margin:5px 0;border-radius:14px;border:1px solid transparent;background:var(--field);color:var(--ink);outline:0}
select{appearance:none;-webkit-appearance:none}
input:focus,select:focus{border-color:var(--accent)}
button{background:var(--accent);color:var(--on);font-weight:700;cursor:pointer;border:0}button:active{transform:scale(.98)}
.seg{display:flex;gap:4px;background:var(--field);border-radius:14px;padding:4px;margin:4px 0 8px}.seg label{flex:1;position:relative}
.seg input{position:absolute;opacity:0;min-height:0;margin:0;inset:0}.seg span{display:block;text-align:center;padding:7px;border-radius:11px;font-weight:700;color:var(--mute)}
.seg input:checked+span{background:var(--card);color:var(--ink);box-shadow:0 1px 4px #0002}
.amt{display:flex;gap:8px;align-items:center}.amt input{flex:1;min-width:0;font-size:30px;font-weight:800;text-align:center;direction:ltr;height:68px}
.amt button{width:auto;min-width:72px;height:68px;direction:ltr;background:var(--field);color:var(--accent)}
input[name=amount]{direction:ltr;text-align:center;font-weight:700}
.hint{display:block;min-height:22px;text-align:center;font-size:13px;color:var(--accent);font-weight:600}
.f{display:block;font-size:12px;color:var(--mute);margin-top:4px}.f select{display:block;color:var(--ink)}
form+form{margin-top:6px}small{color:var(--mute)}
.c{margin:12px 0}.b{height:8px;background:var(--line);border-radius:9px;margin:6px 0;overflow:hidden}.b i{display:block;height:100%;border-radius:9px}
.card>div[class=c]+div[class=c]{border-top:1px solid var(--line);padding-top:10px}
.r{padding:10px 0;border-bottom:1px solid var(--line)}.r:last-child{border:0}
.msg{position:fixed;z-index:9;left:20px;right:20px;max-width:440px;margin:auto;bottom:calc(18px + env(safe-area-inset-bottom));background:var(--accent);color:var(--on);border-radius:14px;padding:12px 16px;font-weight:700;text-align:center;box-shadow:0 8px 24px #0004}
a{color:var(--accent);text-decoration:none;font-weight:700}.link{text-align:center;margin:12px 0 0}
</style>"""


JS = r"""<script>
document.querySelectorAll('input[name=amount]').forEach(el=>{
const form=el.form,hint=document.createElement('span');hint.className='hint';(el.closest('.amt')||el).after(hint);
const usd=()=>{const a=form.account;if(!a)return false;if(a.tagName==='SELECT')return a.selectedOptions[0].text.includes('دلار');return true};
const latin=s=>s.replace(/[۰-۹]/g,d=>d.charCodeAt(0)-1776).replace(/[٠-٩]/g,d=>d.charCodeAt(0)-1632).replace(/٫/g,'.').replace(/[^0-9.]/g,'');
function words(n){const p=[];for(const[v,w]of[[1e9,'میلیارد'],[1e6,'میلیون'],[1e3,'هزار'],[1,'']]){const q=Math.floor(n/v);if(q){p.push(q.toLocaleString('fa-IR')+(w?' '+w:''));n-=q*v}}return p.join(' و ')}
function draw(){const at=latin(el.value.slice(0,el.selectionStart||0)).length,raw=latin(el.value),[a,...b]=raw.split('.');
el.value=a.replace(/\B(?=(\d{3})+(?!\d))/g,',')+(b.length?'.'+b.join(''):'');
if(document.activeElement===el){let i=0,k=0;while(i<el.value.length&&k<at){if(el.value[i]!==',')k++;i++}el.setSelectionRange(i,i)}
const n=parseFloat(raw);hint.textContent=!n?'':usd()?n.toLocaleString('fa-IR')+' دلار':words(Math.floor(n))+' تومان'}
el.addEventListener('input',draw);form.addEventListener('change',draw);draw()});
const q=document.getElementById('q');if(q){const t=x=>x.replace(/[۰-۹]/g,d=>d.charCodeAt(0)-1776).replace(/[,٬]/g,'');q.oninput=()=>document.querySelectorAll('.tx').forEach(r=>r.hidden=!t(r.querySelector('summary').textContent).includes(t(q.value)))}
const z=document.getElementById('zeros');if(z)z.onclick=()=>{const el=z.previousElementSibling;if(!el.value)return;el.value+='000';el.dispatchEvent(new Event('input'))};
// A save reloads the page: remember where you were and what was picked, and put it back.
const folds=()=>[...document.querySelectorAll('details:not(.tx)')],main=document.getElementById('main');
document.addEventListener('submit',()=>sessionStorage.setItem('at',JSON.stringify({y:scrollY,open:folds().map(d=>d.open),q:q?q.value:'',kind:main.kind.value,cat:main.category.value,acc:main.account.value})));
const at=JSON.parse(sessionStorage.getItem('at')||'null');
if(at){sessionStorage.removeItem('at');history.scrollRestoration='manual';folds().forEach((d,i)=>d.open=!!at.open[i]);
main.kind.value=at.kind;f();main.category.value=at.cat;main.account.value=at.acc;main.dispatchEvent(new Event('change',{bubbles:true}));
if(q&&at.q){q.value=at.q;q.oninput()}scrollTo(0,at.y)}
const msg=document.querySelector('.msg');if(msg){setTimeout(()=>msg.remove(),2500);history.replaceState(null,'',location.pathname)}
</script>"""


def where_it_went():
    """This Persian month's expenses by category group, largest first."""
    today = dt.datetime.now(TEHRAN).date()
    start = dt.datetime.combine(today - dt.timedelta(jalali(today)[2] - 1), dt.time(), TEHRAN)
    db = sqlite3.connect(f'file:{HOME}/data/ezbookkeeping.db?mode=ro', uri=True)
    rows = db.execute(
        'select p.name, c.name, sum(t.amount) from "transaction" t join account a on a.account_id = t.account_id '
        'join transaction_category c on c.category_id = t.category_id '
        'join transaction_category p on p.category_id = c.parent_category_id '
        "where t.deleted = 0 and t.type = 3 and a.currency = 'IRR' and t.transaction_time >= ? group by 1, 2",
        (int(start.timestamp()) * 1000,)).fetchall()
    db.close()
    if not rows:
        return '<p>این ماه هنوز خرجی ثبت نشده.</p>'
    groups = {}
    for group, name, amount in rows:
        groups.setdefault(group, []).append((amount / 1000, name))
    total = sum(v for g in groups.values() for v, _ in g)
    out = f'<p>جمع: <b>{total:,.0f}</b> تومان</p>'
    for group, items in sorted(groups.items(), key=lambda g: -sum(v for v, _ in g[1])):
        value = sum(v for v, _ in items)
        detail = '<br>'.join(f'{html.escape(n)}: {v:,.0f}' for v, n in sorted(items, reverse=True))
        out += (f'<div class=c><b>{html.escape(group)}</b> · {value:,.0f} <small>({value / total:.0%})</small>'
                f'<div class=b><i style="width:{value / total:.0%};background:#58f"></i></div><small>{detail}</small></div>')
    return out


def compose(form, message, key):
    """Put everything into cards: what is needed daily is open, history is folded."""
    head, rest = budget_page().split('<h1>', 1)
    month, rest = rest.split('</h1>', 1)
    sections = {}
    for part in rest.split('<h2>')[1:]:
        title, content = part.split('</h2>', 1)
        sections[title.split(' (')[0]] = (title, content)
    card = lambda title, content: f'<section class=card><h2>{title}</h2>{content}</section>'
    fold = lambda title, content: f'<details class=card><summary>{title}</summary>{content}</details>'
    strip = lambda block: block.split('</h2>', 1)[1]
    out = [head, CSS, f'<h1>{month}</h1>']
    if message:
        out.append(f'<p class=msg>{html.escape(message)}</p>')
    out.append(balances())
    out.append(card('ثبت جدید', form))
    title, content = sections['پس‌انداز']
    banks = ''.join(f'<option value="{a["id"]}">{html.escape(n)}</option>' for n, a in accounts().items() if n in bank_accounts())
    if SAVINGS in accounts():
        content += (f'<p>این ماه کنار گذاشتی: <b>{saved_this_month():,.0f}</b> تومان</p>'
                    f'<form method=post action="/{key}/save"><input name=amount inputmode=numeric placeholder="مبلغ به تومان" required>'
                    f'<select name=account>{banks}</select><button>کنار گذاشتم (به پس‌انداز)</button></form>')
    out.append(card(title, content))
    out.append(card('خرج این ماه کجا رفت', where_it_went()))
    out.append(card(*sections['بدهی‌های این ماه']))
    out.append(card(*sections['سقف هزینه']))
    out.append(fold(*sections['حداقل درآمد']))
    out.append(fold('مرتب کردن واریز و برداشت‌ها', sort_forms(key)))
    out.append(fold('ماه‌به‌ماه', strip(monthly())))
    out.append(fold('خرج‌ها و درآمدهای ثبت‌شده (ویرایش)', history(key)))
    out.append(JS)
    return ''.join(out)


def month_start():
    today = dt.datetime.now(TEHRAN).date()
    return int(dt.datetime.combine(today - dt.timedelta(jalali(today)[2] - 1), dt.time(), TEHRAN).timestamp()) * 1000


def transfer(src, dst, amount, when, note):
    """amount in stored units (1/100 of the currency)."""
    entry = body({'income': False, 'amount': 0, 'time': when}, src, categories(3)['بین حساب‌های خودم'], note)
    entry.update(type=4, sourceAmount=amount, destinationAccountId=dst, destinationAmount=amount)
    api('transactions/add.json', entry)


def save_money(form):
    accs = accounts()
    src = next(accs[n]['id'] for n in bank_accounts() if n in accs and accs[n]['id'] == form['account'])
    value = float(re.sub(r'[,٬\s]', '', form['amount'].translate(DIGITS)))
    if not 0 < value < 1e10:
        raise ValueError('amount')
    transfer(src, accs[SAVINGS]['id'], round(value * 1000), int(dt.datetime.now(TEHRAN).timestamp()), 'پس‌انداز')


def saved_this_month():
    db = sqlite3.connect(f'file:{HOME}/data/ezbookkeeping.db?mode=ro', uri=True)
    total = db.execute('select sum(amount) from "transaction" where deleted = 0 and type = 4 and related_account_id = ? '
                       'and transaction_time >= ?', (int(accounts()[SAVINGS]['id']), month_start())).fetchone()[0]
    db.close()
    return (total or 0) / 1000


def unsorted():
    """Names that still have no real category: {(kind, name): (rows, total)} for rial accounts."""
    cats = {**{v: 2 for k, v in categories(2).items() if k in BUCKETS},
            **{v: 1 for k, v in categories(1).items() if k in BUCKETS}}
    db = sqlite3.connect(f'file:{HOME}/data/ezbookkeeping.db?mode=ro', uri=True)
    rows = db.execute('select t.transaction_id, t.account_id, t.amount, t.transaction_time / 1000, t.comment, t.category_id '
                      'from "transaction" t join account a on a.account_id = t.account_id '
                      "where t.deleted = 0 and t.type in (2, 3) and a.currency = 'IRR'").fetchall()
    db.close()
    names = {}
    for row in rows:
        kind, note = cats.get(str(row[5])), row[4]
        if kind and note and not note.startswith(('پیامک', 'انتقال از اینترنت', 'پیگیری')):
            names.setdefault((kind, note), []).append(row)
    return names


def sort_name(form):
    """File every unsorted transaction of one name under a category, or mark it as money just passing through."""
    kind, name, choice = int(form['kind']), form['name'], form['category']
    rows = unsorted().get((kind, name), [])
    other = accounts()[OTHER]['id']
    cat = None if choice == PASS else categories(kind)[choice]
    with shown(other) if choice == PASS else contextlib.nullcontext():
        for txid, acc, amount, when, note, _ in rows:
            if choice == PASS:
                src, dst = (other, str(acc)) if kind == 1 else (str(acc), other)
                transfer(src, dst, amount, when, note)
                api('transactions/delete.json', {'id': str(txid)})
            else:
                entry = body({'income': kind == 1, 'amount': 0, 'time': when}, str(acc), cat, note)
                api('transactions/modify.json', {**entry, 'sourceAmount': amount, 'id': str(txid)})


def edit_one(form):
    """Give one recorded transaction its category and note; amount, account and date stay."""
    db = sqlite3.connect(f'file:{HOME}/data/ezbookkeeping.db?mode=ro', uri=True)
    acc, amount, when, kind, cur = db.execute(
        'select t.account_id, t.amount, t.transaction_time / 1000, t.type, a.currency from "transaction" t '
        'join account a on a.account_id = t.account_id where t.deleted = 0 and t.type in (2, 3) and t.transaction_id = ?',
        (int(form['id']),)).fetchone()
    db.close()
    kind = 1 if kind == 2 else 2  # stored type -> category kind
    note, choice = form.get('note', '')[:200], form['category']
    if choice == PASS:
        if cur != 'IRR':
            raise ValueError('currency')
        other = accounts()[OTHER]['id']
        with shown(other):
            transfer(*((other, str(acc)) if kind == 1 else (str(acc), other)), amount, when, note)
            api('transactions/delete.json', {'id': form['id']})
        return
    entry = body({'income': kind == 1, 'amount': 0, 'time': when}, str(acc), categories(kind)[choice], note)
    api('transactions/modify.json', {**entry, 'sourceAmount': amount, 'id': form['id']})


def history(key):
    esc = html.escape
    db = sqlite3.connect(f'file:{HOME}/data/ezbookkeeping.db?mode=ro', uri=True)
    rows = db.execute(
        'select t.transaction_id, t.transaction_time / 1000, t.type, t.amount, c.name, a.currency, t.comment from "transaction" t '
        'join account a on a.account_id = t.account_id left join transaction_category c on c.category_id = t.category_id '
        'where t.deleted = 0 and t.type in (2, 3) order by t.transaction_time desc limit 200').fetchall()
    db.close()
    names = {1: list(categories(1)), 2: list(categories(2))}
    out = ('<p><small>روی هر کدوم بزن، بگو برای چی بوده. مبلغ و تاریخ عوض نمیشه.</small></p>'
           '<input id=q type=search placeholder="جستجو: مبلغ، اسم، دسته یا تاریخ">')
    for txid, when, kind, amount, cat, cur, note in rows:
        y, m, d = jalali(dt.datetime.fromtimestamp(when, TEHRAN).date())
        money = f'{amount / 1000:,.0f} تومان' if cur == 'IRR' else f'{amount / 100:,.2f} $'
        options = ''.join(f'<option{" selected" if c == cat else ""}>{esc(c)}</option>'
                          for c in names[1 if kind == 2 else 2]) + (f'<option>{PASS}</option>' if cur == 'IRR' else '')
        out += (f'<details class="r tx"><summary><span><b style="color:{"#2a8" if kind == 2 else "#d33"}">{"+" if kind == 2 else "−"} {money}</b>'
                f' · {esc(cat or "")}<br><small>{y}/{m:02}/{d:02} · {esc(note)}</small></span></summary>'
                f'<form method=post action="/{key}/edit"><input type=hidden name=id value={txid}><select name=category>{options}</select>'
                f'<input name=note value="{esc(note)}" placeholder="مثلا: خرید میکروفون"><button>ذخیره</button></form></details>')
    return out


def sort_forms(key):
    out = '<p><small>یه بار برای هر اسم دسته بزن، همهٔ تراکنش‌هاش مرتب میشن.</small></p>'
    names = sorted(unsorted().items(), key=lambda x: -sum(r[2] for r in x[1]))[:15]
    options = {kind: ''.join(f'<option>{html.escape(c)}</option>' for c in categories(kind) if c not in BUCKETS)
               for kind in (1, 2)}
    for (kind, name), rows in names:
        out += (f'<form class=r method=post action="/{key}/sort"><b>{html.escape(name)}</b><br><small>'
                f'{"درآمد" if kind == 1 else "خرج"} · {len(rows)} بار · {sum(r[2] for r in rows) / 1000:,.0f} تومان</small>'
                f'<input type=hidden name=kind value={kind}><input type=hidden name=name value="{html.escape(name)}">'
                f'<select name=category required><option value="">انتخاب دسته…</option><option>{PASS}</option>{options[kind]}</select>'
                f'<button>ثبت برای همه</button></form>')
    return out


def monthly():
    """Income and expense per Persian month (transfers between own accounts are not counted)."""
    db = sqlite3.connect(f'file:{HOME}/data/ezbookkeeping.db?mode=ro', uri=True)
    rows = db.execute(
        'select t.transaction_time / 1000, t.type, t.amount, a.currency from "transaction" t '
        'join account a on a.account_id = t.account_id where t.deleted = 0 and t.type in (2, 3)').fetchall()
    db.close()
    months = {}
    for when, kind, amount, cur in rows:
        y, m, _ = jalali(dt.datetime.fromtimestamp(when, TEHRAN).date())
        months.setdefault((y, m), {}).setdefault(cur, [0, 0])[kind - 2] += amount / (1000 if cur == 'IRR' else 100)
    out = '<h2>ماه‌به‌ماه</h2>'
    for (y, m), currencies in sorted(months.items(), reverse=True):
        out += f'<div class=r><b>{MONTHS[m - 1]} {y}</b>'
        for cur, (income, spent) in sorted(currencies.items()):
            unit = 'تومان' if cur == 'IRR' else '$'
            out += (f'<br>درآمد <span style="color:#2a8">{income:,.0f}</span> · خرج <span style="color:#d33">{spent:,.0f}</span> '
                    f'· مانده <bdi dir=ltr>{income - spent:,.0f}</bdi> {unit}')
        out += '</div>'
    return out


class Server(HTTPServer):
    synced = 0

    def service_actions(self):  # called about twice a second; refresh the debt hourly so a new month shows up
        if dt.datetime.now().timestamp() - self.synced > 3600:
            self.synced = dt.datetime.now().timestamp()
            try:
                sync_debt()
            except Exception as e:
                print('error:', type(e).__name__, e, flush=True)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urllib.parse.urlsplit(self.path)
        key = secret('web.key')
        if not secrets.compare_digest(url.path.encode(), f'/{key}'.encode()):
            return self.send_error(404)
        message = {'m=ok': 'ثبت شد ✓', 'm=err': 'ثبت نشد، مبلغ و دسته رو چک کن.'}.get(url.query, '')
        out = manual_page(key, message).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Content-Length', str(len(out)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(out)

    def do_POST(self):
        key = secret('web.key')
        if secrets.compare_digest(self.path.encode(), f'/{key}/add'.encode()):
            try:
                raw = self.rfile.read(min(int(self.headers['Content-Length']), 4000)).decode()
                add_manual(dict(urllib.parse.parse_qsl(raw)))
                result = 'ok'
            except Exception as e:
                print('error:', type(e).__name__, e, flush=True)
                result = 'err'
            self.send_response(303)
            self.send_header('Location', f'/{key}?m={result}')
            return self.end_headers()
        for path, action in (('save', save_money), ('sort', sort_name), ('edit', edit_one)):
            if secrets.compare_digest(self.path.encode(), f'/{key}/{path}'.encode()):
                try:
                    raw = self.rfile.read(min(int(self.headers['Content-Length']), 4000)).decode()
                    action(dict(urllib.parse.parse_qsl(raw)))
                    result = 'ok'
                except Exception as e:
                    print('error:', type(e).__name__, e, flush=True)
                    result = 'err'
                self.send_response(303)
                self.send_header('Location', f'/{key}?m={result}')
                return self.end_headers()
        if secrets.compare_digest(self.path.encode(), f'/{key}/pay'.encode()):
            raw = self.rfile.read(min(int(self.headers['Content-Length']), 4000)).decode()
            toggle_paid(dict(urllib.parse.parse_qsl(raw)).get('name', ''))
            self.send_response(303)
            self.send_header('Location', f'/{key}')
            return self.end_headers()
        setting = self.path.endswith('/set')
        path = self.path[:-4] if setting else self.path
        if not secrets.compare_digest(path.encode(), f'/{key}'.encode()):
            return self.send_error(404)
        # The shortcut can only read JSON, so every answer is JSON and says what went wrong.
        text = ''
        try:
            data = json.loads(self.rfile.read(min(int(self.headers['Content-Length']), 4000)))
            if setting:
                result = choose(data['id'], data['choice']) if data.get('id') else {'message': 'چیزی ثبت نشد.'}
            else:
                text = str(data.get('text', ''))
                result = record(text)
            print('sms', 'set' if setting else f'text of {len(text)} chars', 'ok' if result else 'not a bank message', flush=True)
        except Exception as e:
            print('error:', type(e).__name__, e, flush=True)
            result = {'id': '', 'message': 'خطا در ثبت، دوباره امتحان کن.', 'title': 'خطا در ثبت', 'options': ['باشه']}
        if result is None:
            why = 'متن پیامک به سرور نرسید' if not text.strip() else 'این متن پیامک بانکی نبود'
            result = {'id': '', 'title': why, 'options': ['باشه']}
        out = json.dumps(result, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


if __name__ == '__main__':
    Server(('127.0.0.1', CONFIG['ports']['web']), Handler).serve_forever()  # one request at a time, so no double entries
