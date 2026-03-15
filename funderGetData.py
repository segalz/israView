"""
Fund data updater - uses pymaya API (no Selenium needed).
Fetches current price, details, and historical data from TASE Maya API.
"""
import sqlite3
from datetime import datetime, timedelta
import time
import argparse
import json

from pymaya.maya import Maya
from pymaya.maya_funds import MayaFunds
from pymaya.maya_security import MayaSecurity
from json_logger import update_json_log, update_bulk_history

# TASE search entities cache for resolving names and types
_entities_cache = None

def get_tase_entities():
    """Fetch all entities from TASE API (cached)"""
    global _entities_cache
    if _entities_cache is None:
        import requests
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Referer': 'https://www.tase.co.il/',
            'X-Maya-With': 'allow',
            'Accept': 'application/json'
        }
        resp = requests.get('https://api.tase.co.il/api/content/searchentities?lang=0', headers=headers, timeout=15)
        resp.raise_for_status()
        _entities_cache = {str(e['Id']): e for e in resp.json()}
        print(f"Loaded {len(_entities_cache)} entities from TASE")
    return _entities_cache


def get_fund_type(fund_id):
    """Determine if fund is a mutual fund (Type 4) or ETF/security (Type 1)"""
    entities = get_tase_entities()
    entity = entities.get(str(fund_id))
    if entity:
        return entity.get('Type', None), entity.get('Name', 'Unknown')
    return None, 'Unknown'


def get_active_funds():
    conn = sqlite3.connect('portfolio_history.db')
    cursor = conn.cursor()
    cursor.execute("SELECT fund_id FROM funds_config WHERE is_active=1")
    rows = cursor.fetchall()
    conn.close()
    return [r[0] for r in rows]


def get_fund_data_via_api(fund_id):
    """
    Fetch current price and details using pymaya API.
    Returns: (name, price, update_date, details_dict, history_dict)
    """
    fund_type, tase_name = get_fund_type(fund_id)

    m = Maya()
    name = tase_name
    price = None
    update_date = None
    details = {}
    history_dict = {}

    try:
        # Get details (works for both funds and securities/ETFs)
        raw_details = m.get_details(fund_id)

        if fund_type == 4:
            # Mutual Fund
            price = raw_details.get('PurchasePrice') or raw_details.get('SellPrice')

            # Extract details for display - unified field names
            details = {
                "daily_change": raw_details.get('DayYield', 0.0),
                "yield_month": raw_details.get('MonthYield', 0.0),
                "yield_year": raw_details.get('YearYield', 0.0),
                "yield_12m": raw_details.get('Last12MonthYield'),
                "std_dev": raw_details.get('StandardDeviation'),
                "manage_fee": raw_details.get('ManagementFee') or raw_details.get('ManagmentFee', 0.0),
                "trustee_fee": raw_details.get('TrusteeFee', 0.0),
                "asset_value": raw_details.get('AssetValue', 0),
                "dist_comm": raw_details.get('ClassificationDesc', '-'),
                "load_fee": raw_details.get('MachamTotal', 0.0),
                "fund_type": "mutual_fund",
            }

            # Get date from last update
            asset_date = raw_details.get('AssetAsOfDate', '')
            if asset_date:
                update_date = asset_date.split('T')[0]

        else:
            # ETF / Security
            price = raw_details.get('BaseRate') or raw_details.get('CloseRate')

            details = {
                "daily_change": raw_details.get('Change', 0.0),
                "yield_month": raw_details.get('MonthYield', 0.0),
                "yield_year": raw_details.get('AnnualYield', 0.0),
                "yield_12m": raw_details.get('AnnualYield', 0.0),
                "std_dev": None,
                "market_value": raw_details.get('MarketValue', 0),
                "symbol": raw_details.get('Symbol', ''),
                "fund_type": "etf",
            }

            eod_date = raw_details.get('EODTradeDate', '')
            if eod_date:
                # Format: "13/03/2026" -> "2026-03-13"
                try:
                    dt = datetime.strptime(eod_date, '%d/%m/%Y')
                    update_date = dt.strftime('%Y-%m-%d')
                except:
                    update_date = eod_date

        if not update_date:
            update_date = datetime.now().strftime('%Y-%m-%d')

        print(f"API Details for {fund_id}: name={name}, price={price}, date={update_date}")

    except Exception as e:
        print(f"Error fetching details for {fund_id}: {e}")

    # Fetch price history (last 365 days)
    try:
        from_date = datetime.now() - timedelta(days=365)
        to_date = datetime.now()

        if fund_type == 4:
            # Mutual fund history
            mf = MayaFunds()
            all_records = []
            for page in range(1, 20):  # Max 20 pages
                try:
                    chunk = mf.get_price_history_chunk(fund_id, from_date, to_date, page=page)
                    table = chunk.get('Table', [])
                    if not table:
                        break
                    all_records.extend(table)
                    if len(table) < 10:  # Likely last page
                        break
                except Exception:
                    break

            for rec in all_records:
                trade_date = rec.get('TradeDate', '')
                rec_price = rec.get('PurchasePrice') or rec.get('SellPrice')
                if trade_date and rec_price:
                    date_str = trade_date.split('T')[0]
                    history_dict[date_str] = rec_price

        else:
            # ETF / Security history
            ms = MayaSecurity()
            all_records = []
            for page in range(1, 20):
                try:
                    chunk = ms.get_price_history_chunk(fund_id, from_date, to_date, page=page)
                    items = chunk.get('Items', [])
                    if not items:
                        break
                    all_records.extend(items)
                    if len(items) < 10:
                        break
                except Exception:
                    break

            for rec in all_records:
                trade_date = rec.get('TradeDate', '')
                rec_price = rec.get('CloseRate') or rec.get('BaseRate') or rec.get('AdjustmentRate')
                if trade_date and rec_price:
                    # Format: "13/03/2026" -> "2026-03-13"
                    try:
                        dt = datetime.strptime(trade_date, '%d/%m/%Y')
                        date_str = dt.strftime('%Y-%m-%d')
                    except:
                        date_str = trade_date.split('T')[0] if 'T' in trade_date else trade_date
                    history_dict[date_str] = rec_price

        print(f"Fetched {len(history_dict)} historical records for {fund_id}")

    except Exception as e:
        print(f"Error fetching history for {fund_id}: {e}")

    return name, price, update_date, details, history_dict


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

    print(f"Starting update for {len(funds_to_process)} funds (via pymaya API)...")

    for fid in funds_to_process:
        print(f"\nשולף נתונים עבור {fid}...")
        name, price, update_date, details, history_dict = get_fund_data_via_api(fid)

        if price and update_date:
            print(f"תוצאה: שם={name}, מחיר={price}, תאריך={update_date}")

            # Insert current price to DB
            cursor.execute("INSERT OR REPLACE INTO prices VALUES (?, ?, ?, ?)",
                           (update_date, fid, name, price))

            # Update bulk history in JSON log
            if history_dict:
                update_bulk_history(fid, history_dict)
                print(f"Saved {len(history_dict)} historical records to JSON.")

            # Update JSON log with current price + details
            update_json_log(update_date, fid, name, price, details=details)

            # Update name in funds_config
            try:
                cursor.execute(
                    "UPDATE funds_config SET fund_name = ? WHERE fund_id = ? AND (fund_name = 'Unknown' OR fund_name IS NULL)",
                    (name, fid))
                if cursor.rowcount > 0:
                    print(f"Updated name in config for {fid}")
            except Exception as e:
                print(f"Error updating config name: {e}")

        else:
            print(f"Skipping {fid} - Missing price ({price}) or date ({update_date})")

        # Rate limiting
        if len(funds_to_process) > 1:
            time.sleep(0.5)

    conn.commit()
    conn.close()

    # Update last run timestamp
    if not specific_funds:
        from json_logger import update_last_run_time
        update_last_run_time()

    print("\n--- העדכון הסתיים בהצלחה ---")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Update fund data via TASE Maya API.')
    parser.add_argument('funds', metavar='ID', type=str, nargs='*', help='Specific fund IDs to update')
    args = parser.parse_args()

    run_update(args.funds)
