from pathlib import Path
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent

st.set_page_config(page_title='Betfair Research Command Centre v13.9', layout='wide')

st.title('Betfair Research Command Centre v13.9')

tabs = st.tabs([
    'Scanner Health',
    'Session Integrity',
    'Behavioural States',
    'Regional Intelligence',
    'Research Status'
])

with tabs[3]:
    regional_path = ROOT / 'regional_behaviour_summary_v13_9.csv'
    st.header('Regional Intelligence')

    if regional_path.exists():
        df = pd.read_csv(regional_path)
        st.dataframe(df, use_container_width=True)
    else:
        st.warning('Run regional_behaviour_engine_v13_9.py first.')
