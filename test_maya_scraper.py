import requests
from bs4 import BeautifulSoup
import json
import re

def fetch_maya_historical_data(fund_id):
    """
    שליפת נתונים היסטוריים מדף Maya
    """
    url = f"https://maya.tase.co.il/he/funds/mutual-funds/{fund_id}/historical-data?period=1"
    
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'he-IL,he;q=0.9,en-US;q=0.8,en;q=0.7',
        'Referer': 'https://maya.tase.co.il/'
    }
    
    try:
        print(f"שולף נתונים עבור קרן {fund_id}...")
        response = requests.get(url, headers=headers, timeout=15)
        response.encoding = 'utf-8'
        
        print(f"Status code: {response.status_code}")
        
        if response.status_code != 200:
            print(f"שגיאה: קוד תגובה {response.status_code}")
            return None
        
        # שמירת HTML לבדיקה
        with open(f"maya_page_{fund_id}.html", "w", encoding="utf-8") as f:
            f.write(response.text)
        print(f"נשמר HTML ל-maya_page_{fund_id}.html")
        
        soup = BeautifulSoup(response.text, 'html.parser')
        
        # חיפוש טבלה - נסיון מספר אפשרויות
        table = None
        
        # אפשרות 1: טבלה עם class מסוים
        table = soup.find('table', class_=re.compile('historical|data|table', re.I))
        
        if not table:
            # אפשרות 2: כל הטבלאות בדף
            tables = soup.find_all('table')
            print(f"נמצאו {len(tables)} טבלאות בדף")
            if tables:
                table = tables[0]  # ניקח את הראשונה
        
        if not table:
            print("לא נמצאה טבלה בדף")
            # חיפוש JSON בתוך סקריפטים
            scripts = soup.find_all('script')
            for script in scripts:
                if script.string and 'historical' in script.string.lower():
                    print("נמצא סקריפט עם 'historical':")
                    print(script.string[:500])
            return None
        
        print(f"נמצאה טבלה!")
        
        # שליפת הנתונים מהטבלה
        historical_data = []
        
        # מציאת כל השורות
        rows = table.find_all('tr')
        print(f"נמצאו {len(rows)} שורות")
        
        # דילוג על כותרת
        for row in rows[1:]:
            cells = row.find_all(['td', 'th'])
            if len(cells) >= 2:
                # ניסיון לחלץ תאריך ומחיר
                row_data = [cell.get_text(strip=True) for cell in cells]
                print(f"שורה: {row_data}")
                
                # חיפוש תאריך ומחיר
                date_str = None
                price = None
                
                for cell_text in row_data:
                    # חיפוש תאריך בפורמט DD.MM.YYYY
                    if re.match(r'\d{2}\.\d{2}\.\d{4}', cell_text):
                        date_str = cell_text
                    # חיפוש מספר (מחיר)
                    elif re.match(r'\d+\.?\d*', cell_text.replace(',', '')):
                        try:
                            price = float(cell_text.replace(',', ''))
                        except:
                            pass
                
                if date_str and price:
                    historical_data.append({
                        'date': date_str,
                        'price': price
                    })
        
        print(f"נמצאו {len(historical_data)} רשומות")
        return historical_data
        
    except Exception as e:
        print(f"שגיאה: {e}")
        import traceback
        traceback.print_exc()
        return None

if __name__ == "__main__":
    # בדיקה
    data = fetch_maya_historical_data("5141759")
    if data:
        print(f"\nנמצאו {len(data)} רשומות:")
        for item in data[:5]:
            print(item)
