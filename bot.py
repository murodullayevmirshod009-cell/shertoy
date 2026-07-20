import asyncio
import logging
import re
import os
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, CommandObject
from aiogram.types import ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import config
import database
import currency_api

# Setup logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

# Initialize Bot and Dispatcher
bot = Bot(token=config.BOT_TOKEN)
dp = Dispatcher()

# Regex to parse patterns like "100 usd", "50.5 eur", "1,000 rub"
CONVERT_RE = re.compile(r'^\s*([\d\s,.]+)\s*([a-zA-Z]{3})\s*$')
# Regex to parse plain numbers like "100", "50.5", "1 000"
NUMBER_RE = re.compile(r'^\s*([\d\s,.]+)\s*$')

def clean_amount_str(amount_str):
    try:
        cleaned = amount_str.replace(" ", "").replace("\xa0", "")
        if ',' in cleaned and '.' in cleaned:
            cleaned = cleaned.replace(",", "")
        elif ',' in cleaned:
            parts = cleaned.split(',')
            if len(parts) == 2 and len(parts[1]) != 3:
                cleaned = cleaned.replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        return float(cleaned)
    except ValueError:
        return None

def get_main_menu():
    builder = ReplyKeyboardBuilder()
    builder.button(text="📊 Kurslar")
    builder.button(text="📈 Statistika")
    builder.button(text="🔔 Ogohlantirishlar")
    builder.button(text="⚙️ Sozlamalar")
    builder.adjust(2, 2)
    return builder.as_markup(resize_keyboard=True)

def get_conversion_inline_keyboard(amount):
    builder = InlineKeyboardBuilder()
    amt_str = f"{amount:.2f}"
    
    # Target conversion to UZS from major currencies
    builder.button(text="🇺🇸 USD ➡️ UZS", callback_data=f"inlineconv_{amt_str}_USD")
    builder.button(text="🇪🇺 EUR ➡️ UZS", callback_data=f"inlineconv_{amt_str}_EUR")
    builder.button(text="🇷🇺 RUB ➡️ UZS", callback_data=f"inlineconv_{amt_str}_RUB")
    builder.button(text="🇬🇧 GBP ➡️ UZS", callback_data=f"inlineconv_{amt_str}_GBP")
    builder.button(text="🇰🇿 KZT ➡️ UZS", callback_data=f"inlineconv_{amt_str}_KZT")
    builder.adjust(2)
    return builder.as_markup()

# --- COMMAND HANDLERS ---

@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    welcome_text = (
        "👋 <b>Valyuta kursi botiga xush kelibsiz!</b>\n\n"
        "Bot yordamida USD bazasidagi valyuta kurslarini ko'rishingiz, valyutalarni konvertatsiya qilishingiz, "
        "maxsus narx belgilab ogohlantirishlar o'rnatishingiz va kurs o'zgarishlari statistikasini ko'rishingiz mumkin.\n\n"
        "📄 Barcha buyruqlarni ko'rish uchun: /help"
    )
    await message.answer(welcome_text, parse_mode="HTML", reply_markup=get_main_menu())

@dp.message(Command("help"))
async def cmd_help(message: types.Message):
    help_text = (
        "📌 <b>Botning barcha buyruqlari ro'yxati:</b>\n\n"
        "<b>📊 Kurslar va Konvertatsiya:</b>\n"
        "/rates - Kurslarni kategoriyalar bo'yicha ko'rish (USD ga nisbatan)\n"
        "/rates [valyuta] - Faqat o'sha valyuta kursini ko'rish (masalan: <code>/rates USD</code>)\n"
        "/rates all - Barcha valyutalar (50+ davlat) kurslarini jadval ko'rinishida ko'rish\n"
        "/convert [miqdor] [kod1] [kod2] - Konvertatsiya qilish (masalan: <code>/convert 100 USD UZS</code>)\n"
        "/list - Barcha 41 ta valyutalar kodlari va nomlari ro'yxati\n\n"
        "<b>🔔 Ogohlantirishlar (Alert) tizimi:</b>\n"
        "/alert [valyuta] [narx] - Kurs belgilangan narxdan oshganda/tushganda ogohlantirish (masalan: <code>/alert USD 13000</code>)\n"
        "/alert [valyuta] [narx] below - Kurs belgilangan narxdan tushganda ogohlantirish (masalan: <code>/alert EUR 13500 below</code>)\n"
        "/alerts - Barcha faol ogohlantirishlaringiz ro'yxati\n"
        "/deletealert [tartib_raqam] - Ogohlantirishni o'chirish (masalan: <code>/deletealert 1</code>)\n"
        "/deleteall - Barcha ogohlantirishlaringizni o'chirish\n\n"
        "<b>⚙️ Sozlamalar va AI:</b>\n"
        "/stats - Kurs o'zgarishlari statistikasi (1s, 24s, 7 kun)\n"
        "/settings - Asosiy valyutani o'zgartirish\n"
        "/ask [savol] - Google AI Agentga savol berish (savol-javob)\n"
    )
    await message.answer(help_text, parse_mode="HTML", reply_markup=get_main_menu())

@dp.message(Command("list"))
async def cmd_list(message: types.Message):
    try:
        text = await currency_api.get_list_text()
        await message.answer(text, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Error in /list: {e}")
        await message.answer("⚠️ Ma'lumotlarni yuklashda xatolik yuz berdi.")

@dp.message(Command("rates"))
async def cmd_rates(message: types.Message, command: CommandObject):
    try:
        arg = command.args.strip().upper() if command.args else ""
        if not arg:
            # Categorized rates
            text = await currency_api.get_rates_categorized()
            await message.answer(text, parse_mode="HTML")
        elif arg == "ALL":
            # ASCII table view
            text = await currency_api.get_rates_all_table()
            await message.answer(text, parse_mode="HTML")
        else:
            # Single rate view
            text = await currency_api.get_single_rate_text(arg)
            await message.answer(text, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Error in /rates: {e}")
        await message.answer("⚠️ Kurslarni olishda xatolik yuz berdi.")

@dp.message(Command("convert"))
async def cmd_convert(message: types.Message, command: CommandObject):
    if not command.args:
        await message.answer(
            "⚠️ Noto'g'ri format. To'g'ri ishlatish:\n<code>/convert [miqdor] [kod1] [kod2]</code>\nMasalan: <code>/convert 100 USD UZS</code>",
            parse_mode="HTML"
        )
        return
        
    parts = command.args.split()
    if len(parts) != 3:
        await message.answer(
            "⚠️ Noto'g'ri format. Uchta qiymat kiritilishi kerak. Masalan: <code>/convert 100 USD UZS</code>",
            parse_mode="HTML"
        )
        return
        
    amount_str, from_ccy, to_ccy = parts
    amount = clean_amount_str(amount_str)
    if amount is None or amount <= 0:
        await message.answer("⚠️ Iltimos, miqdorni musbat son ko'rinishida kiriting.")
        return
        
    success, text = await currency_api.convert_currency(amount, from_ccy, to_ccy)
    await message.answer(text, parse_mode="HTML")

@dp.message(Command("alert"))
async def cmd_alert(message: types.Message, command: CommandObject):
    if not command.args:
        await message.answer(
            "⚠️ Noto'g'ri format. Ishlatish:\n<code>/alert [valyuta] [narx]</code> yoki <code>/alert [valyuta] [narx] below</code>\nMasalan: <code>/alert USD 13000</code>",
            parse_mode="HTML"
        )
        return
        
    parts = command.args.split()
    if len(parts) < 2 or len(parts) > 3:
        await message.answer("⚠️ Noto'g'ri format. Masalan: <code>/alert USD 13000</code> yoki <code>/alert EUR 13500 below</code>", parse_mode="HTML")
        return
        
    ccy = parts[0].upper().strip()
    try:
        rates, date_str = await currency_api.get_rates()
    except Exception:
        await message.answer("⚠️ Kurslarni olishda xatolik yuz berdi.")
        return
        
    if ccy not in rates:
        await message.answer(f"⚠️ Noto'g'ri valyuta kodi: {ccy}. Qabul qilinadigan ro'yxat: /list", parse_mode="HTML")
        return
        
    try:
        target_val = float(parts[1].replace(",", ""))
        if target_val <= 0:
            raise ValueError()
    except ValueError:
        await message.answer("⚠️ Iltimos, narxni to'g'ri musbat son ko'rinishida kiriting.")
        return
        
    condition = "above"
    # Calculate ccy rate in UZS (rates contain values in USD base: 1 USD = rates[ccy] ccy)
    # So 1 ccy = rates["UZS"] / rates[ccy] UZS
    rate_in_uzs = rates["UZS"] / rates[ccy] if rates[ccy] > 0 else 0
    
    if len(parts) == 3:
        cond_arg = parts[2].lower().strip()
        if cond_arg in ["above", "below"]:
            condition = cond_arg
        else:
            await message.answer("⚠️ Noto'g'ri shart. Faqat 'above' (oshsa) yoki 'below' (tushsa) bo'lishi mumkin.")
            return
    else:
        # Auto detect condition based on current rate in UZS
        condition = "above" if target_val > rate_in_uzs else "below"
        
    success, msg = database.add_alert(message.from_user.id, ccy, target_val, condition)
    cond_uz = "oshganda (above) 📈" if condition == "above" else "tushganda (below) 📉"
    
    if success:
        await message.answer(
            f"🔔 <b>Ogohlantirish o'rnatildi!</b>\n\n"
            f"💵 Valyuta: <b>{ccy}</b>\n"
            f"🎯 Maqsadli narx: <b>{target_val:,.2f} UZS</b>\n"
            f"⚡ Shart: Kurs shu narxdan <b>{cond_uz}</b> xabar beriladi.\n"
            f"📊 Joriy kurs: {rate_in_uzs:,.2f} UZS",
            parse_mode="HTML"
        )
    else:
        await message.answer(f"⚠️ {msg}")

@dp.message(Command("alerts"))
async def cmd_alerts(message: types.Message):
    alerts = database.get_alerts(message.from_user.id)
    if not alerts:
        await message.answer("🔔 Sizda faol ogohlantirishlar yo'q.")
        return
        
    text = "🔔 <b>Sizning faol ogohlantirishlaringiz:</b>\n\n"
    for idx, alert in enumerate(alerts, 1):
        cond_uz = "oshganda (above) 📈" if alert['condition'] == "above" else "tushganda (below) 📉"
        text += f"{idx}. <b>{alert['ccy_code']}</b> — {alert['target_value']:,.2f} UZS dan {cond_uz}\n"
        
    text += "\n💡 O'chirish uchun: <code>/deletealert [tartib_raqam]</code>\nBarchasini o'chirish: /deleteall"
    await message.answer(text, parse_mode="HTML")

@dp.message(Command("deletealert"))
async def cmd_deletealert(message: types.Message, command: CommandObject):
    if not command.args:
        await message.answer("⚠️ O'chirmoqchi bo'lgan ogohlantirishning tartib raqamini kiriting. Masalan: <code>/deletealert 1</code>", parse_mode="HTML")
        return
        
    try:
        idx = int(command.args.strip())
    except ValueError:
        await message.answer("⚠️ Tartib raqami butun son bo'lishi kerak.")
        return
        
    success, msg = database.delete_alert_by_index(message.from_user.id, idx)
    if success:
        await message.answer(f"✅ {msg}")
    else:
        await message.answer(f"⚠️ {msg}")

@dp.message(Command("deleteall"))
async def cmd_deleteall(message: types.Message):
    deleted_count = database.delete_all_alerts(message.from_user.id)
    await message.answer(f"✅ Barcha ({deleted_count} ta) ogohlantirishlaringiz o'chirildi.")

@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    # Stats relative to major currencies from CBU
    text = await currency_api.get_stats()
    await message.answer(text, parse_mode="HTML")

@dp.message(Command("settings"))
async def cmd_settings(message: types.Message):
    current_base = database.get_base_ccy(message.from_user.id)
    text = (
        f"⚙️ <b>Sozlamalar bo'limi:</b>\n\n"
        f"Joriy asosiy valyutangiz: <b>{current_base}</b>\n\n"
        f"Kurslar va hisob-kitoblar qaysi valyutaga nisbatan ko'rsatilishini xohlaysiz? Quyidagilardan tanlang:"
    )
    
    markup = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🇺🇿 UZS", callback_data="setccy_UZS"),
            InlineKeyboardButton(text="🇺🇸 USD", callback_data="setccy_USD")
        ],
        [
            InlineKeyboardButton(text="🇪🇺 EUR", callback_data="setccy_EUR"),
            InlineKeyboardButton(text="🇷🇺 RUB", callback_data="setccy_RUB")
        ]
    ])
    await message.answer(text, parse_mode="HTML", reply_markup=markup)

@dp.callback_query(F.data.startswith("setccy_"))
async def handle_set_ccy(call: types.CallbackQuery):
    ccy = call.data.split("_")[1]
    database.set_base_ccy(call.from_user.id, ccy)
    await call.answer(f"Asosiy valyuta {ccy} ga o'zgartirildi!")
    await call.message.edit_text(
        f"✅ <b>Sozlamalar saqlandi!</b>\n\n"
        f"Asosiy valyutangiz: <b>{ccy}</b>\n\n"
        f"Endi barcha kurslar {ccy} valyutasiga nisbatan ko'rsatiladi.",
        parse_mode="HTML"
    )

@dp.message(Command("ask"))
async def cmd_ask(message: types.Message, command: CommandObject):
    if not command.args:
        await message.answer("⚠️ Iltimos, AI agentiga savol bering. Masalan: <code>/ask O'zbekistonda nechta viloyat bor?</code>", parse_mode="HTML")
        return
        
    gemini_api_key = os.getenv("GEMINI_API_KEY")
    if not gemini_api_key:
        await message.answer(
            "⚠️ <b>AI Agent tizimida xatolik:</b>\n"
            "Ushbu funksiya ishlashi uchun botning <code>.env</code> faylida <code>GEMINI_API_KEY</code> kaliti o'rnatilgan bo'lishi shart.\n\n"
            "Siz o'zingizning API kalitingizni bot egasidan so'rashingiz yoki <i>Google AI Studio</i> platformasidan bepul olishingiz mumkin.",
            parse_mode="HTML"
        )
        return
        
    await message.bot.send_chat_action(chat_id=message.chat.id, action="typing")
    
    try:
        from google.antigravity import Agent, LocalAgentConfig
        config = LocalAgentConfig()
        async with Agent(config) as agent:
            response = await agent.chat(command.args)
            response_text = await response.text()
            
            try:
                await message.reply(f"🤖 <b>AI Javobi:</b>\n\n{response_text}", parse_mode="HTML")
            except Exception:
                await message.reply(f"🤖 AI Javobi:\n\n{response_text}")
    except Exception as e:
        logger.error(f"AI Agent error: {e}")
        await message.reply(f"⚠️ <b>AI Agent ishga tushishida xatolik:</b> {e}")

# --- KEYBOARD TEXT HANDLERS ---

@dp.message(F.text == "📊 Kurslar")
async def msg_rates(message: types.Message):
    # Triggers the categorized view
    text = await currency_api.get_rates_categorized()
    await message.answer(text, parse_mode="HTML")

@dp.message(F.text == "📈 Statistika")
async def msg_stats(message: types.Message):
    text = await currency_api.get_stats()
    await message.answer(text, parse_mode="HTML")

@dp.message(F.text == "🔔 Ogohlantirishlar")
async def msg_alerts(message: types.Message):
    await cmd_alerts(message)

@dp.message(F.text == "⚙️ Sozlamalar")
async def msg_settings(message: types.Message):
    await cmd_settings(message)

# --- TEXT MESSAGE CONVERTER & CALLBACKS ---

@dp.callback_query(F.data.startswith("inlineconv_"))
async def handle_inline_conv(call: types.CallbackQuery):
    try:
        _, amount_str, from_ccy = call.data.split("_")
        amount = float(amount_str)
        success, text = await currency_api.convert_currency(amount, from_ccy, "UZS")
        await call.message.edit_text(text, parse_mode="HTML")
    except Exception as e:
        logger.error(f"Error in inline conv: {e}")
        await call.answer("Xatolik yuz berdi.", show_alert=True)

@dp.message(F.text)
async def handle_text_messages(message: types.Message):
    text = message.text.strip()
    
    # 1. Check for complete pattern: "100 usd"
    convert_match = CONVERT_RE.match(text)
    if convert_match:
        amount_str = convert_match.group(1)
        ccy = convert_match.group(2).upper()
        amount = clean_amount_str(amount_str)
        if amount is None or amount <= 0:
            await message.reply("⚠️ Iltimos, to'g'ri va noldan katta miqdor kiriting.")
            return
            
        success, res_text = await currency_api.convert_currency(amount, ccy, "UZS")
        await message.reply(res_text, parse_mode="HTML")
        return
        
    # 2. Check for plain number: "100"
    number_match = NUMBER_RE.match(text)
    if number_match:
        amount_str = number_match.group(1)
        amount = clean_amount_str(amount_str)
        if amount is None or amount <= 0:
            await message.reply("⚠️ Iltimos, to'g'ri va noldan katta son kiriting.")
            return
            
        markup = get_conversion_inline_keyboard(amount)
        await message.reply(
            f"💵 <b>{amount:,.2f}</b> miqdorini qaysi valyutadan so'mga (UZS) o'tkazmoqchisiz?",
            parse_mode="HTML",
            reply_markup=markup
        )
        return
        
    # 3. Unrecognized
    unrecognized_text = (
        "❓ <b>Tushunmadim.</b>\n\n"
        "Iltimos, pastdagi menyudan foydalaning yoki barcha buyruqlar uchun /help buyrug'ini yuboring."
    )
    await message.reply(unrecognized_text, parse_mode="HTML", reply_markup=get_main_menu())

# --- BACKGROUND JOBS (SCHEDULER) ---

async def check_alerts_job(bot_instance: Bot):
    logger.info("Background job: checking alerts...")
    try:
        rates, date_str = await currency_api.get_rates()
    except Exception as e:
        logger.error(f"Scheduler failed to get rates: {e}")
        return
        
    alerts = database.get_all_alerts()
    for alert in alerts:
        alert_id = alert["id"]
        user_id = alert["user_id"]
        ccy = alert["ccy_code"]
        target = alert["target_value"]
        cond = alert["condition"]
        
        if ccy not in rates:
            continue
            
        # Calculate rate in UZS (1 USD = rates[ccy] ccy. 1 USD = rates["UZS"] UZS)
        rate_in_uzs = rates["UZS"] / rates[ccy] if rates[ccy] > 0 else 0
        
        trigger = False
        if cond == "above" and rate_in_uzs >= target:
            trigger = True
        elif cond == "below" and rate_in_uzs <= target:
            trigger = True
            
        if trigger:
            cond_text = "oshdi 📈" if cond == "above" else "tushdi 📉"
            text = (
                f"🔔 <b>Valyuta Kursi Ogohlantirishi!</b>\n\n"
                f"Belgilangan shart bajarildi:\n"
                f"💱 Valyuta: <b>{ccy}</b>\n"
                f"⚡ Shart: <b>{target:,.2f} UZS dan {cond_text}</b>\n"
                f"📈 Joriy kurs: <b>{rate_in_uzs:,.2f} UZS</b>\n\n"
                f"<i>(Ushbu ogohlantirish o'chirildi)</i>"
            )
            try:
                await bot_instance.send_message(chat_id=user_id, text=text, parse_mode="HTML")
                database.delete_alert(alert_id)
                logger.info(f"Triggered and deleted alert {alert_id} for user {user_id}")
            except Exception as e:
                logger.error(f"Failed to send message to user {user_id}: {e}")

# --- MAIN ---

async def main():
    logger.info("Bot starting up...")
    
    # Initialize scheduler
    scheduler = AsyncIOScheduler()
    scheduler.add_job(check_alerts_job, "interval", minutes=5, args=[bot])
    scheduler.start()
    logger.info("Scheduler started successfully (interval: 5 minutes)")
    
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()

if __name__ == "__main__":
    asyncio.run(main())
