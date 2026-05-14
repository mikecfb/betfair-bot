@echo off
cd /d %~dp0
streamlit run Dashboards\behavioural_response_dashboard.py --server.port 8506
