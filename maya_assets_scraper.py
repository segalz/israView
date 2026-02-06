import time
import re
import json
import os
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
import sys

# Path to the JSON log file
JSON_LOG_PATH = "funds_log.json"

def create_driver():
    """Created a headless specific driver for Maya scraping"""
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    
    # Suppress logging
    options.add_argument("--log-level=3")
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    return driver

def scrape_fund_assets(driver, fund_id, start_page=1, max_pages=100):
    """
    Scrapes the asset list for a given fund ID.
    If start_page is specified, starts there.
    Returns a list of dicts: {'name': str, 'percentage': float}
    """
    base_url = f"https://maya.tase.co.il/he/funds/mutual-funds/{fund_id}/assets"
    
    all_assets = []
    page = start_page
    
    print(f"Starting scrape for fund {fund_id} assets (Page {page})...")
    
    while page <= max_pages:
        url = f"{base_url}?pageNumber={page}"
        print(f"Scraping page {page}: {url}")
        
        try:
            driver.get(url)
            
            # Wait a bit for JS to load
            time.sleep(3)
            
            # Check for "No results found" message
            body_text = driver.find_element(By.TAG_NAME, "body").text
            if "לא נמצאו תוצאות העונות לחיפוש" in body_text:
                print(f"No more results found at page {page}. Stopping.")
                break
            
            # Find the table and headers to identify the correct column
            # In Maya (Angular Material), headers are often in <thead> or just first <tr>
            target_col_index = -1
            
            # Try to find headers
            headers = driver.find_elements(By.CSS_SELECTOR, "table thead th")
            if not headers:
                # Try first row if no thead
                headers = driver.find_elements(By.CSS_SELECTOR, "table tr:first-child th")
            
            if headers:
                print(f"Found {len(headers)} headers.")
                for i, h in enumerate(headers):
                    h_text = h.text.strip()
                    # We are looking for "% מהקרן" or just "%" if it's the only one, but strict is better
                    if "% מהקרן" in h_text or "שיעור מהקרן" in h_text:
                        target_col_index = i
                        print(f"Target column '% מהקרן' found at index {i}")
                        break
                
                # If not found specific, try just "%" but be careful
                if target_col_index == -1:
                     for i, h in enumerate(headers):
                        if "%" in h.text:
                            target_col_index = i
                            print(f"Target column '%' found at index {i}")
                            break
            
            page_assets = []
            for row in rows:
                try:
                    cells = row.find_elements(By.TAG_NAME, "td")
                    if len(cells) < 2:
                        continue
                        
                    name = ""
                    percentage = 0.0
                    
                    # If we found a specific column index, use it
                    if target_col_index != -1 and target_col_index < len(cells):
                        val_text = cells[target_col_index].text.strip()
                        try:
                             val_str = val_text.replace('%', '').replace(',', '').strip()
                             percentage = float(val_str)
                        except:
                             percentage = 0.0
                    else:
                        # Fallback to loose heuristic if header not found
                        texts = [c.text.strip() for c in cells]
                        for i, text in enumerate(texts):
                            if "%" in text and re.search(r'\d', text):
                                try:
                                    val_str = text.replace('%', '').replace(',', '').strip()
                                    percentage = float(val_str)
                                    break # Take first % found? Or last?
                                except:
                                    pass
                    
                    # Name is usually 1st column (index 0) or 2nd (index 1) if there is an ID column
                    # Often col 0 is Name or col 0 is Link with Name.
                    # Let's assume col 0 is name unless it's an ID (digits).
                    name_text = cells[0].text.strip()
                    if name_text.replace(' ','').isdigit() and len(cells) > 1:
                        name = cells[1].text.strip()
                    else:
                        name = name_text

                    if name:
                         page_assets.append({"name": name, "percentage": percentage})
                         
                except Exception as row_e:
                    continue
            
            if page_assets:
                 print(f"Found {len(page_assets)} assets on page {page}")
                 # Print the assets found on this page
                 for i, a in enumerate(page_assets):
                     print(f"  - {a['name']}: {a['percentage']}%")
                     
                 all_assets.extend(page_assets)
                 
                 # Save progress immediately? Or wait? 
                 # User said "Show results of the page... then call it again". 
                 
                 # Check for auto/non-interactive mode
                 if "--auto" in sys.argv:
                     print(f"Auto mode: Stopping after page {page} as requested for test.")
                     break
                 
                 user_input = input(f"\nPage {page} done. Press Enter to continue to Page {page+1}, or 'q' to stop: ")
                 if user_input.lower() == 'q':
                     break
            else:
                 print(f"No assets on page {page}.")
                 # If no assets, we probably shouldn't continue regardless
                 if "לא נמצאו תוצאות" not in body_text:
                      # If we just didn't find rows but no error message, ask?
                      # But usually this means empty or error.
                      pass

            page += 1
            
        except Exception as e:
            print(f"Error on page {page}: {e}")
            break
            
    return all_assets

def update_json_log(fund_id, new_assets):
    """Updates the funds_log.json file with the scraped assets. Merges with existing if present."""
    if not os.path.exists(JSON_LOG_PATH):
        print(f"Error: {JSON_LOG_PATH} not found.")
        return

    try:
        with open(JSON_LOG_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        if fund_id not in data:
            print(f"Warning: Fund ID {fund_id} not found in log. Creating new entry.")
            data[fund_id] = {"name": "Unknown", "history": {}, "details": {}}
            
        # Update assets - Merge logic
        # We use a dict keyed by name to deduplicate, favoring the new value
        current_assets = data[fund_id].get("assets", [])
        
        # Create a map of existing assets
        assets_map = {a['name']: a for a in current_assets}
        
        # Update/Add new assets
        for asset in new_assets:
            assets_map[asset['name']] = asset
            
        # Convert back to list and sort by percentage descending
        merged_assets = list(assets_map.values())
        merged_assets.sort(key=lambda x: x['percentage'], reverse=True)
        
        data[fund_id]["assets"] = merged_assets
        
        with open(JSON_LOG_PATH, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=4)
            
        print(f"Successfully updated assets for fund {fund_id} in {JSON_LOG_PATH} (Total: {len(merged_assets)})")
        
    except Exception as e:
        print(f"Error updating JSON log: {e}")

if __name__ == "__main__":
    driver = create_driver()
    try:
        if len(sys.argv) > 1:
            # Interactive mode for specific fund
            # Check arguments
            args = sys.argv[1:]
            fund_id = args[0]
            
            start_page = 1
            max_pages = 100
            
            if "--page" in args:
                try:
                    p_idx = args.index("--page")
                    start_page = int(args[p_idx+1])
                    max_pages = start_page # Only scrape this page if specified? Or start from here?
                    # User said "run results of that page... then allow next page".
                    # Let's implied "run ONE page" if --page is set for now to support the step-by-step
                    print(f"Single page mode: Scrape page {start_page} only.")
                except:
                    pass
            
            # Auto flag check (legacy from previous step, can keep or remove)
            # If --page is passed, we imply auto (no prompt) for that page usually
            
            print(f"--- Processing Fund {fund_id} ---")
            assets_data = scrape_fund_assets(driver, fund_id, start_page=start_page, max_pages=max_pages)
            
            if assets_data:
                print(f"\nTotal new assets collected: {len(assets_data)}")
                update_json_log(fund_id, assets_data)
            else:
                print("No assets found.")
        else:
            # Batch mode (optional, or just usage info)
            print("Usage: python maya_assets_scraper.py <FUND_ID> [--page N]")
            
    finally:
        driver.quit()
