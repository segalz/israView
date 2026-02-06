import requests
from bs4 import BeautifulSoup
import sqlite3
from datetime import datetime, timedelta
import time
import argparse
import sys
from json_logger import update_json_log, update_bulk_history
try:
    from maya_details_scraper import scrape_fund_details, create_driver
except ImportError as e:
    print(f"Warning: Could not import maya_details_scraper: {e}")
    scrape_fund_details = None

try:
    from maya_scraper import scrape_fund_history
except ImportError as e:
    print(f"Warning: Could not import maya_scraper: {e}")
    scrape_fund_history = None

def get_active_funds():
    conn = sqlite3.connect('portfolio_history.db')
    cursor = conn.cursor()
    cursor.execute("SELECT fund_id FROM funds_config WHERE is_active=1")
    rows = cursor.fetchall()
    conn.close()
    return [r[0] for r in rows]

def get_fund_data(fund_id):
    url = f"https://www.funder.co.il/fund/{fund_id}"
    headers = {'User-Agent': 'Mozilla/5.0'}
    
    try:
        response = requests.get(url, headers=headers)
        response.encoding = 'utf-8'
        
        # חיפוש נתוני ה-JSON בתוך הסקריפט
        import re
        import json
        
        match = re.search(r'var fundData = ({.*?});', response.text)
        if match:
            json_str = match.group(1)
            data = json.loads(json_str)
            if data:
                fund_info = None
                if 'x' in data and isinstance(data['x'], list) and len(data['x']) > 0:
                    fund_info = data['x'][0]
                elif 'fundNum' in data: # It's flat
                    fund_info = data
                
                if fund_info:
                    name = fund_info.get('fundName', 'Unknown')
                    price = fund_info.get('buyPrice', 0)
                    last_update = fund_info.get('lastUpdate', None)
                    
                    update_date = None
                    if last_update:
                        try:
                            update_date = last_update.split('T')[0]
                        except:
                            pass
                            
                    return name, price, update_date
                
        print(f"לא נמצא מידע ב-JSON עבור {fund_id}")
        return None, None, None
    except Exception as e:
        print(f"שגיאה בשליפת נייר {fund_id}: {e}")
        return None, None, None

def init_db():
    conn = sqlite3.connect('portfolio_history.db')
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS prices 
                      (date TEXT, fund_id TEXT, fund_name TEXT, price REAL, 
                       PRIMARY KEY (date, fund_id))''')
    conn.commit()
    return conn

def run_update(specific_funds=None):
    funds_to_process = specific_funds if specific_funds else get_active_funds()
    
    conn = init_db()
    cursor = conn.cursor()
    
    print(f"Starting update for {len(funds_to_process)} funds...")
    
    for fid in funds_to_process:
        print(f"שולף נתונים עבור {fid}...")
        name, price, update_date = get_fund_data(fid)
        
        if price and update_date:
            print(f"תוצאת שליפה עבור {fid}: שם={name}, מחיר={price}, תאריך עדכון={update_date}")

            cursor.execute("INSERT OR REPLACE INTO prices VALUES (?, ?, ?, ?)", 
                           (update_date, fid, name, price))
            print(f"Successfully inserted/updated into DB: Date={update_date}, ID={fid}, Name={name}, Price={price}")
            
            # Fetch extra details and history if available (only for specific funds request)
            details = None
            if specific_funds:
                driver = None
                try:
                    # Create driver if we have either scraper
                    if scrape_fund_details or scrape_fund_history:
                        print(f"Initializing Selenium driver for Maya data...")
                        driver = create_driver()
                    
                    # 1. Scrape Details
                    if scrape_fund_details and driver:
                        try:
                            print(f"Fetching extra details for {fid} from Maya...")
                            details = scrape_fund_details(driver, fid)
                        except Exception as e:
                            print(f"Error fetching details: {e}")

                    # 2. Scrape History
                    if scrape_fund_history and driver:
                        try:
                            print(f"Fetching historical data for {fid} from Maya...")
                            history_records, _ = scrape_fund_history(driver, fid)
                            if history_records:
                                # Convert to dict {date: price}
                                history_dict = {rec['trade_date']: rec['price'] for rec in history_records}
                                update_bulk_history(fid, history_dict)
                                print(f"Saved {len(history_dict)} historical records to JSON.")
                        except Exception as e:
                            print(f"Error fetching history: {e}")
                            
                except Exception as e:
                    print(f"Error in Maya scraping flow: {e}")
                finally:
                    if driver:
                        driver.quit()

            # עדכון לוג ה-JSON (Current price + details)
            update_json_log(update_date, fid, name, price, details=details)
            
            # Update name in funds_config if it was Unknown
            try:
                cursor.execute("UPDATE funds_config SET fund_name = ? WHERE fund_id = ? AND (fund_name = 'Unknown' OR fund_name IS NULL)", (name, fid))
                if cursor.rowcount > 0:
                    print(f"Updated name in config for {fid}")
            except Exception as e:
                print(f"Error updating config name: {e}")

        else:
            print(f"Skipping DB insert for {fid} - Missing price ({price}) or date ({update_date})")
        
        # השהייה קלה כדי לא להעמיס על השרת של פאנדר (רק אם מריצים על רשימה ארוכה)
        if len(funds_to_process) > 1:
            time.sleep(1)  
    
    conn.commit()
    conn.close()
    
    # עדכון זמן ריצה אחרון בלוג JSON (רק אם הרצה מלאה)
    if not specific_funds:
        from json_logger import update_last_run_time
        update_last_run_time()
    
    print("--- העדכון הסתיים בהצלחה ---")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Update fund data.')
    parser.add_argument('funds', metavar='ID', type=str, nargs='*', help='Specific fund IDs to update')
    args = parser.parse_args()
    
    run_update(args.funds)
