import sqlite3
import json
import time
import os
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.options import Options

# --- הגדרות ---
FUND_IDS = ["5141759", "5131453", "5141189", "5139720", "5121983", "5137203", "5141403", "5141858"]
DB_FILE = 'portfolio_history.db'
JSON_FILE = 'funds_log.json'

def init_db():
    """יצירת טבלה אם לא קיימת"""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fund_history (
            fund_id TEXT,
            trade_date TEXT,
            fund_name TEXT,
            price REAL,
            PRIMARY KEY (fund_id, trade_date)
        )
    ''')
    conn.commit()
    conn.close()

def load_existing_json():
    """טעינת נתונים קיימים מ-JSON"""
    if os.path.exists(JSON_FILE):
        try:
            with open(JSON_FILE, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                return json.loads(content) if content else {}
        except:
            return {}
    return {}

def save_json(data):
    """שמירת נתונים ל-JSON"""
    with open(JSON_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

def create_driver():
    """יצירת דפדפן עם הגדרות אופטימליות"""
    chrome_options = Options()
    chrome_options.add_argument("--headless")
    chrome_options.add_argument("--window-size=1920,1080")
    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=chrome_options)
    return driver

def scrape_fund_history(driver, fund_id):
    """סריקת היסטוריית קרן בודדת"""
    import re
    print(f"שולף נתונים עבור נייר {fund_id}...")
    
    # URL נכון עם /he/ בהתחלה
    url = f"https://maya.tase.co.il/he/funds/mutual-funds/{fund_id}/historical-data?period=1"
    new_records = []
    fund_name = fund_id
    
    try:
        driver.get(url)
        
        # המתנה לטעינת הדף
        time.sleep(5)
        
        # ניסיון לשלוף שם הקרן
        try:
            name_element = driver.find_element(By.CSS_SELECTOR, "h1")
            if name_element:
                fund_name = name_element.text.strip()
        except:
            pass
        
        # גלילה למטה לטעינת כל הנתונים
        driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        time.sleep(2)
        
        # איתור כל הטבלאות
        tables = driver.find_elements(By.TAG_NAME, "table")
        print(f"  נמצאו {len(tables)} טבלאות")
        
        # חיפוש הטבלה עם נתונים היסטוריים
        for table_idx, table in enumerate(tables):
            rows = table.find_elements(By.CSS_SELECTOR, "tbody tr")
            if not rows:
                continue
            
            # בדיקה אם זו טבלת נתונים היסטוריים
            first_row_text = rows[0].text if rows else ""
            has_date = bool(re.search(r'\d{2}[./]\d{2}[./]\d{4}', first_row_text))
            
            if not has_date:
                continue
                
            print(f"  טבלה {table_idx}: {len(rows)} שורות (נתונים היסטוריים)")
            
            for i, row in enumerate(rows):
                cols = row.find_elements(By.TAG_NAME, "td")
                
                # דיבוג - הצגת תוכן התאים הראשונים
                if i < 2:
                    cell_texts = [c.text.strip()[:20] for c in cols[:5]]
                    print(f"    שורה {i}: {cell_texts}")
                
                if len(cols) >= 2:
                    date_text = None
                    price_text = None
                    
                    # חיפוש תאריך ומחיר בתאים
                    for col in cols:
                        text = col.text.strip()
                        
                        # חיפוש תאריך
                        if not date_text:
                            date_match = re.search(r'(\d{2}[./]\d{2}[./]\d{4})', text)
                            if date_match:
                                date_text = date_match.group(1)
                        
                        # חיפוש מחיר (מספר עשרוני)
                        if not price_text and text:
                            clean = text.replace(',', '')
                            if re.match(r'^\d+\.?\d*$', clean):
                                price_text = clean
                    
                    # פרסור תאריך
                    if date_text and price_text:
                        try:
                            date_str = date_text.replace('.', '/')
                            date_obj = datetime.strptime(date_str, '%d/%m/%Y')
                            clean_date = date_obj.strftime('%Y-%m-%d')
                            price = float(price_text)
                            
                            new_records.append({
                                "fund_id": str(fund_id),
                                "fund_name": fund_name,
                                "trade_date": clean_date,
                                "price": price
                            })
                        except ValueError:
                            continue
            
            # מצאנו את הטבלה הנכונה, אפשר לצאת
            break
        
        if not new_records:
            print(f"  לא נמצאו נתונים - שומר screenshot")
            driver.save_screenshot(f"debug_{fund_id}.png")

    except Exception as e:
        print(f"שגיאה בסריקה עבור {fund_id}: {e}")
    
    return new_records, fund_name

def save_to_db(records):
    """שמירת רשומות לבסיס הנתונים"""
    if not records:
        return 0
    
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    inserted = 0
    
    for rec in records:
        try:
            cursor.execute(
                "INSERT OR IGNORE INTO fund_history (fund_id, trade_date, fund_name, price) VALUES (?, ?, ?, ?)", 
                (rec['fund_id'], rec['trade_date'], rec['fund_name'], rec['price'])
            )
            if cursor.rowcount > 0:
                inserted += 1
        except Exception as e:
            print(f"שגיאה בהכנסה ל-DB: {e}")
    
    conn.commit()
    conn.close()
    return inserted

def update_json(records):
    """
    עדכון קובץ JSON - מבנה חדש:
    {
        "last_updated": "...",
        "fund_id": {
            "name": "שם הקרן",
            "history": {
                "YYYY-MM-DD": price,
                ...
            }
        }
    }
    """
    if not records:
        return
    
    data = load_existing_json()
    
    # עדכון זמן הרצה אחרון
    data["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    for rec in records:
        fund_id = rec['fund_id']
        date_key = rec['trade_date']
        
        # יצירת אובייקט הקרן אם לא קיים
        if fund_id not in data:
            data[fund_id] = {
                "name": rec['fund_name'],
                "history": {}
            }
        
        # עדכון שם הקרן (אם השתנה)
        if rec['fund_name'] and rec['fund_name'] != fund_id:
            data[fund_id]["name"] = rec['fund_name']
        
        # וידוא שיש history
        if "history" not in data[fund_id]:
            data[fund_id]["history"] = {}
        
        # הוספת/עדכון מחיר לתאריך (לא מוחק תאריכים קיימים!)
        data[fund_id]["history"][date_key] = rec['price']
    
    save_json(data)

def main():
    print("=" * 50)
    print("מתחיל סריקת נתונים היסטוריים מ-Maya TASE")
    print("=" * 50)
    
    init_db()
    
    # יצירת דפדפן פעם אחת לכל הסריקות (אופטימיזציה)
    driver = create_driver()
    
    all_records = []
    
    try:
        for fid in FUND_IDS:
            records, name = scrape_fund_history(driver, fid)
            all_records.extend(records)
            print(f"נשלפו {len(records)} רשומות עבור {name or fid}")
            
            # המתנה קצרה בין ניירות
            time.sleep(2)
    
    finally:
        driver.quit()
    
    # שמירה לבסיס נתונים
    inserted = save_to_db(all_records)
    print(f"\nנשמרו {inserted} רשומות חדשות לבסיס הנתונים")
    
    # עדכון JSON
    update_json(all_records)
    print(f"עודכן קובץ JSON עם {len(all_records)} רשומות")
    
    print("\n" + "=" * 50)
    print("הסריקה הסתיימה בהצלחה!")
    print("=" * 50)

if __name__ == "__main__":
    main()
