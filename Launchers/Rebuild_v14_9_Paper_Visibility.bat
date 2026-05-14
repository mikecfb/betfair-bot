@echo off
cd /d "%~dp0"
if exist .venv\Scripts\activate call .venv\Scripts\activate
python Engines\paper_trade_visibility_bridge_v14_9.py
pause
