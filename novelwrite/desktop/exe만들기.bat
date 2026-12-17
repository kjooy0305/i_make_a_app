@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\pyinstaller --noconsole --onefile --icon icon.ico --name NovelWrite --add-data "ui;ui" app.py
echo dist\NovelWrite.exe 가 만들어졌습니다.
pause
