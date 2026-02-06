import sqlite3
import json
import os
import time
from datetime import datetime
from maya_details_scraper import create_driver, scrape_fund_details

# Configuration
DB_FILE = 'portfolio_history.db'
JSON_FILE = 'funds_log.json'
FUND_IDS = ["5141759", "5131453", "5141189", "5139720", "5121983", "5137203", "5141403", "5141858"]

def init_stats_db():
    """Create the fund_stats table if it doesn't exist."""
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS fund_stats (
            fund_id TEXT,
            date TEXT,
            yield_1day REAL,
            yield_month REAL,
            yield_year REAL,
            yield_12m REAL,
            std_dev REAL,
            PRIMARY KEY (fund_id, date)
        )
    ''')
    conn.commit()
    conn.close()

def update_json_details(fund_id, stats):
    """Update the details section in funds_log.json for a specific fund."""
    if not os.path.exists(JSON_FILE):
        print(f"Error: {JSON_FILE} not found.")
        return

    try:
        with open(JSON_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        if fund_id not in data:
            data[fund_id] = {"name": fund_id, "history": {}}
            
        # Update details
        data[fund_id]["details"] = stats
        
        # Update last_updated timestamp for the file
        data["last_updated"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        with open(JSON_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
            
        print(f"Updated JSON details for {fund_id}")
        
    except Exception as e:
        print(f"Error updating JSON for {fund_id}: {e}")

def save_stats_to_db(fund_id, stats):
    """Save the scraped stats to the database with today's date."""
    today = datetime.now().strftime('%Y-%m-%d')
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    try:
        cursor.execute('''
            INSERT OR REPLACE INTO fund_stats 
            (fund_id, date, yield_1day, yield_month, yield_year, yield_12m, std_dev)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (
            fund_id, 
            today, 
            stats['yield_1day'], 
            stats['yield_month'], 
            stats['yield_year'], 
            stats['yield_12m'], 
            stats['std_dev']
        ))
        conn.commit()
        print(f"Saved stats to DB for {fund_id}")
    except Exception as e:
        print(f"Error saving to DB for {fund_id}: {e}")
    finally:
        conn.close()

def main():
    print("--- Starting Daily Stats Update ---")
    init_stats_db()
    
    driver = create_driver()
    
    try:
        for fid in FUND_IDS:
            print(f"Processing {fid}...")
            stats = scrape_fund_details(driver, fid)
            
            # Save to DB
            save_stats_to_db(fid, stats)
            
            # Update JSON
            update_json_details(fid, stats)
            
            # Validates that we are not spamming the site
            time.sleep(2)
            
    finally:
        driver.quit()
        
    print("--- Update Complete ---")

if __name__ == "__main__":
    main()
