from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
REPORT_DIR = ROOT / 'Reports' / 'Structure'
STATUS = REPORT_DIR / 'root_structure_status_v15_1.json'
AUDIT = REPORT_DIR / 'root_structure_audit_v15_1.csv'
MOVES = REPORT_DIR / 'root_consolidation_moves_v15_1.csv'

st.set_page_config(page_title='Betfair v15.1 Root Structure', layout='wide')
st.title('🧹 Betfair Research Platform v15.1 Root Structure Control')
st.caption('Shows whether the root folder is clean, because apparently files multiply when unsupervised.')

if STATUS.exists():
    status = json.loads(STATUS.read_text(encoding='utf-8'))
else:
    status = {'finding': 'No v15.1 audit found yet. Run Verify_v15_1.bat or Apply_v15_1_Root_Consolidation.bat.'}

c1, c2, c3, c4 = st.columns(4)
c1.metric('Root items checked', status.get('items', 'n/a'))
c2.metric('OK', status.get('ok', 'n/a'))
c3.metric('Move recommended', status.get('move_recommended', 'n/a'))
c4.metric('Review items', status.get('review', 'n/a'))

st.info(status.get('finding', 'No finding available.'))

st.subheader('Plain-English conclusion')
move = int(status.get('move_recommended', 0) or 0) if isinstance(status.get('move_recommended', 0), int) else 0
review = int(status.get('review', 0) or 0) if isinstance(status.get('review', 0), int) else 0
if move == 0 and review == 0:
    st.success('Root structure looks clean. New clutter should be routed into Launchers, Reports, Exports, Patches, Docs, or Utils.')
elif move <= 5 and review <= 5:
    st.warning('Root is mostly clean but a few files need review. Run the consolidation apply script after checking no scanner is active.')
else:
    st.error('Root still has clutter. Run Apply_v15_1_Root_Consolidation.bat, then verify again.')

if MOVES.exists():
    st.subheader('Files moved by v15.1')
    st.dataframe(pd.read_csv(MOVES), use_container_width=True, height=300)

if AUDIT.exists():
    st.subheader('Current root audit')
    st.dataframe(pd.read_csv(AUDIT), use_container_width=True, height=500)
