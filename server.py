import http.server
import socketserver
import subprocess
import urllib.parse
import json
import os
import sqlite3
import sys
import requests
import threading
from datetime import datetime

INTRADAY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'intraday_data.json')

# --- Intraday data collector (server-side persistence) ---
_intraday_data = {}  # { fund_id: [ { "t": epoch_ms, "p": price }, ... ] }
_intraday_lock = threading.Lock()

def load_intraday_data():
    """Load intraday data from disk (survives restarts)"""
    global _intraday_data
    if os.path.exists(INTRADAY_FILE):
        try:
            with open(INTRADAY_FILE, 'r') as f:
                saved = json.load(f)
            # Only keep today's data
            today = datetime.now().strftime('%Y-%m-%d')
            if saved.get('_date') == today:
                _intraday_data = {k: v for k, v in saved.items() if k != '_date'}
                total = sum(len(v) for v in _intraday_data.values())
                print(f"Loaded {total} intraday points from disk")
            else:
                print("Intraday file is from a different day, starting fresh")
                _intraday_data = {}
        except Exception as e:
            print(f"Error loading intraday data: {e}")
            _intraday_data = {}

def save_intraday_data():
    """Persist intraday data to disk"""
    with _intraday_lock:
        try:
            data_to_save = dict(_intraday_data)
            data_to_save['_date'] = datetime.now().strftime('%Y-%m-%d')
            with open(INTRADAY_FILE, 'w') as f:
                json.dump(data_to_save, f)
        except Exception as e:
            print(f"Error saving intraday data: {e}")

def record_intraday_point(fund_id, price):
    """Add a price point to intraday data"""
    with _intraday_lock:
        if fund_id not in _intraday_data:
            _intraday_data[fund_id] = []
        points = _intraday_data[fund_id]
        now = int(datetime.now().timestamp() * 1000)
        # Avoid duplicates within 10 seconds
        if not points or (now - points[-1]['t']) > 10000:
            points.append({'t': now, 'p': price})

# TASE API cache (loaded once on first search)
_tase_entities_cache = None  # Combined Hebrew + English entities

def get_tase_entities():
    """Fetch and cache all entities from TASE API (Hebrew + English names)"""
    global _tase_entities_cache
    if _tase_entities_cache is None:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Referer': 'https://www.tase.co.il/',
            'X-Maya-With': 'allow',
            'Accept': 'application/json'
        }
        # Fetch Hebrew names (lang=2) and English names (lang=0)
        resp_he = requests.get('https://api.tase.co.il/api/content/searchentities?lang=2', headers=headers, timeout=15)
        resp_he.raise_for_status()
        entities_he = resp_he.json()

        resp_en = requests.get('https://api.tase.co.il/api/content/searchentities?lang=0', headers=headers, timeout=15)
        resp_en.raise_for_status()
        entities_en = resp_en.json()

        # Build English name lookup by (Id, SubType)
        en_lookup = {}
        for e in entities_en:
            key = (str(e.get('Id', '')), str(e.get('SubType', '')))
            en_lookup[key] = e.get('Name', '')

        # Merge: use Hebrew as primary, add English name as extra field
        for e in entities_he:
            key = (str(e.get('Id', '')), str(e.get('SubType', '')))
            e['NameEn'] = en_lookup.get(key, '')

        _tase_entities_cache = entities_he
        print(f"Loaded {len(_tase_entities_cache)} entities from TASE API (Hebrew + English)")
    return _tase_entities_cache

PORT = 8000
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'portfolio_history.db')

class MyRequestHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        # Handle API request to run scraper
        if self.path.startswith('/run_scraper'):
            self.handle_scraper_request()
        elif self.path.startswith('/api/tase/search'):
            self.handle_tase_search()
        elif self.path.startswith('/api/fund/assets'):
            self.handle_fund_assets()
        elif self.path.startswith('/api/live-prices'):
            self.handle_live_prices()
        elif self.path.startswith('/api/intraday'):
            self.handle_intraday_data()
        elif self.path.startswith('/api/watchlists'):
            self.handle_watchlists_get()
        elif self.path.startswith('/api/funds'):
            self.handle_get_funds()
        elif self.path == '/' or self.path == '':
            # Redirect root to funds_chart.html
            self.send_response(302)
            self.send_header('Location', '/funds_chart.html')
            self.end_headers()
        else:
            # Default behavior: serve files
            super().do_GET()

    def do_POST(self):
        if self.path.startswith('/api/funds/add'):
            self.handle_add_fund()
        elif self.path.startswith('/api/funds/toggle'):
            self.handle_toggle_fund()
        elif self.path.startswith('/api/funds/update_data'):
            self.handle_update_fund_data()
        elif self.path.startswith('/api/watchlists/create'):
            self.handle_watchlist_create()
        elif self.path.startswith('/api/watchlists/rename'):
            self.handle_watchlist_rename()
        elif self.path.startswith('/api/watchlists/delete'):
            self.handle_watchlist_delete()
        elif self.path.startswith('/api/watchlists/add_fund'):
            self.handle_watchlist_add_fund()
        elif self.path.startswith('/api/watchlists/remove_fund'):
            self.handle_watchlist_remove_fund()
        else:
            self.send_error(404, "Not Found")

    def handle_scraper_request(self):
        parsed_path = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed_path.query)
        
        fund_id = params.get('fund_id', [None])[0]
        page = params.get('page', ['1'])[0]
        
        if fund_id:
            print(f"Server: Received request to scrape Fund {fund_id}, Page {page}")
            
            # Run the scraper in a subprocess
            try:
                # Using python executable to run the script
                cmd = ["python", "maya_assets_scraper.py", fund_id, "--page", page]
                subprocess.Popen(cmd) 
                
                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "started", "message": f"Scraper started for {fund_id} page {page}"}).encode())
            except Exception as e:
                self.send_response(500)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"status": "error", "error": str(e)}).encode())
        else:
            self.send_response(400)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "error", "message": "Missing fund_id"}).encode())

    def handle_tase_search(self):
        """Search for a fund by ID in TASE data"""
        parsed_path = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed_path.query)
        query = params.get('q', [''])[0].strip()

        if not query:
            self.send_response(400)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Missing query parameter 'q'"}).encode())
            return

        try:
            entities = get_tase_entities()

            # Search by ID (exact match) or by name (case-insensitive partial match in Hebrew and English)
            query_lower = query.lower()
            results = []
            seen_ids = set()  # Avoid duplicates (same entity appears multiple times for different SubTypes)
            for e in entities:
                eid = str(e.get('Id', ''))
                name_he = e.get('Name', '')
                name_en = e.get('NameEn', '')
                symbol = e.get('Smb', '') or ''
                # Match by exact ID, or partial name/symbol match (case-insensitive, both languages)
                if eid == query or query_lower in name_he.lower() or query_lower in name_en.lower() or query_lower in symbol.lower():
                    # Use a unique key to avoid duplicates
                    if eid not in seen_ids:
                        seen_ids.add(eid)
                        display_name = name_he if name_he else name_en
                        results.append({
                            "id": eid,
                            "name": display_name,
                            "name_en": name_en,
                            "symbol": symbol,
                            "type": e.get('SubTypeDesc', ''),
                            "isin": e.get('ISIN', ''),
                            "tase_url": f"https://market.tase.co.il/he/market_data/etf/{eid}/major_data"
                        })

            # Limit results
            results = results[:30]

            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(results, ensure_ascii=False).encode())

        except Exception as e:
            print(f"TASE search error: {e}")
            self.send_response(500)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def run_scraper_process(self, fund_id=None, background=False):
        """
        Helper to run funderGetData.py.
        fund_id: Specific ID or None for all active funds.
        background: If True, use Popen (fire and forget). If False, use run (wait).
        """
        try:
            cmd = [sys.executable, "funderGetData.py"]
            if fund_id:
                cmd.append(fund_id)
            
            print(f"Server: Running scraper {'(Background)' if background else ''} Cmd: {cmd}")

            if background:
                subprocess.Popen(cmd)
                return True, "Started in background"
            else:
                # Use binary capture to avoid unicode issues on windows
                result = subprocess.run(cmd, check=True, timeout=300, capture_output=True) # Increased timeout for bulk
                output = result.stdout.decode('utf-8', errors='replace')
                return True, output
        except subprocess.TimeoutExpired:
            return False, "Timeout expired"
        except subprocess.CalledProcessError as e:
            err_out = e.stderr.decode('utf-8', errors='replace') if e.stderr else str(e)
            return False, f"Process failed: {err_out}"
        except Exception as e:
            return False, str(e)

    def handle_update_fund_data(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        data = json.loads(post_data)
        
        fund_id = data.get('id')
        update_all = data.get('update_all', False)
        
        if not fund_id and not update_all:
             # If neither ID nor update_all is present, error
             self.send_response(400)
             self.end_headers()
             return

        print(f"Server: Requesting data update for {'ALL' if update_all else fund_id}")
        
        # We assume explicit update request should be blocking (wait for result)
        success, output = self.run_scraper_process(fund_id if not update_all else None, background=False)

        if success:
            print(f"Update output: {output}")
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "message": "Data updated", "output": output}).encode())
        else:
            print(f"Error running update: {output}")
            self.send_response(500)
            self.end_headers()
            self.wfile.write(json.dumps({"status": "error", "error": output}).encode())

    def handle_fund_assets(self):
        """Fetch fund composition/assets directly from TASE Maya API"""
        parsed_path = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed_path.query)
        fund_id = params.get('id', [''])[0].strip()

        if not fund_id:
            self.send_response(400)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": "Missing fund id"}).encode())
            return

        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
                'Referer': 'https://maya.tase.co.il/',
                'X-Maya-With': 'allow',
                'Accept': 'application/json'
            }
            # Try mutual fund API first, then ETF API
            resp = requests.get(f'https://mayaapi.tase.co.il/api/fund/details?FundId={fund_id}', headers=headers, timeout=15)

            # If 403, this might be an ETF - try ETF endpoint
            if resp.status_code == 403:
                resp = requests.get(f'https://mayaapi.tase.co.il/api/etf/details?ETFId={fund_id}', headers=headers, timeout=15)

            if resp.status_code == 200:
                data = resp.json()

                # Extract asset composition
                asset_comp = data.get('AssetCompostion', {})
                assets = asset_comp.get('Assets', []) if isinstance(asset_comp, dict) else []

                # Extract disclosure chart (exposure breakdown)
                disclosure = data.get('DisclosureChart', [])

                result = {
                    "fund_id": fund_id,
                    "fund_name": data.get('FundShortName', '') or data.get('FundLongName', ''),
                    "assets": [
                        {
                            "name": a.get('AssetName', ''),
                            "type": a.get('AssetTypeName', ''),
                            "percentage": a.get('FundPercentage', 0),
                            "value_nis": a.get('NisValue', 0),
                            "price": a.get('Price', 0),
                            "quantity": a.get('Quantity', 0),
                        }
                        for a in assets
                    ],
                    "exposure": [
                        {
                            "name": d.get('LevelDesc', ''),
                            "rate": d.get('ExposureRate', 0),
                            "parent": d.get('Parent'),
                            "has_child": d.get('HasChild', 0),
                        }
                        for d in disclosure
                    ]
                }

                self.send_response(200)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps(result, ensure_ascii=False).encode())
            else:
                self.send_response(resp.status_code)
                self.send_header('Content-type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({"error": f"TASE API returned {resp.status_code}"}).encode())

        except Exception as e:
            print(f"Fund assets error: {e}")
            self.send_response(500)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def handle_live_prices(self):
        """Fetch live prices for all active funds from pymaya API"""
        try:
            from pymaya.maya import Maya
            m = Maya()

            # Get all fund IDs that are in any watchlist
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT DISTINCT fund_id FROM watchlist_funds")
            fund_ids = [r[0] for r in cursor.fetchall()]
            conn.close()

            results = {}
            for fid in fund_ids:
                try:
                    details = m.get_details(fid)
                    is_trading = details.get('isTrading', False)
                    last_rate = details.get('LastRate')
                    base_rate = details.get('BaseRate')
                    # For mutual funds: no live trading
                    purchase_price = details.get('PurchasePrice')

                    if is_trading and last_rate:
                        # Currently trading - show live price & record intraday
                        live_change = ((last_rate - base_rate) / base_rate * 100) if base_rate else 0

                        # If this is the first collection for this fund today,
                        # backfill with opening price at market open (9:45)
                        with _intraday_lock:
                            if fid not in _intraday_data or len(_intraday_data.get(fid, [])) == 0:
                                if base_rate:
                                    today = datetime.now().replace(hour=9, minute=45, second=0, microsecond=0)
                                    open_ts = int(today.timestamp() * 1000)
                                    record_intraday_point(fid, base_rate)
                                    # Override the timestamp to market open
                                    if _intraday_data.get(fid):
                                        _intraday_data[fid][-1]['t'] = open_ts
                                    print(f"Backfilled open price for {fid}: {base_rate} at 09:45")

                        record_intraday_point(fid, last_rate)
                        results[fid] = {
                            "live": True,
                            "price": last_rate,
                            "base_rate": base_rate,
                            "change": round(live_change, 2),
                            "high": details.get('HighRate'),
                            "low": details.get('LowRate'),
                            "volume": details.get('OverallTurnOverUnits'),
                        }
                    elif last_rate and last_rate != base_rate:
                        # Market closed but has last traded price different from base
                        eod_change = details.get('Change', 0)
                        results[fid] = {
                            "live": False,
                            "price": last_rate,
                            "base_rate": base_rate,
                            "change": eod_change,
                        }
                    else:
                        # Mutual fund or no trade data
                        results[fid] = {
                            "live": False,
                            "price": None,
                        }
                except Exception as e:
                    print(f"Live price error for {fid}: {e}")
                    results[fid] = {"live": False, "price": None}

            # Save intraday data to disk after each poll
            save_intraday_data()

            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(results, ensure_ascii=False).encode())

        except Exception as e:
            print(f"Live prices error: {e}")
            self.send_response(500)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def handle_intraday_data(self):
        """Return collected intraday data for all funds"""
        parsed_path = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed_path.query)
        fund_id = params.get('id', [None])[0]

        with _intraday_lock:
            if fund_id:
                data = {fund_id: _intraday_data.get(fund_id, [])}
            else:
                data = dict(_intraday_data)

        self.send_response(200)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())

    # ---- Watchlist API handlers ----

    def _read_post_json(self):
        content_length = int(self.headers.get('Content-Length', 0))
        return json.loads(self.rfile.read(content_length)) if content_length else {}

    def _send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode())

    def handle_watchlists_get(self):
        """GET /api/watchlists - list all, or GET /api/watchlists?id=N - funds in a list"""
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        wl_id = params.get('id', [None])[0]

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()

            if wl_id:
                # Return funds in a specific watchlist
                cursor.execute("""
                    SELECT fc.fund_id, fc.fund_name
                    FROM watchlist_funds wf
                    JOIN funds_config fc ON wf.fund_id = fc.fund_id
                    WHERE wf.watchlist_id = ?
                    ORDER BY wf.sort_order, wf.added_at
                """, (wl_id,))
                funds = [{"id": r[0], "name": r[1]} for r in cursor.fetchall()]
                conn.close()
                self._send_json(funds)
            else:
                # Return all watchlists with fund counts
                cursor.execute("""
                    SELECT w.id, w.name, w.sort_order, COUNT(wf.fund_id) as fund_count
                    FROM watchlists w
                    LEFT JOIN watchlist_funds wf ON w.id = wf.watchlist_id
                    GROUP BY w.id
                    ORDER BY w.sort_order, w.id
                """)
                lists = [{"id": r[0], "name": r[1], "sort_order": r[2], "fund_count": r[3]} for r in cursor.fetchall()]
                conn.close()
                self._send_json(lists)
        except Exception as e:
            self._send_json({"error": str(e)}, 500)

    def handle_watchlist_create(self):
        data = self._read_post_json()
        name = data.get('name', '').strip()
        if not name:
            self._send_json({"error": "Missing name"}, 400)
            return
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            now = datetime.now().isoformat()
            cursor.execute("INSERT INTO watchlists (name, created_at) VALUES (?, ?)", (name, now))
            new_id = cursor.lastrowid
            conn.commit()
            conn.close()
            self._send_json({"status": "ok", "id": new_id, "name": name})
        except Exception as e:
            self._send_json({"error": str(e)}, 500)

    def handle_watchlist_rename(self):
        data = self._read_post_json()
        wl_id = data.get('id')
        name = data.get('name', '').strip()
        if not wl_id or not name:
            self._send_json({"error": "Missing id or name"}, 400)
            return
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("UPDATE watchlists SET name = ? WHERE id = ?", (name, wl_id))
            conn.commit()
            conn.close()
            self._send_json({"status": "ok"})
        except Exception as e:
            self._send_json({"error": str(e)}, 500)

    def handle_watchlist_delete(self):
        data = self._read_post_json()
        wl_id = data.get('id')
        if not wl_id:
            self._send_json({"error": "Missing id"}, 400)
            return
        if int(wl_id) == 1:
            self._send_json({"error": "Cannot delete default watchlist"}, 400)
            return
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM watchlist_funds WHERE watchlist_id = ?", (wl_id,))
            cursor.execute("DELETE FROM watchlists WHERE id = ?", (wl_id,))
            conn.commit()
            conn.close()
            self._send_json({"status": "ok"})
        except Exception as e:
            self._send_json({"error": str(e)}, 500)

    def handle_watchlist_add_fund(self):
        data = self._read_post_json()
        wl_id = data.get('watchlist_id')
        fund_id = data.get('fund_id')
        if not wl_id or not fund_id:
            self._send_json({"error": "Missing watchlist_id or fund_id"}, 400)
            return
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            now = datetime.now().isoformat()
            cursor.execute("INSERT OR IGNORE INTO watchlist_funds (watchlist_id, fund_id, added_at) VALUES (?, ?, ?)",
                           (wl_id, fund_id, now))
            conn.commit()
            conn.close()
            self._send_json({"status": "ok"})
        except Exception as e:
            self._send_json({"error": str(e)}, 500)

    def handle_watchlist_remove_fund(self):
        data = self._read_post_json()
        wl_id = data.get('watchlist_id')
        fund_id = data.get('fund_id')
        if not wl_id or not fund_id:
            self._send_json({"error": "Missing watchlist_id or fund_id"}, 400)
            return
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("DELETE FROM watchlist_funds WHERE watchlist_id = ? AND fund_id = ?", (wl_id, fund_id))
            conn.commit()
            conn.close()
            self._send_json({"status": "ok"})
        except Exception as e:
            self._send_json({"error": str(e)}, 500)

    def handle_get_funds(self):
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT fund_id, fund_name, is_active FROM funds_config")
            rows = cursor.fetchall()
            conn.close()
            
            funds = [{"id": r[0], "name": r[1], "isActive": bool(r[2])} for r in rows]
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(funds).encode())
        except Exception as e:
            self.send_response(500)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def handle_add_fund(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        data = json.loads(post_data)

        fund_id = data.get('id')
        name = data.get('name', 'Unknown')
        watchlist_id = data.get('watchlist_id', 1)  # Default to first watchlist

        if not fund_id:
            self.send_response(400)
            self.end_headers()
            return

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            now = datetime.now().isoformat()
            cursor.execute(
                "INSERT OR IGNORE INTO funds_config (fund_id, fund_name, is_active, created_at) VALUES (?, ?, 1, ?)",
                (fund_id, name, now)
            )
            existed = False
            if cursor.rowcount == 0:
                cursor.execute("UPDATE funds_config SET is_active=1 WHERE fund_id=?", (fund_id,))
                existed = True

            # Also add to watchlist
            cursor.execute(
                "INSERT OR IGNORE INTO watchlist_funds (watchlist_id, fund_id, added_at) VALUES (?, ?, ?)",
                (watchlist_id, fund_id, now)
            )

            conn.commit()
            conn.close()
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok", "id": fund_id, "existed": existed}).encode())
        except Exception as e:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

    def handle_toggle_fund(self):
        content_length = int(self.headers['Content-Length'])
        post_data = self.rfile.read(content_length)
        data = json.loads(post_data)
        
        fund_id = data.get('id')
        is_active = data.get('isActive')
        
        if fund_id is None or is_active is None:
            self.send_response(400)
            self.end_headers()
            return

        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            val = 1 if is_active else 0
            cursor.execute("UPDATE funds_config SET is_active=? WHERE fund_id=?", (val, fund_id))
            conn.commit()
            conn.close()
            
            # Trigger background scrape if activated
            if is_active:
                print(f"Triggering background update for re-activated fund {fund_id}")
                self.run_scraper_process(fund_id, background=True)
            
            self.send_response(200)
            self.send_header('Content-type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"status": "ok"}).encode())
        except Exception as e:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())

def init_db():
    """Ensure all required tables exist"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''CREATE TABLE IF NOT EXISTS funds_config (
        fund_id TEXT PRIMARY KEY,
        fund_name TEXT,
        is_active INTEGER DEFAULT 1,
        created_at TEXT
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS prices (
        date TEXT, fund_id TEXT, fund_name TEXT, price REAL,
        PRIMARY KEY (date, fund_id)
    )''')
    # Watchlists tables
    cursor.execute('''CREATE TABLE IF NOT EXISTS watchlists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        sort_order INTEGER DEFAULT 0,
        created_at TEXT
    )''')
    cursor.execute('''CREATE TABLE IF NOT EXISTS watchlist_funds (
        watchlist_id INTEGER NOT NULL,
        fund_id TEXT NOT NULL,
        sort_order INTEGER DEFAULT 0,
        added_at TEXT,
        PRIMARY KEY (watchlist_id, fund_id),
        FOREIGN KEY (watchlist_id) REFERENCES watchlists(id) ON DELETE CASCADE,
        FOREIGN KEY (fund_id) REFERENCES funds_config(fund_id)
    )''')
    # Migrate: create default watchlist if none exist
    cursor.execute("SELECT COUNT(*) FROM watchlists")
    if cursor.fetchone()[0] == 0:
        now = datetime.now().isoformat()
        cursor.execute("INSERT INTO watchlists (name, sort_order, created_at) VALUES (?, 0, ?)", ('ברירת מחדל', now))
        default_id = cursor.lastrowid
        # Move all active funds to default watchlist
        cursor.execute("SELECT fund_id, created_at FROM funds_config WHERE is_active=1")
        for row in cursor.fetchall():
            cursor.execute("INSERT OR IGNORE INTO watchlist_funds (watchlist_id, fund_id, added_at) VALUES (?, ?, ?)",
                           (default_id, row[0], row[1]))
        print(f"Created default watchlist (id={default_id}) with existing active funds")
    conn.commit()
    conn.close()
    print("Database initialized.")

if __name__ == "__main__":
    init_db()
    load_intraday_data()

    # Allow address reuse to prevent "Address already in use" errors on restart
    socketserver.TCPServer.allow_reuse_address = True

    with socketserver.TCPServer(("", PORT), MyRequestHandler) as httpd:
        print(f"Serving at http://localhost:{PORT}")
        print("API endpoints: /api/live-prices, /api/intraday, /api/tase/search, /api/fund/assets")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nSaving intraday data before exit...")
            save_intraday_data()
            pass
