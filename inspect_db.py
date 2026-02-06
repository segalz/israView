import sqlite3
import json

db_path = 'c:\\dev\\GetISRData\\portfolio_history.db'
json_path = 'c:\\dev\\GetISRData\\funds_log.json'

def inspect_db():
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()
        print("Tables:", tables)
        for table in tables:
            print(f"\nSchema for {table[0]}:")
            cursor.execute(f"PRAGMA table_info({table[0]})")
            print(cursor.fetchall())
        conn.close()
    except Exception as e:
        print(f"Error reading DB: {e}")

if __name__ == "__main__":
    inspect_db()
