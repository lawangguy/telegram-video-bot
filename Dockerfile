FROM python:3.10-slim

# Install FFmpeg and system dependencies
RUN apt-get update && apt-get install -y ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Telegram bot uses polling, but Render requires a web port to bind to. 
# We use a tiny dummy command or script execution structure here:
CMD ["python", "bot.py"]

