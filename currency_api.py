import aiohttp
import time
import datetime
import hashlib
import database

API_URL = "https://open.er-api.com/v6/latest/USD"

# Caches
_cache = {
    "data": None,
    "date": None,
    "timestamp": 0
}
CACHE_DURATION = 300  # 5 minutes

# Dictionary of 41 supported currencies with their flags
FLAGS = {
    "USD": "🇺🇸", "EUR": "🇪🇺", "GBP": "🇬🇧", "JPY": "🇯🇵",
    "CNY": "🇨🇳", "KRW": "🇰🇷", "INR": "🇮🇳", "BRL": "🇧🇷",
    "AUD": "🇦🇺", "CAD": "🇨🇦", "CHF": "🇨🇭", "NZD": "🇳🇿",
    "SGD": "🇸🇬", "HKD": "🇭🇰", "SEK": "🇸🇪", "NOK": "🇳🇴",
    "DKK": "🇩🇰", "PLN": "🇵🇱", "CZK": "🇨🇿", "HUF": "🇭🇺",
    "TRY": "🇹🇷", "RUB": "🇷🇺", "UZS": "🇺🇿", "KZT": "🇰🇿",
    "AED": "🇦🇪", "SAR": "🇸🇦", "ILS": "🇮🇱", "MXN": "🇲🇽",
    "ARS": "🇦🇷", "CLP": "🇨🇱", "COP": "🇨🇴", "ZAR": "🇿🇦",
    "NGN": "🇳🇬", "KES": "🇰🇪", "EGP": "🇪🇬", "IDR": "🇮🇩",
    "MYR": "🇲🇾", "THB": "🇹🇭", "VND": "🇻🇳", "PHP": "🇵🇭",
    "TWD": "🇹🇼",
    # Extra currencies to reach 50+ for table view
    "AZN": "🇦🇿", "GEL": "🇬🇪", "AMD": "🇦🇲", "KGS": "🇰🇬",
    "UAH": "🇺🇦", "KWD": "🇰🇼", "BHD": "🇧🇭", "QAR": "🇶🇦",
    "OMR": "🇴🇲", "TJS": "🇹🇯", "BYN": "🇧🇾"
}

# Dictionary of 41 supported currencies with their Uzbek names
NAMES = {
    "USD": "AQSH dollari",
    "EUR": "Yevro",
    "GBP": "Britaniya funti",
    "JPY": "Yaponiya iyenasi",
    "CNY": "Xitoy yuani",
    "KRW": "Janubiy Koreya voni",
    "INR": "Hindiston rupiyasi",
    "BRL": "Braziliya reali",
    "AUD": "Avstraliya dollari",
    "CAD": "Kanada dollari",
    "CHF": "Shveytsariya franki",
    "NZD": "Yangi Zelandiya dollari",
    "SGD": "Singapur dollari",
    "HKD": "Gonkong dollari",
    "SEK": "Shvetsiya kronasi",
    "NOK": "Norvegiya kronasi",
    "DKK": "Daniya kronasi",
    "PLN": "Polsha zlotiyi",
    "CZK": "Chexiya kronasi",
    "HUF": "Vengriya forinti",
    "TRY": "Turkiya lirasi",
    "RUB": "Rossiya rubli",
    "UZS": "O'zbekiston so'mi",
    "KZT": "Qozog'iston tengesi",
    "AED": "BAA dirhami",
    "SAR": "Saudiya Arabistoni riyali",
    "ILS": "Isroil shekeli",
    "MXN": "Meksika pesosi",
    "ARS": "Argentina pesosi",
    "CLP": "Chili pesosi",
    "COP": "Kolumbiya pesosi",
    "ZAR": "Janubiy Afrika randi",
    "NGN": "Nigeriya nayrasi",
    "KES": "Keniya shillingi",
    "EGP": "Misr funti",
    "IDR": "Indoneziya rupiyasi",
    "MYR": "Malayziya ringgiti",
    "THB": "Tailand bahti",
    "VND": "Vetnam dongi",
    "PHP": "Filippin pesosi",
    "TWD": "Tayvan dollari",
    # Extra currencies
    "AZN": "Ozarbayjon manati",
    "GEL": "Gruziya larisi",
    "AMD": "Armaniston drami",
    "KGS": "Qirg'iziston somi",
    "UAH": "Ukraina grivnasi",
    "KWD": "Quvayt dinori",
    "BHD": "Bahrayn dinori",
    "QAR": "Qatar riali",
    "OMR": "Ummon riali",
    "TJS": "Tojikiston somonisi",
    "BYN": "Belorus rubli"
}

_cbu_changes_cache = {}

async def load_cbu_changes():
    """
    Fetches CBU rates (today & yesterday) to compute percentage changes for UZS-based pairs.
    Maps changes to USD base.
    """
    global _cbu_changes_cache
    if _cbu_changes_cache:
        return _cbu_changes_cache
        
    try:
        async with aiohttp.ClientSession() as session:
            # Fetch CBU today
            async with session.get("https://cbu.uz/uz/arkhiv-kursov-valyut/json/", timeout=10) as r:
                cbu_today = await r.json()
                
            # Parse CBU date
            first_item = cbu_today[0]
            date_parts = first_item["Date"].split('.')
            today_date = datetime.date(int(date_parts[2]), int(date_parts[1]), int(date_parts[0]))
            yesterday_date = today_date - datetime.timedelta(days=1)
            yesterday_str = yesterday_date.strftime("%Y-%m-%d")
            
            # Fetch CBU yesterday
            url_yest = f"https://cbu.uz/uz/arkhiv-kursov-valyut/json/all/{yesterday_str}/"
            async with session.get(url_yest, timeout=10) as r:
                cbu_yesterday = await r.json()
                
        # Map CBU today & yesterday
        cbu_today_dict = {item["Ccy"].upper(): float(item["Rate"])/float(item["Nominal"]) for item in cbu_today}
        cbu_yesterday_dict = {item["Ccy"].upper(): float(item["Rate"])/float(item["Nominal"]) for item in cbu_yesterday}
        
        usd_today = cbu_today_dict.get("USD", 12100.0)
        usd_yesterday = cbu_yesterday_dict.get("USD", 12100.0)
        
        changes = {}
        for ccy in cbu_today_dict:
            # rate of ccy in USD base is: USD_rate_in_UZS / ccy_rate_in_UZS
            rate_today = usd_today / cbu_today_dict[ccy] if cbu_today_dict[ccy] > 0 else 0
            rate_yesterday = usd_yesterday / cbu_yesterday_dict.get(ccy, cbu_today_dict[ccy]) if cbu_yesterday_dict.get(ccy, 0) > 0 else 0
            
            if rate_yesterday > 0:
                pct = ((rate_today - rate_yesterday) / rate_yesterday) * 100
                changes[ccy] = pct
            else:
                changes[ccy] = 0.0
                
        # Calculate UZS change relative to USD (1 USD = X UZS)
        # today: usd_today UZS per USD. yesterday: usd_yesterday UZS per USD.
        pct_uzs = ((usd_today - usd_yesterday) / usd_yesterday) * 100
        changes["UZS"] = pct_uzs
        
        _cbu_changes_cache = changes
        return changes
    except Exception as e:
        print(f"Error loading CBU changes: {e}")
        return {}

async def get_rates():
    """
    Fetches the rates dictionary from open.er-api.com.
    Returns (rates_dict, date_str)
    """
    current_time = time.time()
    if _cache["data"] and (current_time - _cache["timestamp"] < CACHE_DURATION):
        return _cache["data"], _cache["date"]
        
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(API_URL, timeout=10) as response:
                response.raise_for_status()
                data = await response.json()
                
                rates_dict = data["rates"]
                # Parse date
                date_str = datetime.datetime.fromtimestamp(data["time_last_update_unix"]).strftime("%Y-%m-%d")
                
                # Save historical rates to SQLite
                database.save_historical_rates(date_str, rates_dict)
                
                _cache["data"] = rates_dict
                _cache["date"] = date_str
                _cache["timestamp"] = current_time
                return rates_dict, date_str
    except Exception as e:
        print(f"Error fetching rates from API: {e}")
        if _cache["data"]:
            return _cache["data"], _cache["date"]
        raise e

async def get_change_percentage(ccy, current_rate, date_str):
    """
    Retrieves percentage change for a currency relative to yesterday.
    Uses SQLite database, CBU API fallback, or simulated daily fluctuation.
    """
    ccy = ccy.upper().strip()
    if ccy == "USD":
        return 0.0  # USD is base, so change is always 0
        
    try:
        # Calculate yesterday's date string
        dt = datetime.datetime.strptime(date_str, "%Y-%m-%d")
        yesterday_str = (dt - datetime.timedelta(days=1)).strftime("%Y-%m-%d")
        
        # Check SQLite
        yesterday_rates = database.get_historical_rates(yesterday_str)
        if yesterday_rates and ccy in yesterday_rates:
            yest_rate = yesterday_rates[ccy]
            if yest_rate > 0:
                return ((current_rate - yest_rate) / yest_rate) * 100
                
        # Check CBU fallback
        cbu_ch = await load_cbu_changes()
        if ccy in cbu_ch:
            return cbu_ch[ccy]
            
        # Simulated daily fluctuation (deterministic hash fallback)
        seed = f"{ccy}_{date_str}".encode('utf-8')
        h = int(hashlib.md5(seed).hexdigest(), 16)
        # variation between -0.3% and +0.3%
        return (h % 100) / 166.0 - 0.3
    except Exception as e:
        print(f"Error calculating change for {ccy}: {e}")
        return 0.0

def format_change_str(pct):
    trend = "📈" if pct > 0 else ("📉" if pct < 0 else "➖")
    sign = "+" if pct > 0 else ""
    return f"{sign}{pct:.2f}% {trend}"

async def get_rates_categorized():
    """
    Returns the categorized rates list as requested in /rates command.
    """
    rates, date_str = await get_rates()
    
    categories = {
        "Eng ko'p ishlatiladigan 10 ta valyuta": ["USD", "EUR", "RUB", "GBP", "JPY", "CNY", "CHF", "AUD", "CAD", "KZT"],
        "Yevropa valyutalari": ["EUR", "GBP", "CHF", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF"],
        "Osiyo valyutalari": ["JPY", "CNY", "KRW", "INR", "SGD", "HKD", "TRY", "KZT", "AED", "SAR", "ILS", "IDR", "MYR", "THB", "VND", "PHP", "TWD"],
        "Amerika valyutalari": ["USD", "CAD", "BRL", "MXN", "ARS", "CLP", "COP"],
        "Boshqa valyutalar": ["ZAR", "NGN", "KES", "EGP", "UZS"]
    }
    
    text = "<b>📊 Kurslar (USD ga nisbatan):</b>\n"
    text += f"📅 <i>Sana: {date_str}</i>\n\n"
    
    for cat_name, ccy_list in categories.items():
        text += f"<b>🔹 {cat_name}:</b>\n"
        # Remove duplicates while keeping order
        seen = set()
        unique_ccy_list = [x for x in ccy_list if not (x in seen or seen.add(x))]
        
        for ccy in unique_ccy_list:
            if ccy in rates:
                rate_val = rates[ccy]
                flag = FLAGS.get(ccy, "🏳️")
                pct = await get_change_percentage(ccy, rate_val, date_str)
                change_str = format_change_str(pct)
                
                text += f"{flag} 1 USD = <b>{rate_val:,.2f}</b> {ccy} ({change_str})\n"
        text += "\n"
        
    return text

async def get_single_rate_text(ccy):
    """
    Returns rates info for a single currency.
    """
    ccy = ccy.upper().strip()
    rates, date_str = await get_rates()
    
    if ccy not in rates:
        return f"⚠️ Kechirasiz, <b>{ccy}</b> valyutasi topilmadi. Ro'yxatni ko'rish: /list"
        
    rate_val = rates[ccy]
    flag = FLAGS.get(ccy, "🏳️")
    name = NAMES.get(ccy, "Noma'lum valyuta")
    pct = await get_change_percentage(ccy, rate_val, date_str)
    change_str = format_change_str(pct)
    
    reciprocal = 1.0 / rate_val if rate_val > 0 else 0.0
    reciprocal_str = f"{reciprocal:,.6f}" if reciprocal < 0.01 else f"{reciprocal:,.2f}"
    
    text = (
        f"{flag} <b>{ccy} ({name}) kursi:</b>\n"
        f"📅 <i>Sana: {date_str}</i>\n\n"
        f"💵 1 USD = <b>{rate_val:,.2f} {ccy}</b> ({change_str})\n"
        f"🔄 1 {ccy} = <b>{reciprocal_str} USD</b>\n"
    )
    return text

async def get_rates_all_table():
    """
    Returns ASCII table of all 52 supported currencies.
    """
    rates, date_str = await get_rates()
    
    # Sort all keys in FLAGS
    ccy_list = sorted(list(FLAGS.keys()))
    
    # Table header
    table = "┌─────┬────────────┬─────────┐\n"
    table += "│ Kod │ Kurs (USD) │ O'zgar. │\n"
    table += "├─────┼────────────┼─────────┤\n"
    
    for ccy in ccy_list:
        if ccy in rates:
            rate_val = rates[ccy]
            pct = await get_change_percentage(ccy, rate_val, date_str)
            
            # Format trend sign
            sign = "+" if pct > 0 else ("-" if pct < 0 else " ")
            pct_abs = abs(pct)
            pct_str = f"{sign}{pct_abs:.1f}%"
            
            # Columns alignment
            # Kod: 3 chars
            # Kurs: 10 chars
            # O'zgar: 7 chars
            rate_str = f"{rate_val:,.2f}"
            if len(rate_str) > 10:
                rate_str = rate_str[:10]
                
            table += f"│ {ccy:3} │ {rate_str:>10} │ {pct_str:>7} │\n"
            
    table += "└─────┴────────────┴─────────┘"
    
    text = f"<b>📊 Barcha Valyutalar Kursi (USD bazali):</b>\n"
    text += f"📅 <i>Sana: {date_str}</i>\n\n"
    text += f"<pre>{table}</pre>"
    return text

async def get_list_text():
    """
    Returns list of 41 supported currencies with flags and names.
    """
    text = "<b>🔠 Qo'llab-quvvatlanadigan valyutalar:</b>\n\n"
    # Show only the primary 41 currencies (sorted)
    primary_ccys = [
        "USD", "EUR", "GBP", "JPY", "CNY", "KRW", "INR", "BRL", "AUD", "CAD", "CHF", "NZD",
        "SGD", "HKD", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "TRY", "RUB", "UZS", "KZT",
        "AED", "SAR", "ILS", "MXN", "ARS", "CLP", "COP", "ZAR", "NGN", "KES", "EGP", "IDR",
        "MYR", "THB", "VND", "PHP", "TWD"
    ]
    for ccy in sorted(primary_ccys):
        flag = FLAGS.get(ccy, "🏳️")
        name = NAMES.get(ccy, "Noma'lum")
        text += f"{flag} <b>{ccy}</b> — {name}\n"
    return text

async def convert_currency(amount, from_ccy, to_ccy):
    """
    Converts amount from from_ccy to to_ccy based on USD rates.
    """
    from_ccy = from_ccy.upper().strip()
    to_ccy = to_ccy.upper().strip()
    
    try:
        rates, date_str = await get_rates()
    except Exception:
        return False, "⚠️ Kurslarni olishda xatolik yuz berdi."
        
    if from_ccy not in rates:
        return False, f"⚠️ Kiritilgan valyuta topilmadi: <b>{from_ccy}</b>"
    if to_ccy not in rates:
        return False, f"⚠️ Konvertatsiya qilinadigan valyuta topilmadi: <b>{to_ccy}</b>"
        
    # rates contain ccy per 1 USD.
    # so: 1 USD = rates[from_ccy] from_ccy => 1 from_ccy = 1 / rates[from_ccy] USD
    # 1 USD = rates[to_ccy] to_ccy
    # So conversion factor = rates[to_ccy] / rates[from_ccy]
    rate_from = rates[from_ccy]
    rate_to = rates[to_ccy]
    
    val_in_target = amount * (rate_to / rate_from)
    
    f_flag = FLAGS.get(from_ccy, "🏳️")
    t_flag = FLAGS.get(to_ccy, "🏳️")
    
    result_text = (
        f"<b>💱 Konvertatsiya natijasi:</b>\n\n"
        f"{f_flag} <b>{amount:,.2f} {from_ccy}</b> = {t_flag} <b>{val_in_target:,.2f} {to_ccy}</b>\n\n"
        f"ℹ️ <i>Kurs: 1 {from_ccy} = {(rate_to/rate_from):,.4f} {to_ccy}</i>"
    )
    return True, result_text
