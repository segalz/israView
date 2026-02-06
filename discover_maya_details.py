import requests
from bs4 import BeautifulSoup
import json

fund_id = "5141759"
url = f"https://maya.tase.co.il/he/funds/mutual-funds/{fund_id}"
headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8',
}

try:
    print(f"Fetching {url}...")
    response = requests.get(url, headers=headers)
    print(f"Status Code: {response.status_code}")
    
    # Check if content is dynamic or static
    if "תשואה מיום קודם" in response.text:
        print("Found 'תשואה מיום קודם' in text - Static content likely available.")
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # Try to find the specific values
        # The structure usually involves classes. Since I don't know them, I'll print text near the keyword.
        text = response.text
        idx = text.find("תשואה מיום קודם")
        print(f"Context around keyword: {text[idx:idx+200]}")
        
    else:
        print("Did not find 'תשואה מיום קודם' directly in text. Likely dynamically loaded via JS.")
        
        # Check for embedded JSON
        if "var fundData" in response.text or "window.__INITIAL_STATE__" in response.text:
            print("Found potential embedded data.")
            
except Exception as e:
    print(f"Error: {e}")
