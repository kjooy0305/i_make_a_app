@echo off
chcp 65001 >nul
cd /d "%~dp0"
py -3 -m venv .venv
.venv\Scripts\pip install av numpy mss sounddevice keyboard pystray pillow pyinstaller
.venv\Scripts\pyinstaller --noconsole --onefile --name ScreenRec --collect-all av --collect-all sounddevice app.py
echo dist\ScreenRec.exe 가 만들어졌습니다.
pause
