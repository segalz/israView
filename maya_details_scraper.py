import time
import re
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager

def create_driver():
    """Created a headless specific driver for Maya scraping"""
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    return driver

def extract_percentage(text, keyword):
    """
    Extracts a percentage value associated with a keyword from a text block.
    Example text: "תשואה מיום קודם -0.32% | מגמת שינוי בירידה | -0.32% | ..."
    We want to find the number right after the keyword or logically associated with it.
    """
    try:
        # Regex to find the number pattern (+/- digits.digits%)
        # The text usually contains the keyword, then the value.
        # Let's simple look for the first percentage number in the string
        # BUT, the text might contain the keyword THEN the value.
        
        # Split by pipe if present to isolate sections
        parts = text.split('|')
        for part in parts:
            if "%" in part:
                # Extract number
                match = re.search(r'([+\-]?\d+\.?\d*)%', part)
                if match:
                    return float(match.group(1))
        
        # Fallback: look in the whole string if specific part split failed
        match = re.search(r'([+\-]?\d+\.?\d*)%', text)
        if match:
             return float(match.group(1))
             
    except Exception as e:
        print(f"Error extracting {keyword}: {e}")
    return 0.0

def scrape_fund_details(driver, fund_id):
    """
    Scrapes the 5 specific data points for a given fund.
    Returns a dict with keys: yield_1day, yield_month, yield_year, yield_12m, std_dev
    """
    url = f"https://maya.tase.co.il/he/funds/mutual-funds/{fund_id}"
    print(f"Scraping details for {fund_id} from {url}...")
    
    data = {
        "yield_1day": 0.0,
        "yield_month": 0.0,
        "yield_year": 0.0, # YTD
        "yield_12m": 0.0,
        "std_dev": 0.0,
        "manage_fee": 0.0,
        "var_manage_fee": 0.0,
        "trustee_fee": 0.0,
        "dist_comm": "-",
        "load_fee": 0.0
    }
    
    mapping = {
        "תשואה מיום קודם": "yield_1day",
        "תשואה מתחילת החודש": "yield_month",
        "תשואה מתחילת השנה": "yield_year",
        "תשואה 12 חודשים": "yield_12m",
        "סטיית תקן": "std_dev",
        "דמי ניהול (%)": "manage_fee",
        "דמי ניהול משתנים (%)": "var_manage_fee",
        "דמי נאמנות (%)": "trustee_fee",
        "סיווג עמלת הפצה": "dist_comm",
        "שיעור הוספה": "load_fee"
    }
    
    try:
        driver.get(url)
        # Wait for dynamic content. 
        # Better to wait for one of the elements
        time.sleep(5) 
        
        found_any = False
        for label, key in mapping.items():
            try:
                # Find element containing the label (usually a <td> or <div>)
                el = driver.find_element(By.XPATH, f"//*[contains(text(), '{label}')]")
                
                # The value is usually in the parent's text content along with the label
                # or in a sibling. Based on debug output, it's in the parent text.
                parent = el.find_element(By.XPATH, "..")
                parent_text = parent.text.replace('\n', ' | ')
                
                # Special handling for std_dev which might not be a percentage
                if key == "std_dev":
                     # Look for a number that *might* not have % if it's just a number, but usually std dev is %.
                     # Maya output: "סטיית תקן (%) | ... | 2.42"
                     # So it might be just a number.
                     
                     # Simple regex for just a float at the end or separated?
                     # Let's try to find a float that is NOT the label.
                     # Remove the label from text
                     clean_text = parent_text.replace(label, "")
                     # Find any float
                     matches = re.findall(r'(\d+\.\d+)', clean_text)
                     if matches:
                         # Usually the last one or the one that's not part of a date?
                         # Let's take the last one found
                         data[key] = float(matches[-1])
                         found_any = True
                elif key == "dist_comm":
                    # Distribution commission is likely text, e.g. "None" or classification
                    clean_text = parent_text.replace(label, "").replace('|', '').strip()
                    data[key] = clean_text
                    found_any = True
                else:
                    val = extract_percentage(parent_text, label)
                    data[key] = val
                    if val != 0.0:
                        found_any = True
                        
            except Exception as e:
                # print(f"Could not find data for {label}: {e}")
                pass
        
        if not found_any:
            print(f"Warning: No details found for {fund_id}")
            
    except Exception as e:
        print(f"Error navigating/scraping {fund_id}: {e}")
        
    return data

if __name__ == "__main__":
    # Test run
    d = create_driver()
    try:
        res = scrape_fund_details(d, "5141759")
        print("Result:", res)
    finally:
        d.quit()
