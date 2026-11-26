import os
import subprocess
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    ContextTypes,
    MessageHandler,
    CallbackQueryHandler,
    filters
)

TOKEN = os.getenv("TOKEN")
user_files = {}

# Lightweight health-check server so Render marks the Web Service as Live
class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"Bot is alive")

def start_health_server():
    port = int(os.getenv("PORT", 10000))
    server = HTTPServer(("0.0.0.0", port), HealthHandler)
    server.serve_forever()

async def handle_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    video = message.video or message.document
    
    if not video:
        return

    status_msg = await message.reply_text("📥 Downloading video...")
    file = await context.bot.get_file(video.file_id)
    
    input_path = f"input_{message.from_user.id}.mp4"
    await file.download_to_drive(input_path)
    user_files[message.from_user.id] = input_path

    keyboard = [
        [InlineKeyboardButton("360p", callback_data="res_360"),
         InlineKeyboardButton("480p", callback_data="res_480")],
        [InlineKeyboardButton("720p (HD)", callback_data="res_720"),
         InlineKeyboardButton("1080p (FHD)", callback_data="res_1080")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await status_msg.edit_text("✅ Video downloaded! Choose your target resolution:", reply_markup=reply_markup)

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

    await query.edit_message_text(f"🗜️ Compressing video to {choice.split('_')[1]}p using FFmpeg...")

    ffmpeg_cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-vf", scale_filter,
        "-vcodec", "libx264", "-crf", "28",
        "-acodec", "aac", output_path
    ]
    
    subprocess.run(ffmpeg_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    await query.edit_message_text("📤 Uploading compressed video...")

    with open(output_path, "rb") as compressed_file:
        await context.bot.send_video(chat_id=query.message.chat_id, video=compressed_file)

    os.remove(input_path)
    os.remove(output_path)
    del user_files[user_id]

def main():
    if not TOKEN:
        print("Error: TOKEN environment variable not found!")
        return

    # Start dummy web server in background thread for Render
    threading.Thread(target=start_health_server, daemon=True).start()
        
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, handle_video))
    app.add_handler(CallbackQueryHandler(button_callback))
    
    print("Bot is running...")
    app.run_polling()

if __name__ == "__main__":
    main()
