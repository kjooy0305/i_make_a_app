@echo off
cd /d "%~dp0"
pip install -r requirements.txt
py -3 app.py
