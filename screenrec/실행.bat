@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist .venv (
  py -3 -m venv .venv
  .venv\Scripts\pip install av numpy mss sounddevice keyboard
)
start "" .venv\Scripts\pythonw.exe app.py
