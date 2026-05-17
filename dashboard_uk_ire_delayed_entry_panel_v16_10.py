from pathlib import Path
import json
import pandas as pd
import streamlit as st


def render_uk_ire_delayed_entry_panel(exports_dir: str = "Exports"):
    """Read-only Streamlit helper panel for Phase 2 delayed-entry research outputs."""
    exports = Path(exports_dir)
    rec_path = exports / "uk_ire_delayed_entry_recommendations_v16_10.json"
    delay_path = exports / "uk_ire_delay_summary_v16_10.csv"
    seg_path = exports / "uk_ire_delay_segment_summary_v16_10.csv"

    st.subheader("UK/IRE Phase 2 Delayed Entry Replay v16.10")

    if not rec_path.exists():
        st.warning("Delayed-entry recommendations not found. Run: python run_uk_ire_delayed_entry_replay_v16_10.py")
        return

    rec = json.loads(rec_path.read_text(encoding="utf-8"))
    best = rec.get("best_delay") or {}
    baseline = (rec.get("baseline_0s") or [{}])[0]

    cols = st.columns(4)
    cols[0].metric("Best delay", f"{best.get('delay_seconds', 'n/a')}s")
    cols[1].metric("Best avg final ticks", best.get("avg_final_ticks", "n/a"))
    cols[2].metric("0s avg final ticks", baseline.get("avg_final_ticks", "n/a"))
    cols[3].metric("Replay rows", rec.get("source", {}).get("replay_rows", "n/a"))

    pp = rec.get("priority_pool", {})
    bp = rec.get("blocked_pool", {})
    st.caption("Research-only. Does not place bets or alter paper-trading logic.")
    st.write({
        "priority_pool": pp,
        "blocked_pool": bp,
    })

    if delay_path.exists():
        st.markdown("#### Delay comparison")
        st.dataframe(pd.read_csv(delay_path), use_container_width=True)

    if seg_path.exists():
        st.markdown("#### Top delayed-entry segments")
        st.dataframe(pd.read_csv(seg_path).head(25), use_container_width=True)
