@echo off
cd /d "%~dp0"
call .venv\Scripts\activate 2>nul
python Engines\adaptive_paper_strategy_backtest_v14_5.py
pause
