@echo off
echo === DukaanMitra setup (Windows) ===
python --version || (echo Install Python 3.10+ from python.org and tick "Add to PATH" & pause & exit /b)
python -m venv .venv
call .venv\Scripts\activate
pip install -r requirements.txt
if not exist .env copy .env.example .env
echo.
echo Setup done. Now open the .env file in Notepad and fill in your values.
echo Then run: check.bat   and   start.bat
pause
