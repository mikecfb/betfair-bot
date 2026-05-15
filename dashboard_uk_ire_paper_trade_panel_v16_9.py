
# Optional Streamlit panel for v16.9 outputs.
# Import safely into Dashboards/executive_command_centre_v16_5.py only after testing:
# from dashboard_uk_ire_paper_trade_panel_v16_9 import render_uk_ire_paper_trade_panel_v16_9
# render_uk_ire_paper_trade_panel_v16_9()

from pathlib import Path
import json
import pandas as pd
import streamlit as st

def render_uk_ire_paper_trade_panel_v16_9(exports_dir: str = "Exports"):
    exports = Path(exports_dir)
    summary_path = exports / "uk_ire_paper_trade_dashboard_summary_v16_9.json"
    segments_path = exports / "uk_ire_paper_trade_dashboard_segments_v16_9.csv"

    st.subheader("UK/IRE Paper Trade Performance v16.9")
    if not summary_path.exists():
        st.warning("Run UK/IRE Performance Lab v16.9 to generate dashboard outputs.")
        return

    data = json.loads(summary_path.read_text(encoding="utf-8"))
    overview = data.get("delayed_entry_overview", {})
    closed = data.get("closed_trade_metrics", {})
    rec_counts = overview.get("recommendation_counts", {})

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Closed P/L", round(closed.get("profit", 0), 2))
    c2.metric("Closed trades", closed.get("rows", 0))
    c3.metric("Delayed rows", overview.get("simulated_entry_rows", 0))
    c4.metric("Blocked rows", rec_counts.get("BLOCK_WIDE_SPREAD", 0))

    best_delay = overview.get("best_delay_by_avg_estimated_ticks", {})
    if best_delay:
        st.info(
            f"Best delay by estimated ticks: {best_delay.get('delay_seconds')}s | "
            f"avg ticks {best_delay.get('avg_estimated_ticks')} | "
            f"target-first {best_delay.get('target_first_rate')}%"
        )

    if segments_path.exists():
        df = pd.read_csv(segments_path)
        if not df.empty:
            st.dataframe(df, use_container_width=True, hide_index=True)

    with st.expander("Recommendations"):
        for item in data.get("dashboard_recommendations", []):
            st.write("• " + item)
