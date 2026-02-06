import http.server
import socketserver
import subprocess
import urllib.parse
import json
import os
import sqlite3
import sys
from datetime import datetime

PORT = 8000
DB_PATH = 'c:\\dev\\GetISRData\\portfolio_history.db'

class MyRequestHandler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        # Handle API request to run scraper
        if self.path.startswith('/run_scraper'):
            self.handle_scraper_request()
        elif self.path.startswith('/api/funds'):
            self.handle_get_funds()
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
        name = data.get('name', 'Unknown') # User might not provide name initially, scraper will fetch it eventually
        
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
            # If it already existed, make sure it's active?
            existed = False
            if cursor.rowcount == 0:
                cursor.execute("UPDATE funds_config SET is_active=1 WHERE fund_id=?", (fund_id,))
                existed = True
                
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

if __name__ == "__main__":
    # Allow address reuse to prevent "Address already in use" errors on restart
    socketserver.TCPServer.allow_reuse_address = True
    
    with socketserver.TCPServer(("", PORT), MyRequestHandler) as httpd:
        print(f"Serving at http://localhost:{PORT}")
        print("API endpoint enabled: /run_scraper?fund_id=...&page=...")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
