from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
import time

def check_selectors():
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
    
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    
    fund_id = "5141759"
    url = f"https://maya.tase.co.il/he/funds/mutual-funds/{fund_id}"
    
    try:
        print(f" navigating to {url}")
        driver.get(url)
        time.sleep(5)
        
        # Look for the table containing "תשואה מיום קודם"
        # Since I don't know the exact structure, let's find elements by text
        
        labels = [
            "תשואה מיום קודם",
            "תשואה מתחילת החודש",
            "תשואה מתחילת השנה",
            "תשואה 12 חודשים",
            "סטיית תקן"
        ]
        
        for label in labels:
            try:
                # XPath to find a label and then its sibling or parent/child
                # Usually: <div>Label</div> <div>Value</div>
                # Or <td>Label</td> <td>Value</td>
                
                # Try 1: Find element with text
                el = driver.find_element(By.XPATH, f"//*[contains(text(), '{label}')]")
                print(f"Found label element for '{label}': {el.tag_name}")
                
                # Print parent text to see context
                parent = el.find_element(By.XPATH, "..")
                parent_text = parent.text.replace('\n', ' | ')
                print(f"  Parent text: {parent_text}")
                
                # Try to guess value. Often it's in a sibling or the same row.
                # If it's a table row <tr><td>Label</td><td>Value</td></tr>
                # Or flexbox.
                
            except Exception as e:
                print(f"Could not find '{label}': {e}")

    finally:
        driver.quit()

if __name__ == "__main__":
    check_selectors()
