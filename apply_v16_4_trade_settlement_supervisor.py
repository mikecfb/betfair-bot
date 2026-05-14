from __future__ import annotations

import shutil
import py_compile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAYLOAD = ROOT / "v16_4_payload"
ENGINE_SRC = PAYLOAD / "Engines" / "trade_settlement_supervisor_v16_4.py"
ENGINE_DST = ROOT / "Engines" / "trade_settlement_supervisor_v16_4.py"
DASH = ROOT / "Dashboards" / "executive_command_centre_v16_1.py"


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")


def backup(path: Path, tag: str) -> Path:
    out = path.with_name(path.name + f".pre_{tag}_{stamp()}")
    shutil.copy2(path, out)
    return out


def copy_engine() -> None:
    ENGINE_DST.parent.mkdir(exist_ok=True)
    if ENGINE_DST.exists():
        backup(ENGINE_DST, "v16_4_settlement")
    shutil.copy2(ENGINE_SRC, ENGINE_DST)
    py_compile.compile(str(ENGINE_DST), doraise=True)
    print(f"Installed: {ENGINE_DST}")


def patch_dashboard() -> None:
    if not DASH.exists():
        print("Dashboard not found. Settlement engine still installed.")
        return
    b = backup(DASH, "v16_4_settlement_dashboard")
    text = DASH.read_text(encoding="utf-8")

    # Import settlement engine if absent
    if "trade_settlement_supervisor_v16_4" not in text:
        marker = "st.set_page_config("
        import_block = '''try:\n    from Engines.trade_settlement_supervisor_v16_4 import run_settlement_sweep\nexcept Exception:\n    run_settlement_sweep = None\n\n'''
        text = text.replace(marker, import_block + marker)

    # Add settlement sidebar task if absent
    if "Settlement Sweep" not in text:
        old = '("regional", "Regional Analysis", "Rebuild regional collection outputs.", "READY", ["cmd", "/c", "run_v14_2_regional_collection_mode.bat"]),'
        if old in text:
            new = old + '\n        ("settlement", "Settlement Sweep", "Close stale finished-race paper trades and refresh settlement outputs.", "READY", [sys.executable, "Engines/trade_settlement_supervisor_v16_4.py"]),'
            text = text.replace(old, new)

    # Add settlement tab function if absent
    if "def settlement_tab()" not in text:
        settlement_func = r'''
def settlement_tab() -> None:
    st.markdown("## Trade settlement supervisor")
    st.caption("Research-only paper trade reconciliation. Closes stale OPEN paper trades after races finish. No Betfair orders are placed.")

    status_path = EXPORTS / "trade_settlement_status_v16_4.json"
    detail_path = EXPORTS / "trade_settlement_detail_v16_4.csv"
    orphans_path = EXPORTS / "trade_settlement_orphans_v16_4.csv"
    status = read_json(status_path)
    detail = read_csv(detail_path)
    orphans = read_csv(orphans_path)

    c = st.columns(5)
    with c[0]: card("Open Checked", status.get("checked_rows", 0), "last sweep", "blue")
    with c[1]: card("Closed This Sweep", status.get("closed_this_sweep", 0), "settled/stale/orphan", "green" if int(status.get("closed_this_sweep", 0) or 0) else "amber")
    with c[2]: card("Orphans Closed", status.get("orphan_or_stale_closed", 0), "stale cleanup", "amber")
    with c[3]: card("Live Betting", "OFF", "paper-only reconciler", "green")
    with c[4]: card("Last Sweep", str(status.get("generated_utc", "not run"))[:19], "UTC", "blue")

    if st.button("Run settlement sweep now", key="run_settlement_sweep_now"):
        if run_settlement_sweep is None:
            st.error("Settlement supervisor module is not available.")
        else:
            try:
                result = run_settlement_sweep()
                st.success(f"Settlement sweep complete. Closed {result.get('closed_this_sweep', 0)} open paper trades.")
                st.rerun()
            except Exception as exc:
                st.error(f"Settlement sweep failed: {exc}")

    st.markdown("<div class='takeaway'><b>Operator takeaway:</b> this prevents paper trades remaining OPEN forever after races finish. Closed trades are marked with MARKET_SETTLED_TIME, MARKET_STALE_AFTER_OFF or ORPHAN_TIMEOUT, so performance summaries stop being haunted by undead trades.</div>", unsafe_allow_html=True)

    st.markdown("### Latest settlement checks")
    if detail.empty:
        st.info("No settlement detail yet. Click 'Run settlement sweep now' or run Run_v16_4_Trade_Settlement_Sweep.bat.")
    else:
        cols = [c for c in ["trade_id", "runner_name", "market_name", "opened_time_utc", "start_time_utc", "entry_price", "latest_best_back", "latest_best_lay", "should_close", "closure_reason", "exit_price_if_closed", "pnl_if_closed", "settlement_notes"] if c in detail.columns]
        st.dataframe(detail[cols].tail(100), hide_index=True)

    st.markdown("### Orphan / stale closures")
    if orphans.empty:
        st.caption("No orphan/stale closures recorded in the last sweep.")
    else:
        st.dataframe(orphans.tail(100), hide_index=True)

'''
        if "def health_tab(" in text:
            text = text.replace("\ndef health_tab(", "\n" + settlement_func + "\ndef health_tab(")
        else:
            text += "\n" + settlement_func

    # Patch tab list/block. Preserve Hotlist and Logs if present, otherwise add them only if functions exist.
    start = text.find('    tabs = st.tabs(')
    end = text.find('\n\nif __name__ == "__main__":', start)
    if start != -1 and end != -1:
        include_hotlist = "def hotlist_tab()" in text
        include_logs = "def logs_tab()" in text
        labels = ['"Executive Summary"', '"Paper Trading"', '"Scanner Intelligence"']
        if include_hotlist:
            labels.append('"Hotlist Intelligence"')
        labels.append('"Settlement"')
        labels += ['"Regional Analysis"', '"Compliance & Health"']
        if include_logs:
            labels.append('"Logs"')
        lines = [f'    tabs = st.tabs([{", ".join(labels)}])', '    with tabs[0]:', '        executive_summary(tel)', '    with tabs[1]:', '        paper_tab(tel)', '    with tabs[2]:', '        executive_summary(tel)', '        latest = tel.get("recent_scan_runs", [])', '        if latest:', '            st.markdown("### Recent scanner runs")', '            st.dataframe(pd.DataFrame(latest), hide_index=True)']
        idx = 3
        if include_hotlist:
            lines += [f'    with tabs[{idx}]:', '        hotlist_tab()']; idx += 1
        lines += [f'    with tabs[{idx}]:', '        settlement_tab()']; idx += 1
        lines += [f'    with tabs[{idx}]:', '        regional_tab(tel)']; idx += 1
        lines += [f'    with tabs[{idx}]:', '        health_tab(tel)']; idx += 1
        if include_logs:
            lines += [f'    with tabs[{idx}]:', '        logs_tab()']
        new_block = "\n".join(lines) + "\n"
        text = text[:start] + new_block + text[end:]

    text = text.replace('st.sidebar.caption("v16.2.1")', 'st.sidebar.caption("v16.4")')
    text = text.replace('st.sidebar.caption("v16.3.1")', 'st.sidebar.caption("v16.4")')
    text = text.replace('st.sidebar.caption("v16.3.2")', 'st.sidebar.caption("v16.4")')
    DASH.write_text(text, encoding="utf-8")
    py_compile.compile(str(DASH), doraise=True)
    print(f"Dashboard patched. Backup created: {b}")


def main() -> None:
    copy_engine()
    patch_dashboard()
    print("v16.4 trade settlement supervisor installed.")

if __name__ == "__main__":
    main()
