import requests

fund_id = "5141759"
candidates = [
    f"https://mayaapi.tase.co.il/api/funds/history/{fund_id}",
    f"https://mayaapi.tase.co.il/api/fund/history/{fund_id}",
    f"https://mayaapi.tase.co.il/api/funds/{fund_id}/history",
    f"https://api.tase.co.il/api/funds/history/{fund_id}",
    f"https://maya.tase.co.il/api/funds/history/{fund_id}",
    f"https://maya.tase.co.il/api/fund/history/{fund_id}"
]

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
    'Origin': 'https://maya.tase.co.il',
    'Referer': f'https://maya.tase.co.il/he/funds/mutual-funds/{fund_id}/historical-data?period=1'
}

for url in candidates:
    try:
        print(f"Testing {url}...")
        resp = requests.get(url, headers=headers, timeout=5)
        print(f"Status: {resp.status_code}")
        if resp.status_code == 200:
            print("Success! Content sample:")
            print(resp.text[:200])
            break
    except Exception as e:
        print(f"Error: {e}")
