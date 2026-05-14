@echo off
cd /d "%~dp0"
call .venv\Scripts\activate 2>nul
python apply_v15_0_structure_foundation.py
pause
