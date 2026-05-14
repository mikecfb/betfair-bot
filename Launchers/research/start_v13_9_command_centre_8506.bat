@echo off
cd /d C:\Users\mikec\betfair-bot
call .venv\Scripts\activate
streamlit run Dashboards\research_command_centre_v13_9.py --server.port 8506
pause
