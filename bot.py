import asyncio
import os
import subprocess
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    CallbackQueryHandler,
    filters
)

TOKEN = os.getenv("TOKEN")
user_files = {}

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is alive")

    def log_message(self, format, *args):
        return

def start_health_server():
    port = int(os.getenv("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Bot is online! Send a small video (under 20 MB) to test resolution options."
    )

async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    video = message.video or message.document
    if not video:
        return

    if video.file_size and video.file_size > 20 * 1024 * 1024:
        await message.reply_text("⚠️ File is over 20 MB (Bot API download limit). Send a smaller clip.")
        return

    status_msg = await message.reply_text("📥 Downloading video...")
    try:
        file = await context.bot.get_file(video.file_id)
        input_path = f"input_{message.from_user.id}.mp4"
        await asyncio.wait_for(file.download_to_drive(input_path), timeout=60)
        user_files[message.from_user.id] = input_path

        keyboard = [
            [InlineKeyboardButton("360p", callback_data="res_360"),
             InlineKeyboardButton("480p", callback_data="res_480")],
            [InlineKeyboardButton("720p (HD)", callback_data="res_720"),
             InlineKeyboardButton("1080p (FHD)", callback_data="res_1080")]
        ]
        await status_msg.edit_text("✅ Downloaded! Choose target resolution:", reply_markup=InlineKeyboardMarkup(keyboard))
    except Exception as e:
        await status_msg.edit_text(f"❌ Download failed: {e}")

def run_ffmpeg(cmd):
    return subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    user_id = query.from_user.id
    if user_id not in user_files:
        await query.edit_message_text("❌ Session expired. Please send the video again.")
        return

    input_path = user_files[user_id]
    output_path = f"output_{user_id}.mp4"
    choice = query.data

    scale_filter = "scale=-2:360" if "360" in choice else \
                   "scale=-2:480" if "480" in choice else \
                   "scale=-2:720" if "720" in choice else "scale=-2:1080"

    await query.edit_message_text(f"🗜️ Compressing to {choice.split('_')[1]}p...")

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-vf", scale_filter,
        "-preset", "ultrafast",
        "-vcodec", "libx264", "-crf", "28",
        "-acodec", "aac", output_path
    ]

    await asyncio.to_thread(run_ffmpeg, ffmpeg_cmd)

    if not os.path.exists(output_path) or os.path.getsize(output_path) == 0:
        await query.edit_message_text("❌ Compression failed (output file empty). Try a shorter/simpler clip.")
        if os.path.exists(input_path):
            os.remove(input_path)
        user_files.pop(user_id, None)
        return

    await query.edit_message_text("📤 Uploading compressed video...")
    with open(output_path, "rb") as compressed_file:
        await context.bot.send_video(chat_id=query.message.chat_id, video=compressed_file)

    for p in (input_path, output_path):
        if os.path.exists(p):
            os.remove(p)
    user_files.pop(user_id, None)

def main():
    if not TOKEN:
        print("Error: TOKEN environment variable not found!")
        return

    threading.Thread(target=start_health_server, daemon=True).start()

    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, handle_video))
    app.add_handler(CallbackQueryHandler(button_callback))

    print("Bot is running...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
