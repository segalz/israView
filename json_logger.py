import json
import os

LOG_FILE = 'funds_log.json'

def update_json_log(date_str, fund_id, name, price, details=None):
    # טעינת נתונים קיימים אם הקובץ קיים
    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if content:
                    data = json.loads(content)
                else:
                    data = {}
        except Exception as e:
            print(f"Error reading log file: {e}")
            data = {}
    else:
        data = {}

    # יצירת אובייקט הקרן אם לא קיים
    if fund_id not in data:
        data[fund_id] = {
            "name": name,
            "history": {}
        }

    # תמיד לעדכן את השם (אם לא Unknown)
    if name and name != 'Unknown':
        data[fund_id]["name"] = name

    # וידוא שהמבנה תקין (אם קיים אבל אין history)
    if "history" not in data[fund_id]:
        data[fund_id]["history"] = {}

    # עדכון המחיר בהיסטוריה
    data[fund_id]["history"][date_str] = price

    # Update details if provided
    if details:
        data[fund_id]["details"] = details

    # עדכון זמן ריצה אחרון (תאריך ושעה מלאים)
    from datetime import datetime
    data["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # שמירת הקובץ
    try:
        with open(LOG_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        print(f"Updated JSON log for {fund_id}")
    except Exception as e:
        print(f"Error writing to log file: {e}")

def update_last_run_time():
    """Update only the last_updated timestamp"""
    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                data = json.loads(content) if content else {}
        except Exception:
            data = {}
    else:
        data = {}

    from datetime import datetime
    data["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    try:
        with open(LOG_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        print("Updated global timestamp")
    except Exception as e:
        print(f"Error updating timestamp: {e}")

def update_bulk_history(fund_id, history_data):
    """
    Update multiple history entries for a fund.
    history_data: dict of {date_str: price}
    """
    if not history_data:
        return

    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                data = json.loads(content) if content else {}
        except Exception:
            data = {}
    else:
        data = {}

    # Ensure fund exists
    if fund_id not in data:
        data[fund_id] = {"name": "Unknown", "history": {}}
    
    if "history" not in data[fund_id]:
        data[fund_id]["history"] = {}
        
    # Merge history
    for date_str, price in history_data.items():
        data[fund_id]["history"][date_str] = price
        
    # Update timestamp
    from datetime import datetime
    data["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    try:
        with open(LOG_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
        print(f"Updated bulk history for {fund_id} ({len(history_data)} records)")
    except Exception as e:
        print(f"Error writing to log file: {e}")
