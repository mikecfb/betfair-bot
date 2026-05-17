from pathlib import Path
import json
import pandas as pd
import streamlit as st

def _load_json(path: Path) -> dict:
    if not path.exists(): return {}
    try: return json.loads(path.read_text(encoding='utf-8'))
    except Exception: return {}

def render_acquisition_panel(root: str = '.') -> None:
    base = Path(root) / 'Exports' / 'Acquisition_v19'
    report = _load_json(base / 'api_acquisition_report_v19.json')
    st.header('API Acquisition & Replay Integrity v19')
    st.caption('Research-only telemetry efficiency, replay continuity, and session-health diagnostics.')
    if not report:
        st.warning('No v19 acquisition report found. Run: python run_api_acquisition_v19.py')
        return
    dashboard = report.get('dashboard_summary', {})
    api = report.get('api_efficiency', {})
    replay = report.get('replay_continuity', {})
    session = report.get('session_health', {})
    c1,c2,c3,c4 = st.columns(4)
    c1.metric('Acquisition Health', dashboard.get('overall_acquisition_health','UNKNOWN'))
    c2.metric('Replay Health', replay.get('replay_integrity_health','UNKNOWN'))
    c3.metric('API Efficiency', api.get('api_efficiency_status','UNKNOWN'))
    c4.metric('Session', session.get('session_health','UNKNOWN'))
    st.info(dashboard.get('recommended_action',''))
    for title, filename in [('Adaptive Market Acquisition Plan','adaptive_market_acquisition_plan_v19.csv'),('Market Research Value','market_research_value_v19.csv'),('Dashboard Summary','dashboard_acquisition_summary_v19.csv')]:
        path = base / filename
        if path.exists():
            st.subheader(title)
            st.dataframe(pd.read_csv(path).head(100), use_container_width=True)
    st.subheader('Streaming vs Polling Assessment')
    st.json(report.get('streaming_feasibility', {}))
