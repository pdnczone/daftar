<div align="center">

<img src="assets/logo.svg" width="128" height="128" alt="دفتر">

# دفتر

**حسابداری شخصی فارسی، روی سرور خودت. رایگان.**<br>
پیامک بانک خودش ثبت میشه، از گوشی می‌پرسه «برای چی بود؟» و آخر ماه می‌دونی پولت کجا رفت.

![Ubuntu | Debian](https://img.shields.io/badge/Ubuntu%20%7C%20Debian-server-0f6b54?style=flat-square&logo=ubuntu&logoColor=white)
![Python](https://img.shields.io/badge/Python-3-0f6b54?style=flat-square&logo=python&logoColor=white)
![ezBookkeeping](https://img.shields.io/badge/ezBookkeeping-2.2.0-0f6b54?style=flat-square)
![License](https://img.shields.io/badge/license-PolyForm%20Noncommercial-e9b44c?style=flat-square)
[![pdnczone.com](https://img.shields.io/badge/support-pdnczone.com-e9b44c?style=flat-square)](https://pdnczone.com)

[نصب](#نصب) · [آیفون و پیامک](docs/iphone.md) · [تنظیمات](docs/settings.md) · [سؤال‌های رایج](#سؤالهای-رایج) · [حمایت](#حمایت)

<br>

<table>
<tr>
<td><img src="docs/img/entry-light.png" width="250" alt="صفحهٔ ثبت خرج"></td>
<td><img src="docs/img/panel.png" width="250" alt="پس‌انداز و خرج‌های ماه"></td>
<td><img src="docs/img/entry-dark.png" width="250" alt="حالت تاریک"></td>
</tr>
<tr>
<td align="center"><sub>ثبت خرج و درآمد</sub></td>
<td align="center"><sub>پس‌انداز و خرج‌های ماه</sub></td>
<td align="center"><sub>حالت تاریک</sub></td>
</tr>
</table>

</div>

<div dir="rtl">

## چرا دفتر؟

بیشتر برنامه‌های حسابداری یا فارسی نیستن، یا اطلاعات مالیت رو روی سرور یکی دیگه نگه می‌دارن، یا ثبت کردن توشون اون‌قدر دردسر داره که بعد از یه هفته ولشون می‌کنی. دفتر روی سرور خودت نصب میشه و ثبت کردن رو تا جای ممکن خودکار می‌کنه.

| | |
|---|---|
| 📩 **ثبت خودکار پیامک بانک** | بلو و اقتصاد نوین. با رسیدن پیامک، شورتکات آیفون لیست دسته‌ها رو نشون میده و با یه لمس ثبت میشه. |
| ✍️ **صفحهٔ ثبت سریع** | برای پول نقد و هر چیزی که پیامک نداره. مبلغ موقع تایپ کاما می‌گیره و به حروف نوشته میشه («۲۵ میلیون تومان»). |
| 💰 **قانون پس‌انداز** | درصدی از درآمد (پیش‌فرض ۳۰٪) کنار گذاشته میشه و بقیه‌ش میشه «می‌تونی خرج کنی»، با سهم روزانه تا آخر ماه. |
| 🎯 **سقف خرج و حداقل درآمد** | برای هر دسته، با نوار پیشرفت و رنگ هشدار. |
| 🗓️ **قسط‌ها و پرداخت‌های ماهانه** | قسط وام، اجاره و اشتراک‌ها، با تیک «پرداخت شد» که وقتی خرجش ثبت بشه خودش می‌خوره. |
| 🧹 **مرتب کردن یه‌جا** | به همهٔ تراکنش‌های یه اسم یک بار دسته بده. «پول رد شدنی» برای پولی که نه خرجه نه درآمد. |
| 🔁 **انتقال بین حساب‌ها** | انتقال بین حساب‌های خودت و به پس‌انداز، خرج حساب نمیشه. |
| 📊 **برنامهٔ کامل** | گزارش، نمودار، چند حساب و چند ارز، از طریق ezBookkeeping. |
| 🛟 **بک‌آپ روزانه** | ۳۰ روز آخر، خودکار. |

## نصب

**پیش‌نیاز:** یه سرور اوبونتو یا دبیان، و یه دامنه یا زیردامنه که رکورد A اون به IP سرور اشاره کنه. پورت ۸۰ باید از بیرون باز باشه (برای گرفتن گواهی HTTPS).

```bash
git clone https://github.com/pdnczone/daftar.git && sudo bash daftar/install.sh
```

نصب‌کننده چهار تا سؤال می‌پرسه:

| سؤال | مثال |
|---|---|
| دامنه | `money.example.com` |
| پورت HTTPS | `443`؛ اگه دست برنامهٔ دیگه‌ایه، مثلاً `8443` |
| نام کاربری مدیر | `admin` |
| پیامک کدوم بانک‌ها | `blu`، `en`، `blu,en` یا `none` |

آخر نصب آدرس‌ها و رمز عبور نشون داده میشن. **رمز فقط همون یه بار نمایش داده میشه.**

<details>
<summary><b>نصب با یه دستور (curl)</b></summary>

<br>

تا وقتی ریپو خصوصیه، یه [توکن گیت‌هاب](https://github.com/settings/tokens) با دسترسی خوندن این ریپو لازمه:

```bash
curl -fsSL -H "Authorization: token TOKEN" https://raw.githubusercontent.com/pdnczone/daftar/main/install.sh | sudo DAFTAR_TOKEN=TOKEN bash
```

وقتی ریپو عمومی شد:

```bash
curl -fsSL https://raw.githubusercontent.com/pdnczone/daftar/main/install.sh | sudo bash
```
</details>

<details>
<summary><b>نصب بدون سؤال</b></summary>

<br>

```bash
sudo bash install.sh --domain money.example.com --port 443 --user admin --banks blu,en
```

| گزینه | کارش |
|---|---|
| `--domain` | دامنه |
| `--port` | پورت HTTPS (پیش‌فرض 443) |
| `--user` | نام کاربری مدیر |
| `--password` | رمز (پیش‌فرض: تصادفی) |
| `--banks` | `blu`، `en`، `blu,en` یا `none` |
| `--email` | ایمیل برای اطلاعیه‌های Let's Encrypt (اختیاری) |
| `--prefix` | پوشهٔ نصب (پیش‌فرض `/opt/daftar`) |
</details>

**کنار برنامه‌های دیگه:** دفتر فقط یه سایت جدا به nginx اضافه می‌کنه و به سایت‌های دیگه دست نمی‌زنه. پورت‌های داخلی رو از بین پورت‌های خالی انتخاب می‌کنه. اگه پورت ۸۰ یا پورت HTTPS دست برنامه‌ای غیر از nginx باشه، قبل از هر تغییری متوقف میشه.

**به‌روزرسانی:** همون دستور نصب رو دوباره اجرا کن. تراکنش‌ها، تنظیمات، رمز و آدرس‌ها می‌مونن.

## بعد از نصب

1. **برنامهٔ کامل** رو باز کن، وارد شو و از تنظیمات **2FA** رو روشن کن.
2. **موجودی حساب‌ها** رو وارد کن (حساب‌ها ← ویرایش).
3. **صفحهٔ ثبت خرج** رو روی گوشی باز کن و به صفحهٔ اصلی اضافه کن. [راهنما](docs/iphone.md#صفحهٔ-ثبت-خرج-روی-صفحهٔ-اصلی)
4. **شورتکات پیامک** رو بساز. [راهنما](docs/iphone.md#شورتکات-پیامک)
5. **سقف‌ها، حداقل درآمدها و قسط‌ها** رو تنظیم کن. [راهنما](docs/settings.md)

## پیامک چطور ثبت میشه

```mermaid
sequenceDiagram
    participant B as بانک
    participant P as آیفون
    participant D as دفتر
    B->>P: پیامک تراکنش
    P->>D: شورتکات متن پیامک رو می‌فرسته
    D-->>P: «برداشت ۱۵۰,۰۰۰ تومان، برای چی بود؟» و لیست دسته‌ها
    Note over D: همین الان با دستهٔ «سایر» ثبت شده
    P->>D: انتخاب دسته
    D-->>P: «ثبت شد» (و اگه مانده با بانک فرق داشت، میگه)
```

تراکنش با اولین پیام ثبت میشه. اگه لیست رو ببندی چیزی گم نمیشه و بعداً از بخش «ویرایش» دسته‌ش رو درست می‌کنی. پیامک‌های غیربانکی و رمزهای یک‌بارمصرف ذخیره نمیشن.

برای اندروید، هر برنامهٔ SMS forwarder که بتونه `{"text": "..."}` رو به یه آدرس POST کنه کار می‌کنه. [جزئیات](docs/iphone.md#اندروید)

## دستور `daftar`

```bash
sudo daftar links          # آدرس‌ها و نام کاربری
sudo daftar status         # وضعیت سرویس‌ها
sudo daftar logs           # آخرین لاگ‌ها
sudo daftar backup         # بک‌آپ همین الان
sudo daftar edit targets   # سقف‌ها و حداقل درآمدها
sudo daftar edit debts     # قسط‌ها و پرداخت‌های ماهانه
sudo daftar edit config    # حساب‌ها، بانک‌ها، پرداخت‌های سریع، نرخ دلار
sudo daftar password USER NEW_PASSWORD
sudo daftar 2fa-off USER   # اگه گوشی 2FA رو گم کردی
```

## ساختار

| سرویس | کارش | آدرس |
|---|---|---|
| `daftar-core` | ezBookkeeping: برنامهٔ کامل و دیتابیس | `https://دامنه/` |
| `daftar-web` | صفحهٔ ثبت خرج و دریافت پیامک | `https://دامنه/کلید-مخفی` |
| `daftar-panel` | پنل ماهانهٔ جدا | `https://دامنه/کلید-مخفی-دیگه` |
| `daftar-backup.timer` | بک‌آپ روزانه | — |

| مسیر | چی هست |
|---|---|
| `/opt/daftar/config.json` | حساب‌ها، بانک‌ها، پرداخت‌های سریع، نرخ دلار |
| `/opt/daftar/targets.json` | سقف‌ها، حداقل درآمدها، درصد پس‌انداز |
| `/opt/daftar/debts.json` | قسط‌ها و پرداخت‌های ماهانه |
| `/opt/daftar/data/` | دیتابیس |
| `/opt/daftar/backups/` | بک‌آپ‌های روزانه |
| `/opt/daftar/secret/` | کلیدها، توکن و تنظیمات ezBookkeeping |

## امنیت

- صفحهٔ ثبت خرج و پنل فقط با آدرسی باز میشن که یه کلید تصادفی داره. **این آدرس‌ها رو مثل رمز نگه دار.**
- ثبت‌نام عمومی بسته‌ست؛ فقط کاربری که موقع نصب ساختی وجود داره.
- همهٔ سرویس‌ها فقط روی `127.0.0.1` گوش میدن؛ از بیرون فقط HTTPS بازه.
- سرویس‌ها با کاربر جدای `daftar` و با محدودیت‌های systemd اجرا میشن.

## سؤال‌های رایج

<details>
<summary><b>پورت ۴۴۳ دست یه برنامهٔ دیگه‌ست (مثلاً پنل VPN).</b></summary>

<br>

موقع نصب یه پورت دیگه بده، مثلاً `8443`. آدرس میشه `https://money.example.com:8443`.
</details>

<details>
<summary><b>گواهی HTTPS گرفته نشد.</b></summary>

<br>

- رکورد A دامنه باید دقیقاً به IP همین سرور اشاره کنه. اگه از Cloudflare استفاده می‌کنی، پروکسی (ابر نارنجی) رو خاموش کن.
- پورت ۸۰ باید از بیرون باز باشه (فایروال سرور و پنل دیتاسنتر).

بعد نصب رو دوباره اجرا کن.
</details>

<details>
<summary><b>رمز رو فراموش کردم یا گوشی 2FA رو گم کردم.</b></summary>

<br>

```bash
sudo daftar password admin NEW_PASSWORD
sudo daftar 2fa-off admin
```
</details>

<details>
<summary><b>بک‌آپ رو چطور برگردونم؟</b></summary>

<br>

```bash
sudo systemctl stop daftar-core daftar-web daftar-panel
cd /opt/daftar && sudo tar -xzf backups/YYYY-MM-DD.tar.gz
sudo mv ezbookkeeping.db data/ezbookkeeping.db && sudo chown -R daftar:daftar /opt/daftar
sudo systemctl start daftar-core daftar-web daftar-panel
```

بک‌آپ‌ها روی همون سرورن. هر چند وقت یه بار یه نسخه رو جای دیگه هم نگه دار.
</details>

<details>
<summary><b>اسم حساب یا دسته رو عوض کردم، چیزی خراب میشه؟</b></summary>

<br>

اسم حساب‌ها رو توی `sudo daftar edit config` هم عوض کن. این دسته‌ها رو حذف نکن: `سایر هزینه`، `سایر درآمد`، `واریز به اشخاص`، `قسط وام` و `بین حساب‌های خودم`. [بیشتر](docs/settings.md)
</details>

## تست روی کامپیوتر خودت

روی مک (Apple Silicon) یا لینوکس، بدون root، nginx و systemd:

```bash
bash install.sh --local ~/daftar-test
```

برای خاموش کردنش: `pkill -f daftar-test`

## حمایت

دفتر **رایگانه** و رایگان هم می‌مونه. اگه به کارت اومد و خواستی از ادامهٔ ساختنش حمایت کنی، از اینجا می‌تونی:

<div align="center">

### [pdnczone.com](https://pdnczone.com)

</div>

ستاره دادن به ریپو، گزارش مشکل و پیشنهاد هم کمک بزرگیه.

## لایسنس

دفتر با لایسنس [**PolyForm Noncommercial 1.0.0**](LICENSE.md) منتشر شده:

- ✅ **استفادهٔ شخصی و غیرتجاری آزاده**: نصبش کن، تغییرش بده و برای خودت، خانواده‌ت یا یه مؤسسهٔ غیرانتفاعی استفاده‌ش کن.
- ❌ **فروش، اجاره یا استفاده در محصول و خدمت پولی مجاز نیست**، مگه با اجازهٔ کتبی. برای استفادهٔ تجاری از طریق [pdnczone.com](https://pdnczone.com) در تماس باش.

دفتر از [ezBookkeeping](https://github.com/mayswind/ezbookkeeping) (لایسنس MIT) استفاده می‌کنه. نصب‌کننده اون رو از گیت‌هاب رسمیش دانلود می‌کنه و داخل این ریپو نیست. [NOTICE](NOTICE) رو ببین.

<div align="center">
<br>
<sub>ساخته‌شده توسط <a href="https://pdnczone.com">pdnczone</a></sub>
</div>

</div>
