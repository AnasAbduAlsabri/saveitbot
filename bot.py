import os
from dotenv import load_dotenv
import re
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ChatMemberUpdated
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters, ChatMemberHandler
)
import yt_dlp

load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN")
CHANNEL_ID = "@anas_axr_channel"
CHANNEL_LINK = "https://t.me/anas_axr_channel"

# ─── Channel Check ──────────────────────────────────────────────────────────

async def is_subscribed(user_id: int, context: ContextTypes.DEFAULT_TYPE) -> bool:
    try:
        member = await context.bot.get_chat_member(CHANNEL_ID, user_id)
        return member.status in ["member", "administrator", "creator"]
    except:
        return False

def subscription_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("اشترك في القناة", url=CHANNEL_LINK)],
        [InlineKeyboardButton("تحققت، جرّب مجدداً", callback_data="check_sub")]
    ])

# ─── Helpers ────────────────────────────────────────────────────────────────

def is_url(text: str) -> bool:
    return bool(re.match(r'https?://', text.strip()))

def get_video_info(url: str) -> dict:
    opts = {"quiet": True, "no_warnings": True, "extract_flat": False}
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)

def build_format_keyboard(url: str, info: dict) -> InlineKeyboardMarkup:
    formats = info.get("formats", [])
    seen = set()
    buttons = []

    for f in reversed(formats):
        height = f.get("height")
        vcodec = f.get("vcodec", "none")
        if height and vcodec != "none" and height not in seen:
            seen.add(height)
            buttons.append([InlineKeyboardButton(f"{height}p", callback_data=f"dl|video|{height}|{url}")])

    if not buttons:
        buttons.append([InlineKeyboardButton("أفضل جودة متاحة", callback_data=f"dl|video|best|{url}")])

    buttons.append([InlineKeyboardButton("صوت MP3", callback_data=f"dl|audio|mp3|{url}")])
    return InlineKeyboardMarkup(buttons)

async def download_and_send(msg, context, url: str, mode: str, quality: str):
    status = await msg.reply_text("يتم التحميل...")
    output_path = "/tmp/savebot_%(id)s.%(ext)s"

    if mode == "audio":
        opts = {
            "format": "bestaudio/best",
            "outtmpl": output_path,
            "quiet": True,
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        }
    else:
        fmt = "bv*+ba/b" if quality == "best" else f"bv[height<={quality}][ext=mp4]+ba[ext=m4a]/bv[height<={quality}]+ba/b[height<={quality}]"
        opts = {
            "format": fmt,
            "outtmpl": output_path,
            "quiet": True,
            "merge_output_format": "mp4",
        }

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            file_path = ydl.prepare_filename(info)
            file_path = re.sub(r'\.[^.]+$', '.mp3' if mode == "audio" else '.mp4', file_path)

        await status.edit_text("يتم الرفع...")

        file_size = os.path.getsize(file_path)
        if file_size > 50 * 1024 * 1024:
            await status.edit_text("الملف أكبر من 50MB. جرّب جودة أقل.")
            os.remove(file_path)
            return

        title = info.get("title", "")[:50]

        if mode == "audio":
            with open(file_path, "rb") as f:
                await msg.reply_audio(f, title=title)
        else:
            with open(file_path, "rb") as f:
                await msg.reply_video(f, caption=title, supports_streaming=True)

        await status.delete()
        os.remove(file_path)

    except Exception as e:
        err = str(e)
        if "Private video" in err:
            text = "الفيديو خاص."
        elif "not available" in err.lower():
            text = "الفيديو غير متاح."
        else:
            text = f"حدث خطأ:\n`{err[:200]}`"
        await status.edit_text(text, parse_mode="Markdown")

# ─── Handlers ───────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user.first_name
    if not await is_subscribed(update.effective_user.id, context):
        await update.message.reply_text(
            f"أهلاً {user}،\n\nاشترك في القناة أولاً للاستمرار.",
            reply_markup=subscription_keyboard()
        )
        return

    await update.message.reply_text(
        f"أهلاً {user}،\n\nأرسل رابط أي فيديو وسأحمّله لك مباشرة.\n\nيوتيوب، تيك توك، إنستقرام، تويتر، فيسبوك، وأكثر."
    )

async def handle_url(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not await is_subscribed(update.effective_user.id, context):
        await update.message.reply_text(
            "اشترك في القناة أولاً.",
            reply_markup=subscription_keyboard()
        )
        return

    url = update.message.text.strip()
    if not is_url(url):
        await update.message.reply_text("أرسل رابطاً صحيحاً.")
        return

    msg = await update.message.reply_text("يتم قراءة معلومات الفيديو...")

    try:
        info = get_video_info(url)
        title = info.get("title", "")[:60]
        duration = info.get("duration", 0)
        uploader = info.get("uploader", "")
        mins, secs = duration // 60, duration % 60

        caption = f"*{title}*\n"
        if uploader:
            caption += f"{uploader}\n"
        if duration:
            caption += f"{mins}:{secs:02d}\n"
        caption += "\nاختر الجودة:"

        keyboard = build_format_keyboard(url, info)
        await msg.edit_text(caption, reply_markup=keyboard, parse_mode="Markdown")

    except Exception as e:
        await msg.edit_text(f"تعذّر قراءة الرابط.\n\n`{str(e)[:150]}`", parse_mode="Markdown")

async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "check_sub":
        if await is_subscribed(query.from_user.id, context):
            await query.message.edit_text("تم التحقق. أرسل رابط الفيديو الآن.")
        else:
            await query.message.edit_text(
                "لم يتم الاشتراك بعد.",
                reply_markup=subscription_keyboard()
            )
        return

    parts = query.data.split("|", 3)
    if len(parts) < 4:
        return

    _, mode, quality, url = parts
    await query.message.delete()
    await download_and_send(query.message, context, url, mode, quality)

# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_url))

    print("SaveItBot running...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
