import os
from dotenv import load_dotenv

# Load environmental variables from .env file
load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")

if not BOT_TOKEN or BOT_TOKEN == "YOUR_TELEGRAM_BOT_TOKEN_HERE":
    raise ValueError("Xatolik: BOT_TOKEN topilmadi yoki .env faylida o'zgartirilmadi!")
