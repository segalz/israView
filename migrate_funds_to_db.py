import sqlite3
import json
from datetime import datetime

db_path = 'c:\\dev\\GetISRData\\portfolio_history.db'
json_path = 'c:\\dev\\GetISRData\\funds_log.json'

def migrate():
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Create table
    print("Creating funds_config table...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS funds_config (
            fund_id TEXT PRIMARY KEY,
            fund_name TEXT,
            is_active INTEGER DEFAULT 1,
            created_at TEXT
        )
    ''')
    
    # Load JSON
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
            
        print(f"Loaded {len(data)} items from JSON.")
        
        count = 0
        for fund_id, fund_data in data.items():
            if fund_id == 'last_updated':
                continue
                
            name = fund_data.get('name', 'Unknown')
            now = datetime.now().isoformat()
            
            # Insert if not exists
            try:
                cursor.execute(
                    "INSERT OR IGNORE INTO funds_config (fund_id, fund_name, is_active, created_at) VALUES (?, ?, ?, ?)",
                    (fund_id, name, 1, now)
                )
                if cursor.rowcount > 0:
                    print(f"Migrated fund: {fund_id} - {name}")
                    count += 1
                else:
                    print(f"Fund {fund_id} already exists in DB.")
            except Exception as e:
                print(f"Error inserting {fund_id}: {e}")
                
        conn.commit()
        print(f"Migration complete. {count} funds added.")
        
    except Exception as e:
        print(f"Error reading JSON: {e}")
        
    # Verify
    cursor.execute("SELECT * FROM funds_config")
    rows = cursor.fetchall()
    print("\nCurrent Funds in DB:")
    for r in rows:
        print(r)
        
    conn.close()

if __name__ == "__main__":
    migrate()
