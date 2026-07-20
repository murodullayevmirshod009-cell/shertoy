import sqlite3
import json

DB_FILE = "bot_data.db"

def get_connection():
    return sqlite3.connect(DB_FILE, check_same_thread=False)

def init_db():
    conn = get_connection()
    cursor = conn.cursor()
    
    # Create alerts table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS alerts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        ccy_code TEXT NOT NULL,
        target_value REAL NOT NULL,
        condition TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # Create user settings table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS user_settings (
        user_id INTEGER PRIMARY KEY,
        base_ccy TEXT DEFAULT 'UZS',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    # Create rates history table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS rates_history (
        date TEXT PRIMARY KEY,
        rates_json TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)
    
    conn.commit()
    conn.close()

def save_historical_rates(date_str, rates_dict):
    """
    Saves a JSON serialized dictionary of rates for a specific date.
    date_str format: YYYY-MM-DD
    """
    conn = get_connection()
    cursor = conn.cursor()
    rates_json = json.dumps(rates_dict)
    
    cursor.execute(
        "INSERT INTO rates_history (date, rates_json) VALUES (?, ?) ON CONFLICT(date) DO UPDATE SET rates_json = EXCLUDED.rates_json",
        (date_str, rates_json)
    )
    conn.commit()
    conn.close()

def get_historical_rates(date_str):
    """
    Gets the rates dictionary for a specific date.
    Returns dict or None.
    """
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT rates_json FROM rates_history WHERE date = ?", (date_str,))
    row = cursor.fetchone()
    
    conn.close()
    if row:
        try:
            return json.loads(row[0])
        except Exception:
            return None
    return None

def add_alert(user_id, ccy_code, target_value, condition):
    ccy_code = ccy_code.upper().strip()
    condition = condition.lower().strip()
    if condition not in ["above", "below"]:
        return False, "Noto'g'ri shart. Faqat 'above' yoki 'below' bo'lishi mumkin."
        
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("SELECT COUNT(*) FROM alerts WHERE user_id = ?", (user_id,))
    count = cursor.fetchone()[0]
    
    if count >= 5:
        conn.close()
        return False, "Siz maksimal miqdordagi (5 ta) ogohlantirishni o'rnatgansiz. Yangisini qo'shish uchun eskisini o'chiring."
        
    cursor.execute(
        "INSERT INTO alerts (user_id, ccy_code, target_value, condition) VALUES (?, ?, ?, ?)",
        (user_id, ccy_code, target_value, condition)
    )
    conn.commit()
    conn.close()
    return True, "Ogohlantirish muvaffaqiyatli qo'shildi!"

def get_alerts(user_id):
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, ccy_code, target_value, condition, created_at FROM alerts WHERE user_id = ? ORDER BY id ASC", (user_id,))
    rows = cursor.fetchall()
    
    alerts = []
    for row in rows:
        alerts.append({
            "id": row["id"],
            "ccy_code": row["ccy_code"],
            "target_value": row["target_value"],
            "condition": row["condition"],
            "created_at": row["created_at"]
        })
        
    conn.close()
    return alerts

def get_all_alerts():
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, user_id, ccy_code, target_value, condition FROM alerts")
    rows = cursor.fetchall()
    
    alerts = []
    for row in rows:
        alerts.append({
            "id": row["id"],
            "user_id": row["user_id"],
            "ccy_code": row["ccy_code"],
            "target_value": row["target_value"],
            "condition": row["condition"]
        })
        
    conn.close()
    return alerts

def delete_alert(alert_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
    conn.commit()
    conn.close()

def delete_alert_by_index(user_id, index_1based):
    alerts = get_alerts(user_id)
    if index_1based < 1 or index_1based > len(alerts):
        return False, f"Xato: 1 dan {len(alerts)} gacha raqam kiriting."
        
    target_alert = alerts[index_1based - 1]
    delete_alert(target_alert["id"])
    return True, f"Ogohlantirish #{index_1based} ({target_alert['ccy_code']} - {target_alert['target_value']}) o'chirildi."

def delete_all_alerts(user_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM alerts WHERE user_id = ?", (user_id,))
    count = cursor.fetchone()[0]
    cursor.execute("DELETE FROM alerts WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()
    return count

def set_base_ccy(user_id, base_ccy):
    base_ccy = base_ccy.upper().strip()
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO user_settings (user_id, base_ccy) VALUES (?, ?) ON CONFLICT(user_id) DO UPDATE SET base_ccy = EXCLUDED.base_ccy",
        (user_id, base_ccy)
    )
    conn.commit()
    conn.close()

def get_base_ccy(user_id):
    conn = get_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT base_ccy FROM user_settings WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    conn.close()
    if row:
        return row[0]
    return "UZS"

init_db()
