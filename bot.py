import os
import sqlite3
import logging
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ConversationHandler, ContextTypes, filters
)

# -------------------- Configuration --------------------
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID_RAW = os.getenv("ADMIN_CHAT_ID", "").strip()
DB_PATH = os.getenv("DB_PATH", "growth_team.db")
TZ = ZoneInfo(os.getenv("TIMEZONE", "Asia/Tehran"))

if not TOKEN:
    raise RuntimeError("BOT_TOKEN is not set.")
if not ADMIN_ID_RAW.isdigit():
    raise RuntimeError("ADMIN_CHAT_ID must be your numeric Telegram chat ID.")
ADMIN_ID = int(ADMIN_ID_RAW)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
log = logging.getLogger(__name__)

# Conversation states
NAME = 1
BOOK = 2
PAGES = 3
GRATITUDE = 4
AFFIRMATIONS = 5
INVITES = 6
FOLLOWUPS = 7
ACTIVE_CODES = 8
CONFIRM = 9

FIELDS = [
    ("book", "نام کتاب"),
    ("pages", "تعداد صفحات مطالعه"),
    ("gratitude", "تعداد شکرگزاری"),
    ("affirmations", "تعداد عبارات تأکیدی"),
    ("invites", "تعداد تماس دعوت"),
    ("followups", "تعداد جلسه پیگیری"),
    ("active_codes", "تعداد کد اکتیوی"),
]

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                full_name TEXT NOT NULL,
                username TEXT,
                joined_at TEXT NOT NULL
            )
        """)
        con.execute("""
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                report_date TEXT NOT NULL,
                book TEXT NOT NULL,
                pages INTEGER NOT NULL,
                gratitude INTEGER NOT NULL,
                affirmations INTEGER NOT NULL,
                invites INTEGER NOT NULL,
                followups INTEGER NOT NULL,
                active_codes INTEGER NOT NULL,
                submitted_at TEXT NOT NULL,
                UNIQUE(user_id, report_date),
                FOREIGN KEY(user_id) REFERENCES users(user_id)
            )
        """)

def now():
    return datetime.now(TZ)

def today_str():
    return now().date().isoformat()

def get_user(user_id):
    with db() as con:
        return con.execute("SELECT * FROM users WHERE user_id=?", (user_id,)).fetchone()

def save_user(user_id, full_name, username):
    with db() as con:
        con.execute("""
            INSERT INTO users(user_id, full_name, username, joined_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                full_name=excluded.full_name,
                username=excluded.username
        """, (user_id, full_name, username, now().isoformat(timespec="seconds")))

def get_report(user_id, day):
    with db() as con:
        return con.execute(
            "SELECT * FROM reports WHERE user_id=? AND report_date=?",
            (user_id, day)
        ).fetchone()

def save_report(user_id, data):
    with db() as con:
        con.execute("""
            INSERT INTO reports(
                user_id, report_date, book, pages, gratitude,
                affirmations, invites, followups, active_codes, submitted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id, report_date) DO UPDATE SET
                book=excluded.book,
                pages=excluded.pages,
                gratitude=excluded.gratitude,
                affirmations=excluded.affirmations,
                invites=excluded.invites,
                followups=excluded.followups,
                active_codes=excluded.active_codes,
                submitted_at=excluded.submitted_at
        """, (
            user_id, today_str(), data["book"], data["pages"],
            data["gratitude"], data["affirmations"], data["invites"],
            data["followups"], data["active_codes"],
            now().isoformat(timespec="seconds")
        ))

def report_text(user, report, title="گزارش رشد شخصی روزانه"):
    return (
        f"🌱 {title}\n"
        f"👤 نام: {user['full_name']}\n"
        f"📅 تاریخ: {report['report_date']}\n"
        f"📚 نام کتاب: {report['book']}\n"
        f"📖 صفحات مطالعه: {report['pages']}\n"
        f"🙏 شکرگزاری: {report['gratitude']}\n"
        f"✨ عبارات تأکیدی: {report['affirmations']}\n"
        f"📞 تماس دعوت: {report['invites']}\n"
        f"🤝 جلسات پیگیری: {report['followups']}\n"
        f"🔑 کد اکتیوی: {report['active_codes']}\n"
        f"🕒 زمان ثبت: {report['submitted_at']}"
    )

def main_menu():
    return ReplyKeyboardMarkup(
        [[KeyboardButton("📝 ثبت گزارش روزانه")]],
        resize_keyboard=True
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    existing = get_user(user.id)
    if existing:
        await update.message.reply_text(
            f"سلام {existing['full_name']} عزیز 🌱\n"
            "برای ثبت یا اصلاح گزارش امروز، دکمه زیر رو بزن.",
            reply_markup=main_menu()
        )
        return ConversationHandler.END

    await update.message.reply_text(
        "سلام! به ربات گزارش رشد شخصی تیم خوش اومدی 🌱\n\n"
        "برای شروع، لطفاً نام و نام خانوادگی‌ات رو وارد کن:"
    )
    return NAME

async def register_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    full_name = " ".join(update.message.text.strip().split())
    if len(full_name) < 3 or len(full_name) > 70 or full_name.startswith("/"):
        await update.message.reply_text("لطفاً نام و نام خانوادگی معتبر وارد کن.")
        return NAME
    u = update.effective_user
    save_user(u.id, full_name, u.username)
    await update.message.reply_text(
        f"ثبت‌نامت انجام شد، {full_name} عزیز 🌷\n"
        "از این به بعد با شناسه تلگرامت شناسایی می‌شی.",
        reply_markup=main_menu()
    )
    try:
        await context.bot.send_message(
            ADMIN_ID,
            f"🆕 عضو جدید ثبت‌نام کرد\n👤 {full_name}\n"
            f"🆔 Telegram ID: {u.id}"
        )
    except Exception:
        log.exception("Could not notify admin about new user")
    return ConversationHandler.END

async def begin_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = get_user(update.effective_user.id)
    if not user:
        await update.message.reply_text("اول با دستور /start ثبت‌نام کن.")
        return ConversationHandler.END

    context.user_data["report"] = {}
    old = get_report(update.effective_user.id, today_str())
    context.user_data["editing"] = bool(old)
    if old:
        await update.message.reply_text(
            "برای امروز قبلاً گزارش ثبت کردی. 🌱\n"
            "با ادامه، گزارش امروزت اصلاح و جایگزین می‌شه."
        )
    await update.message.reply_text("📚 نام کتابی که امروز مطالعه کردی چیه؟")
    return BOOK

async def receive_book(update: Update, context: ContextTypes.DEFAULT_TYPE):
    book = update.message.text.strip()
    if not book or len(book) > 120 or book.startswith("/"):
        await update.message.reply_text("لطفاً نام کتاب رو به‌صورت متنی وارد کن.")
        return BOOK
    context.user_data["report"]["book"] = book
    await update.message.reply_text("📖 چند صفحه مطالعه کردی؟ (فقط عدد)")
    return PAGES

async def receive_number(update: Update, context: ContextTypes.DEFAULT_TYPE):
    state = context.user_data.get("current_numeric_state")
    # This handler is routed by the current conversation state below.
    text = update.message.text.strip()
    if not text.isdigit() or int(text) > 100000:
        await update.message.reply_text("لطفاً فقط یک عدد صحیحِ صفر یا بیشتر وارد کن.")
        return state
    key, next_state, prompt = context.user_data["numeric_config"]
    context.user_data["report"][key] = int(text)
    await update.message.reply_text(prompt)
    return next_state

async def pages(update, context):
    context.user_data["numeric_config"] = ("pages", GRATITUDE, "🙏 تعداد شکرگزاری‌های امروزت چندتا بود؟")
    context.user_data["current_numeric_state"] = PAGES
    return await receive_number(update, context)

async def gratitude(update, context):
    context.user_data["numeric_config"] = ("gratitude", AFFIRMATIONS, "✨ چند عبارت تأکیدی گفتی؟")
    context.user_data["current_numeric_state"] = GRATITUDE
    return await receive_number(update, context)

async def affirmations(update, context):
    context.user_data["numeric_config"] = ("affirmations", INVITES, "📞 چند تماس دعوت داشتی؟")
    context.user_data["current_numeric_state"] = AFFIRMATIONS
    return await receive_number(update, context)

async def invites(update, context):
    context.user_data["numeric_config"] = ("invites", FOLLOWUPS, "🤝 چند جلسه پیگیری داشتی؟")
    context.user_data["current_numeric_state"] = INVITES
    return await receive_number(update, context)

async def followups(update, context):
    context.user_data["numeric_config"] = ("followups", ACTIVE_CODES, "🔑 چند کد اکتیوی ثبت کردی؟")
    context.user_data["current_numeric_state"] = FOLLOWUPS
    return await receive_number(update, context)

async def active_codes(update, context):
    text = update.message.text.strip()
    if not text.isdigit() or int(text) > 100000:
        await update.message.reply_text("لطفاً فقط یک عدد صحیحِ صفر یا بیشتر وارد کن.")
        return ACTIVE_CODES
    context.user_data["report"]["active_codes"] = int(text)
    data = context.user_data["report"]
    summary = (
        "🧾 لطفاً گزارش رو بررسی کن:\n\n"
        f"📚 نام کتاب: {data['book']}\n"
        f"📖 صفحات مطالعه: {data['pages']}\n"
        f"🙏 شکرگزاری: {data['gratitude']}\n"
        f"✨ عبارات تأکیدی: {data['affirmations']}\n"
        f"📞 تماس دعوت: {data['invites']}\n"
        f"🤝 جلسات پیگیری: {data['followups']}\n"
        f"🔑 کد اکتیوی: {data['active_codes']}\n\n"
        "گزارش ثبت بشه؟"
    )
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("✅ تأیید و ثبت", callback_data="confirm_report"),
        InlineKeyboardButton("❌ لغو", callback_data="cancel_report")
    ]])
    await update.message.reply_text(summary, reply_markup=keyboard)
    return CONFIRM

async def confirm_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if query.data == "cancel_report":
        await query.edit_message_text("ثبت گزارش لغو شد. هر زمان خواستی دوباره اقدام کن.")
        return ConversationHandler.END

    uid = update.effective_user.id
    data = context.user_data.get("report", {})
    if len(data) != 7:
        await query.edit_message_text("اطلاعات گزارش کامل نبود. لطفاً دوباره از منو شروع کن.")
        return ConversationHandler.END

    save_report(uid, data)
    user = get_user(uid)
    report = get_report(uid, today_str())
    await query.edit_message_text("✅ گزارش امروزت با موفقیت ثبت شد. ممنون از تلاشت! 🌱")
    try:
        await context.bot.send_message(
            ADMIN_ID,
            report_text(user, report) + ("\n\n✏️ این گزارش اصلاح‌شده است." if context.user_data.get("editing") else "")
        )
    except Exception:
        log.exception("Could not send report to admin")
        await context.bot.send_message(
            uid,
            "گزارشت ذخیره شد، اما ارسال اعلان برای مدیر با مشکل روبه‌رو شد. مدیر می‌تونه گزارش رو در آمار ربات ببیند."
        )
    context.user_data.pop("report", None)
    context.user_data.pop("editing", None)
    return ConversationHandler.END

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.pop("report", None)
    await update.message.reply_text("فرایند لغو شد.", reply_markup=main_menu())
    return ConversationHandler.END

def admin_only(update):
    return update.effective_user and update.effective_user.id == ADMIN_ID

async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin_only(update):
        await update.message.reply_text("این بخش فقط برای مدیر رباته.")
        return
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📅 گزارش‌های امروز", callback_data="adm_today")],
        [InlineKeyboardButton("📊 آمار هفتگی", callback_data="adm_week")],
        [InlineKeyboardButton("📈 آمار ماهانه", callback_data="adm_month")],
        [InlineKeyboardButton("⏳ اعضای بدون گزارش امروز", callback_data="adm_missing")],
        [InlineKeyboardButton("👥 تعداد اعضا", callback_data="adm_users")]
    ])
    await update.message.reply_text("پنل مدیریت گزارش رشد شخصی:", reply_markup=keyboard)

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    if not admin_only(update):
        await query.edit_message_text("دسترسی مجاز نیست.")
        return
    key = query.data
    today = now().date()
    with db() as con:
        users_count = con.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        if key == "adm_users":
            await query.edit_message_text(f"👥 تعداد اعضای ثبت‌نام‌شده: {users_count}")
            return
        if key == "adm_missing":
            rows = con.execute("""
                SELECT u.full_name FROM users u
                LEFT JOIN reports r ON r.user_id=u.user_id AND r.report_date=?
                WHERE r.id IS NULL ORDER BY u.full_name
            """, (today.isoformat(),)).fetchall()
            names = [r["full_name"] for r in rows]
            body = "\n".join(f"• {n}" for n in names) if names else "همه اعضا گزارش امروز رو ثبت کردن. 🎉"
            await query.edit_message_text(f"⏳ اعضای بدون گزارش امروز ({len(names)} نفر):\n\n{body}")
            return

        if key == "adm_today":
            start = today.isoformat()
            rows = con.execute("""
                SELECT u.full_name, r.* FROM reports r
                JOIN users u ON u.user_id=r.user_id
                WHERE r.report_date=? ORDER BY u.full_name
            """, (start,)).fetchall()
            if not rows:
                await query.edit_message_text("هنوز گزارشی برای امروز ثبت نشده.")
                return
            # Send individual reports to avoid Telegram message-length limits.
            await query.edit_message_text(f"گزارش امروز: {len(rows)} نفر")
            for row in rows:
                await context.bot.send_message(ADMIN_ID, report_text({"full_name": row["full_name"]}, row))
            return

        if key in ("adm_week", "adm_month"):
            days = 7 if key == "adm_week" else 30
            start = (today - timedelta(days=days-1)).isoformat()
            rows = con.execute("""
                SELECT u.full_name,
                       COUNT(r.id) AS report_days,
                       COALESCE(SUM(r.pages),0) AS pages,
                       COALESCE(SUM(r.gratitude),0) AS gratitude,
                       COALESCE(SUM(r.affirmations),0) AS affirmations,
                       COALESCE(SUM(r.invites),0) AS invites,
                       COALESCE(SUM(r.followups),0) AS followups,
                       COALESCE(SUM(r.active_codes),0) AS active_codes
                FROM users u
                LEFT JOIN reports r ON r.user_id=u.user_id
                    AND r.report_date BETWEEN ? AND ?
                GROUP BY u.user_id ORDER BY u.full_name
            """, (start, today.isoformat())).fetchall()
            title = "هفتگی (۷ روز اخیر)" if days == 7 else "ماهانه (۳۰ روز اخیر)"
            lines = [f"📊 آمار {title}", f"بازه: {start} تا {today.isoformat()}", ""]
            for r in rows:
                lines.append(
                    f"👤 {r['full_name']} — {r['report_days']} روز گزارش\n"
                    f"صفحات: {r['pages']} | شکرگزاری: {r['gratitude']} | "
                    f"تأکیدی: {r['affirmations']}\n"
                    f"دعوت: {r['invites']} | پیگیری: {r['followups']} | "
                    f"اکتیوی: {r['active_codes']}"
                )
            # Telegram limit safety: split output into chunks.
            await query.edit_message_text(f"آمار {title} آماده شد؛ جزئیات در پیام‌های بعدی ارسال می‌شه.")
            chunk = ""
            for line in lines:
                if len(chunk) + len(line) + 1 > 3500:
                    await context.bot.send_message(ADMIN_ID, chunk)
                    chunk = ""
                chunk += line + "\n"
            if chunk:
                await context.bot.send_message(ADMIN_ID, chunk)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "برای ثبت گزارش روزانه، دکمه «ثبت گزارش روزانه» رو بزن.\n"
        "برای شروع دوباره ثبت‌نام از /start استفاده کن.\n"
        "مدیر ربات برای پنل مدیریت دستور /admin رو بفرسته.",
        reply_markup=main_menu()
    )

def main():
    init_db()
    app = Application.builder().token(TOKEN).build()

    registration = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, register_name)]},
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True
    )

    report_flow = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex("^📝 ثبت گزارش روزانه$"), begin_report),
            CommandHandler("report", begin_report)
        ],
        states={
            BOOK: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_book)],
            PAGES: [MessageHandler(filters.TEXT & ~filters.COMMAND, pages)],
            GRATITUDE: [MessageHandler(filters.TEXT & ~filters.COMMAND, gratitude)],
            AFFIRMATIONS: [MessageHandler(filters.TEXT & ~filters.COMMAND, affirmations)],
            INVITES: [MessageHandler(filters.TEXT & ~filters.COMMAND, invites)],
            FOLLOWUPS: [MessageHandler(filters.TEXT & ~filters.COMMAND, followups)],
            ACTIVE_CODES: [MessageHandler(filters.TEXT & ~filters.COMMAND, active_codes)],
            CONFIRM: [CallbackQueryHandler(confirm_report, pattern="^(confirm_report|cancel_report)$")]
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True
    )

    app.add_handler(registration)
    app.add_handler(report_flow)
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^adm_"))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(MessageHandler(filters.Regex("^📝 ثبت گزارش روزانه$"), begin_report))
    print("Growth Team Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
