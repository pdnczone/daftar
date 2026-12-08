#!/usr/bin/env python3
"""Daily backup: database and settings into backups/YYYY-MM-DD.tar.gz, keeping the last 30."""
import datetime, glob, os, sqlite3, tarfile

HOME = os.environ.get('DAFTAR_HOME') or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(HOME)
os.makedirs('backups', exist_ok=True)
tmp = 'backups/db.tmp'
src = sqlite3.connect('data/ezbookkeeping.db')
dst = sqlite3.connect(tmp)
src.backup(dst)
dst.close()
src.close()
with tarfile.open(f'backups/{datetime.date.today()}.tar.gz', 'w:gz') as t:
    t.add(tmp, 'ezbookkeeping.db')
    for f in ['config.json', 'targets.json', 'debts.json', 'data/paid.json', 'data/sms.json']:
        if os.path.exists(f):
            t.add(f)
os.remove(tmp)
for old in sorted(glob.glob('backups/*.tar.gz'))[:-30]:
    os.remove(old)
print('backup:', f'{HOME}/backups/{datetime.date.today()}.tar.gz')
