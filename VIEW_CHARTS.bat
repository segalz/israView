@echo off
echo ========================================
echo   מפעיל שרת לצפייה בגרפים...
echo   Server starting on port 8000
echo ========================================
echo.
echo פתח בדפדפן: http://localhost:8000/funds_chart.html
echo.
echo לסגירת השרת לחץ Ctrl+C
echo ========================================
cd /d "C:\dev\GetISRData"
start http://localhost:8000/funds_chart.html
python -m http.server 8000
