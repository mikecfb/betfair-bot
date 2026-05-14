@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate call .venv\Scripts\activate
python Verify_v14_7.py
pause
