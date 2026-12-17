@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 -m venv .venv
.venv\Scripts\pip install pyinstaller
.venv\Scripts\pyinstaller --noconsole --onefile --icon icon.ico --name NovelWrite app.py
echo dist\NovelWrite.exe 가 만들어졌습니다.
pause
