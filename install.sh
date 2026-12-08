#!/usr/bin/env bash
# Daftar installer: personal accounting (ezBookkeeping + quick entry page + bank SMS + monthly panel).
#
#   sudo bash install.sh                      asks for the domain, the HTTPS port and the admin user
#   sudo bash install.sh --domain money.example.com --port 443 --user admin --banks blu,en
#   bash install.sh --local ~/daftar-test     no root, nginx or systemd: runs everything on this machine for testing
#
# Running it again updates the program and keeps every transaction, setting and key.
set -euo pipefail

EZ_VERSION=2.2.0
REPO=pdnczone/daftar
PREFIX=/opt/daftar
DOMAIN='' PORT='' ADMIN='' PASSWORD='' BANKS='' LOCAL='' EMAIL=''

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!  %s\033[0m\n' "$*" >&2; }
die() { printf '\033[1;31mخطا: %s\033[0m\n' "$*" >&2; exit 1; }

usage() {
	sed -n '2,8p' "$0" 2>/dev/null | sed 's/^# \{0,1\}//'
	cat <<'EOF'
Options:
  --domain NAME     domain that points to this server (an A record)
  --port N          HTTPS port (default 443)
  --user NAME       admin username (default admin)
  --password PASS   admin password (default: a random one, shown at the end)
  --banks LIST      bank SMS to read: blu, en, blu,en or none
  --email ADDR      email for Let's Encrypt notices (optional)
  --prefix DIR      install folder (default /opt/daftar)
  --local DIR       test install on this machine, no root needed
EOF
	exit 0
}

while [ $# -gt 0 ]; do
	case "$1" in
	--domain) DOMAIN=$2; shift ;;
	--port) PORT=$2; shift ;;
	--user) ADMIN=$2; shift ;;
	--password) PASSWORD=$2; shift ;;
	--banks) BANKS=$2; shift ;;
	--email) EMAIL=$2; shift ;;
	--prefix) PREFIX=$2; shift ;;
	--local) LOCAL=1; PREFIX=$2; shift ;;
	-h | --help) usage ;;
	*) die "گزینهٔ ناشناخته: $1 (برای راهنما --help)" ;;
	esac
	shift
done

# Answers from an earlier install, so an update asks nothing.
if [ -f "$PREFIX/install.env" ]; then
	# shellcheck disable=SC1091
	. "$PREFIX/install.env"
	DOMAIN=${DOMAIN:-$SAVED_DOMAIN} PORT=${PORT:-$SAVED_PORT} ADMIN=${ADMIN:-$SAVED_ADMIN} BANKS=${BANKS:-$SAVED_BANKS}
fi

ask() { # ask VAR "question" default
	local answer
	if [ -n "${!1}" ]; then return; fi
	if [ -r /dev/tty ]; then
		printf '%s [%s]: ' "$2" "$3" >/dev/tty
		IFS= read -r answer </dev/tty || true
	fi
	printf -v "$1" '%s' "${answer:-$3}"
}

# ---------------------------------------------------------------- source files
SRC=''
here=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)
if [ -n "$here" ] && [ -f "$here/app/web.py" ]; then
	SRC=$here
else
	# Piped through curl: fetch the rest of the project. A private repository needs DAFTAR_TOKEN (a GitHub token).
	SRC=$(mktemp -d)
	trap 'rm -rf "$SRC"' EXIT
	auth=()
	[ -n "${DAFTAR_TOKEN:-}" ] && auth=(-H "Authorization: Bearer $DAFTAR_TOKEN")
	curl -fsSL ${auth[@]+"${auth[@]}"} "https://api.github.com/repos/$REPO/tarball/${DAFTAR_REF:-main}" | tar -xz -C "$SRC" --strip-components=1 ||
		die "دانلود فایل‌های برنامه نشد. اگه ریپو خصوصیه، DAFTAR_TOKEN رو بده (راهنما: README)."
fi

# ---------------------------------------------------------------- questions
if [ -z "$LOCAL" ]; then
	[ "$(id -u)" = 0 ] || die "با sudo یا کاربر root اجرا کن."
	command -v apt-get >/dev/null || die "فعلاً فقط اوبونتو و دبیان پشتیبانی میشه."
	command -v systemctl >/dev/null || die "systemd پیدا نشد."
	ask DOMAIN "دامنه (رکورد A باید به IP همین سرور اشاره کنه)" ""
	[[ $DOMAIN =~ ^[A-Za-z0-9]([A-Za-z0-9.-]*[A-Za-z0-9])?\.[A-Za-z]{2,}$ ]] || die "دامنه درست نیست: '$DOMAIN'"
	ask PORT "پورت HTTPS" "443"
else
	DOMAIN=${DOMAIN:-localhost}
fi
[[ ${PORT:-0} =~ ^[0-9]+$ ]] || die "پورت باید عدد باشه."
ask ADMIN "نام کاربری مدیر" "admin"
[[ $ADMIN =~ ^[A-Za-z0-9_.-]{3,32}$ ]] || die "نام کاربری فقط حروف انگلیسی، عدد و _ . - (۳ تا ۳۲ حرف)."
ask BANKS "پیامک کدوم بانک‌ها خونده بشه؟ blu (بلو) / en (اقتصاد نوین) / blu,en / none" "blu"
case "$BANKS" in blu | en | blu,en | en,blu | none) ;; *) die "بانک‌ها: blu یا en یا blu,en یا none" ;; esac

# ---------------------------------------------------------------- ports
port_owner() { # prints the program listening on a TCP port, empty when free
	if command -v ss >/dev/null; then
		ss -Hltnp "sport = :$1" 2>/dev/null | sed -n 's/.*users:(("\([^"]*\)".*/\1/p' | head -1
	else
		lsof -nP -iTCP:"$1" -sTCP:LISTEN 2>/dev/null | awk 'NR==2{print $1}'
	fi
	return 0
}
port_used() { [ -n "$(port_owner "$1")" ] || { command -v ss >/dev/null && ss -Hltn "sport = :$1" | grep . >/dev/null; }; }
free_port() { local p=$1; while port_used "$p"; do p=$((p + 1)); done; echo "$p"; }

if [ -z "$LOCAL" ]; then
	[ "$PORT" != 80 ] || die "پورت ۸۰ برای گرفتن گواهی لازمه؛ یه پورت دیگه برای HTTPS بده (مثلاً 443 یا 8443)."
	for p in 80 "$PORT"; do
		owner=$(port_owner "$p")
		[ -z "$owner" ] || [ "$owner" = nginx ] ||
			die "پورت $p دست '$owner' هست. دفتر کنار nginx کار می‌کنه؛ یه پورت دیگه انتخاب کن یا اون برنامه رو پشت nginx ببر."
	done
fi

# ---------------------------------------------------------------- packages
if [ -z "$LOCAL" ]; then
	say "نصب پیش‌نیازها (nginx, python3, certbot)"
	export DEBIAN_FRONTEND=noninteractive
	apt-get update -qq
	apt-get install -y -qq nginx python3 curl ca-certificates certbot sqlite3 >/dev/null
	id daftar >/dev/null 2>&1 || useradd --system --home-dir "$PREFIX" --shell /usr/sbin/nologin daftar
fi
command -v python3 >/dev/null || die "python3 لازمه."

# ---------------------------------------------------------------- files
mkdir -p "$PREFIX"/{app,core,data,storage,log,backups,secret}
chmod 700 "$PREFIX/secret"
cp "$SRC"/app/*.py "$SRC/app/categories.json" "$PREFIX/app/"
for f in targets.json debts.json debts.example.json; do
	[ -f "$PREFIX/$f" ] || cp "$SRC/defaults/$f" "$PREFIX/$f"
done
[ -f "$PREFIX/config.json" ] || cp "$SRC/defaults/config.json" "$PREFIX/config.json"

case "$(uname -s)-$(uname -m)" in
Linux-x86_64) arch=linux-amd64 ;;
Linux-aarch64 | Linux-arm64) arch=linux-arm64 ;;
Linux-armv7l) arch=linux-armv7 ;;
Darwin-arm64) arch=macos-arm64 ;;
*) die "این پردازنده پشتیبانی نمیشه: $(uname -sm)" ;;
esac
if [ "$("$PREFIX/core/ezbookkeeping" --version 2>/dev/null | grep -o '[0-9][0-9.]*' | head -1)" != "$EZ_VERSION" ]; then
	say "دانلود ezBookkeeping $EZ_VERSION"
	tmp=$(mktemp -d)
	curl -fsSL "https://github.com/mayswind/ezbookkeeping/releases/download/v$EZ_VERSION/ezbookkeeping-v$EZ_VERSION-$arch.tar.gz" | tar -xz -C "$tmp"
	rm -rf "$PREFIX/core/public"
	cp -R "$tmp"/. "$PREFIX/core/"
	rm -rf "$tmp"
fi
EZ=("$PREFIX/core/ezbookkeeping" --no-boot-log --conf-path "$PREFIX/secret/ezbookkeeping.ini")

rand() { python3 -c "import secrets,sys; print(secrets.token_urlsafe(int(sys.argv[1])))" "$1"; }
[ -s "$PREFIX/secret/web.key" ] || rand 24 >"$PREFIX/secret/web.key"
[ -s "$PREFIX/secret/panel.key" ] || rand 12 >"$PREFIX/secret/panel.key"
WEBKEY=$(cat "$PREFIX/secret/web.key")
PANELKEY=$(cat "$PREFIX/secret/panel.key")

# Ports: keep the ones in config.json if they are still ours, else take free ones.
read -r CORE_PORT PANEL_PORT WEB_PORT < <(python3 -c "
import json,sys; p=json.load(open(sys.argv[1]))['ports']; print(p['core'], p['panel'], p['web'])" "$PREFIX/config.json")
if [ ! -f "$PREFIX/install.env" ]; then
	CORE_PORT=$(free_port 8780)
	PANEL_PORT=$(free_port $((CORE_PORT + 1)))
	WEB_PORT=$(free_port $((PANEL_PORT + 1)))
fi

python3 - "$PREFIX/config.json" "$BANKS" "$CORE_PORT" "$PANEL_PORT" "$WEB_PORT" <<'EOF'
import json, sys
path, banks, core, panel, web = sys.argv[1:]
c = json.load(open(path, encoding='utf-8'))
names = {'blu': 'بلو', 'en': 'اقتصاد نوین'}
if not c.get('banks'):
    c['banks'] = {b: names[b] for b in banks.split(',') if b in names}
c['ports'] = {'core': int(core), 'panel': int(panel), 'web': int(web)}
open(path, 'w', encoding='utf-8').write(json.dumps(c, ensure_ascii=False, indent=1) + '\n')
EOF

if [ -n "$LOCAL" ]; then
	BASE="http://127.0.0.1:$CORE_PORT"
elif [ "$PORT" = 443 ]; then
	BASE="https://$DOMAIN"
else
	BASE="https://$DOMAIN:$PORT"
fi

# Start from ezBookkeeping's own full config and set only what Daftar needs (section/key = value).
[ -f "$PREFIX/secret/ezbookkeeping.ini" ] || cp "$PREFIX/core/conf/ezbookkeeping.ini" "$PREFIX/secret/ezbookkeeping.ini"
[ -n "$(sed -n 's/^secret_key = \(.\{20,\}\)$/\1/p' "$PREFIX/secret/ezbookkeeping.ini")" ] || SECRET_KEY=$(rand 32)
python3 - "$PREFIX/secret/ezbookkeeping.ini" "${SECRET_KEY:-}" <<EOF
import re, sys
path, secret_key = sys.argv[1:]
want = {
    'server': {'http_addr': '127.0.0.1', 'http_port': '$CORE_PORT', 'domain': '$DOMAIN', 'root_url': '$BASE/',
               'static_root_path': '$PREFIX/core/public', 'enable_gzip': 'true', 'log_request': 'false'},
    'mcp': {'enable_mcp': 'false'},
    'database': {'type': 'sqlite3', 'db_path': '$PREFIX/data/ezbookkeeping.db', 'auto_update_database': 'true'},
    'log': {'mode': 'file', 'log_path': '$PREFIX/log/ezbookkeeping.log', 'log_file_rotate': 'true'},
    'storage': {'type': 'local_filesystem', 'local_filesystem_path': '$PREFIX/storage/'},
    'security': {'trusted_proxy_ips': '127.0.0.0/8', 'enable_api_token': 'true',
                 **({'secret_key': secret_key} if secret_key else {})},
    'auth': {'enable_two_factor': 'true', 'enable_forget_password': 'false'},
    'user': {'enable_register': 'false'},
    'exchange_rates': {'data_source': 'user_custom'},
}
out, section = [], ''
for line in open(path, encoding='utf-8').read().split('\n'):
    m = re.match(r'\[(\w+)\]', line)
    section = m[1] if m else section
    k = re.match(r'(\w+) =', line)
    if k and k[1] in want.get(section, {}):
        line = f'{k[1]} = {want[section][k[1]]}'
    out.append(line)
open(path, 'w', encoding='utf-8').write('\n'.join(out))
EOF

# ---------------------------------------------------------------- services
own() { [ -n "$LOCAL" ] || chown -R daftar:daftar "$PREFIX"; }
as_daftar() { if [ -n "$LOCAL" ]; then "$@"; else runuser -u daftar -- "$@"; fi; }

unit() { # unit NAME DESCRIPTION COMMAND...
	local name=$1 desc=$2
	shift 2
	cat >"/etc/systemd/system/$name.service" <<EOF
[Unit]
Description=$desc
After=network.target

[Service]
User=daftar
WorkingDirectory=$PREFIX/core
Environment=PYTHONDONTWRITEBYTECODE=1 DAFTAR_HOME=$PREFIX
ExecStart=$*
Restart=always
UMask=0077
NoNewPrivileges=true
ProtectSystem=strict
ProtectHome=true
PrivateTmp=true
ReadWritePaths=$PREFIX/data $PREFIX/storage $PREFIX/log $PREFIX/backups

[Install]
WantedBy=multi-user.target
EOF
}

start() { # start NAME COMMAND...
	local name=$1
	shift
	if [ -n "$LOCAL" ]; then
		pkill -f "$PREFIX/.*$name" 2>/dev/null || true
		(cd "$PREFIX/core" && DAFTAR_HOME=$PREFIX exec nohup "$@" >"$PREFIX/log/$name.log" 2>&1 </dev/null) &
	else
		systemctl daemon-reload
		systemctl enable --quiet "daftar-$name"
		systemctl restart "daftar-$name"
	fi
}

wait_port() {
	for _ in $(seq 60); do
		curl -s -o /dev/null "http://127.0.0.1:$1/" && return 0
		sleep 0.5
	done
	die "سرویس روی پورت $1 بالا نیومد. لاگ: $PREFIX/log/"
}

if [ -z "$LOCAL" ]; then
	unit daftar-core "Daftar core (ezBookkeeping)" "$PREFIX/core/ezbookkeeping --no-boot-log --conf-path $PREFIX/secret/ezbookkeeping.ini server run"
	unit daftar-web "Daftar quick entry page and bank SMS" "/usr/bin/python3 $PREFIX/app/web.py"
	unit daftar-panel "Daftar monthly panel" "/usr/bin/python3 $PREFIX/app/panel.py"
	cat >/etc/systemd/system/daftar-backup.service <<EOF
[Unit]
Description=Daftar daily backup
[Service]
Type=oneshot
User=daftar
UMask=0077
Environment=DAFTAR_HOME=$PREFIX
ExecStart=/usr/bin/python3 $PREFIX/app/backup.py
EOF
	cat >/etc/systemd/system/daftar-backup.timer <<'EOF'
[Unit]
Description=Daftar daily backup
[Timer]
OnCalendar=daily
Persistent=true
[Install]
WantedBy=timers.target
EOF
	systemctl stop daftar-core 2>/dev/null || true
fi

own
NEW_USER=''
if [ ! -f "$PREFIX/data/ezbookkeeping.db" ] || ! as_daftar "${EZ[@]}" userdata user-get -n "$ADMIN" >/dev/null 2>&1; then
	say "ساخت دیتابیس و کاربر $ADMIN"
	[ -n "$PASSWORD" ] || PASSWORD=$(rand 12)
	as_daftar "${EZ[@]}" database update >/dev/null
	as_daftar "${EZ[@]}" userdata user-add -n "$ADMIN" -m "$ADMIN@${DOMAIN/localhost/example.com}" -i "$ADMIN" -p "$PASSWORD" -c IRR >/dev/null
	as_daftar env DAFTAR_HOME="$PREFIX" python3 "$PREFIX/app/setup.py" prefs "$ADMIN"
	NEW_USER=1
fi

start core "$PREFIX/core/ezbookkeeping" --no-boot-log --conf-path "$PREFIX/secret/ezbookkeeping.ini" server run
wait_port "$CORE_PORT"

if [ ! -s "$PREFIX/secret/api.token" ]; then
	# A token that never expires, used only by the entry page on this machine.
	as_daftar "${EZ[@]}" userdata user-session-new -n "$ADMIN" -t api -e 0 |
		sed -n 's/.*\[NewToken\] *//p' | tr -d '[:space:]' >"$PREFIX/secret/api.token"
	[ -s "$PREFIX/secret/api.token" ] || die "ساخت توکن API نشد."
fi
chmod 600 "$PREFIX"/secret/*
own

say "دسته‌ها و حساب‌های پیش‌فرض"
as_daftar env DAFTAR_HOME="$PREFIX" python3 "$PREFIX/app/setup.py" seed
as_daftar env DAFTAR_HOME="$PREFIX" python3 "$PREFIX/app/setup.py" finish "$ADMIN"

start web python3 "$PREFIX/app/web.py"
start panel python3 "$PREFIX/app/panel.py"
wait_port "$WEB_PORT"
wait_port "$PANEL_PORT"
[ -n "$LOCAL" ] || systemctl enable --quiet --now daftar-backup.timer

# ---------------------------------------------------------------- nginx and HTTPS
if [ -z "$LOCAL" ]; then
	say "nginx و گواهی HTTPS برای $DOMAIN"
	if [ -d /etc/nginx/sites-enabled ] && grep -q sites-enabled /etc/nginx/nginx.conf; then
		SITE=/etc/nginx/sites-available/daftar.conf
		LINK=/etc/nginx/sites-enabled/daftar.conf
	else
		SITE=/etc/nginx/conf.d/daftar.conf
		LINK=''
	fi
	mkdir -p /var/www/daftar-acme
	redirect="https://\$host\$request_uri"
	[ "$PORT" = 443 ] || redirect="https://\$host:$PORT\$request_uri"
	http_block="server {
    listen 80;
    listen [::]:80;
    server_name $DOMAIN;
    server_tokens off;
    location /.well-known/acme-challenge/ { root /var/www/daftar-acme; }
    location / { return 301 $redirect; }
}"
	reload_nginx() {
		if ! nginx -t 2>/dev/null; then
			cp "$SITE.old" "$SITE" 2>/dev/null || rm -f "$SITE" "$LINK"
			nginx -t && systemctl reload nginx
			die "تنظیمات nginx خطا داشت و برگردونده شد (nginx -t رو ببین)."
		fi
		systemctl reload nginx 2>/dev/null || systemctl restart nginx
	}
	[ -f "$SITE" ] && cp "$SITE" "$SITE.old"
	CERT=/etc/letsencrypt/live/$DOMAIN
	if [ ! -f "$CERT/fullchain.pem" ]; then
		echo "$http_block" >"$SITE"
		[ -z "$LINK" ] || ln -sf "$SITE" "$LINK"
		systemctl enable --quiet --now nginx
		reload_nginx
		mail=(--register-unsafely-without-email)
		[ -n "$EMAIL" ] && mail=(-m "$EMAIL")
		certbot certonly --webroot -w /var/www/daftar-acme -d "$DOMAIN" --agree-tos -n "${mail[@]}" \
			--deploy-hook "systemctl reload nginx" ||
			die "گواهی گرفته نشد. چک کن رکورد A دامنهٔ $DOMAIN به IP همین سرور باشه و پورت ۸۰ از بیرون باز باشه، بعد دوباره نصب رو اجرا کن."
	fi
	cat >"$SITE" <<EOF
# Daftar ($DOMAIN). Written by install.sh; running it again rewrites this file.
$http_block

server {
    listen $PORT ssl;
    listen [::]:$PORT ssl;
    http2 on;
    server_name $DOMAIN;
    server_tokens off;
    ssl_certificate     $CERT/fullchain.pem;
    ssl_certificate_key $CERT/privkey.pem;
    client_max_body_size 15m;
    add_header Referrer-Policy no-referrer always;

    location = /$PANELKEY {
        access_log off;
        proxy_pass http://127.0.0.1:$PANEL_PORT;
    }
    location /$WEBKEY {
        access_log off;
        client_max_body_size 8k;
        proxy_pass http://127.0.0.1:$WEB_PORT;
    }
    location / {
        proxy_pass http://127.0.0.1:$CORE_PORT;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto https;
    }
}
EOF
	# "http2 on" needs nginx 1.25.1+; older ones take it on the listen line.
	if ! nginx -t 2>/dev/null && nginx -t 2>&1 | grep "\"http2\" directive" >/dev/null; then
		sed -i "/^    http2 on;/d; s/listen \(.*\)$PORT ssl;/listen \1$PORT ssl http2;/" "$SITE"
	fi
	[ -z "$LINK" ] || ln -sf "$SITE" "$LINK"
	reload_nginx
	rm -f "$SITE.old"
	command -v ufw >/dev/null && ufw status 2>/dev/null | grep "^Status: active" >/dev/null && ufw allow "$PORT/tcp" >/dev/null && ufw allow 80/tcp >/dev/null
fi

# ---------------------------------------------------------------- the daftar command and summary
if [ -z "$LOCAL" ]; then
	install -m 755 "$SRC/tools/daftar" /usr/local/bin/daftar
	sed -i "s|^P=.*|P=$PREFIX|" /usr/local/bin/daftar
fi
WEB_URL="$BASE/$WEBKEY"
PANEL_URL="$BASE/$PANELKEY"
if [ -n "$LOCAL" ]; then
	WEB_URL="http://127.0.0.1:$WEB_PORT/$WEBKEY"
	PANEL_URL="http://127.0.0.1:$PANEL_PORT/$PANELKEY"
fi
{
	echo "برنامهٔ کامل:     $BASE"
	echo "نام کاربری:       $ADMIN"
	echo "صفحهٔ ثبت خرج:    $WEB_URL"
	echo "پنل ماهانه:       $PANEL_URL"
	echo "آدرس شورتکات پیامک: همون آدرس صفحهٔ ثبت خرج"
} >"$PREFIX/secret/links.txt"
chmod 600 "$PREFIX/secret/links.txt"
cat >"$PREFIX/install.env" <<EOF
SAVED_DOMAIN='$DOMAIN'
SAVED_PORT='$PORT'
SAVED_ADMIN='$ADMIN'
SAVED_BANKS='$BANKS'
EOF
own

echo
say "دفتر آماده‌ست."
cat "$PREFIX/secret/links.txt"
if [ -n "$NEW_USER" ]; then
	echo "رمز عبور:         $PASSWORD"
	warn "رمز رو یه جا یادداشت کن؛ دیگه نشون داده نمیشه. بعد از ورود، توی تنظیمات 2FA رو روشن کن."
fi
echo
echo "آدرس صفحهٔ ثبت خرج مثل رمزه؛ به کسی نده. هر وقت خواستی: sudo daftar links"
