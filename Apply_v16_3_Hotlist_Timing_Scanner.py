from __future__ import annotations

import json
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT / "Backups" / f"v16_3_hotlist_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
BACKUP.mkdir(parents=True, exist_ok=True)


def backup(path: Path) -> None:
    if path.exists():
        target = BACKUP / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)


def copy_payload(rel: str) -> None:
    src = ROOT / "_v16_3_payload" / rel
    dst = ROOT / rel
    if not src.exists():
        raise FileNotFoundError(src)
    backup(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def patch_config() -> None:
    path = ROOT / "strategy_config.json"
    backup(path)
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data.setdefault("scan_interval_seconds", 60)
    data["adaptive_scan_scheduler_v16_3"] = {
        "enabled": True,
        "base_interval_seconds": int(data.get("scan_interval_seconds", 60) or 60),
        "normal_interval_seconds": 60,
        "sweet_zone_interval_seconds": 20,
        "hotlist_interval_seconds": 15,
        "minimum_interval_seconds": 12,
        "sweet_zone_min_minutes": 5,
        "sweet_zone_max_minutes": 30,
        "max_hotlist_markets": 8,
        "max_hotlist_runners": 24,
        "promotion_threshold": 45,
        "candidate_threshold": 70,
        "schedule_refresh_hours": 12,
        "api_budget_note": "Research/paper-only adaptive cadence. It never places orders and keeps existing Betfair API chunking/projection safety."
    }
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def patch_scanner() -> None:
    path = ROOT / "betfair_edge_bot.py"
    if not path.exists():
        raise FileNotFoundError(path)
    backup(path)
    text = path.read_text(encoding="utf-8")

    if "hotlist_scanner_intelligence_v16_3" not in text:
        marker = "# v14.2 Regional Collection Mode support\n"
        insert = (
            "# v16.3 Hotlist Scanner Intelligence support\n"
            "try:\n"
            "    from hotlist_scanner_intelligence_v16_3 import update_hotlist_from_scan, get_adaptive_sleep_seconds\n"
            "except Exception:\n"
            "    update_hotlist_from_scan = None\n"
            "    get_adaptive_sleep_seconds = None\n\n"
        )
        if marker in text:
            text = text.replace(marker, insert + marker)
        else:
            text = insert + text

    if "v16.3: adaptive hotlist/cadence outputs" not in text:
        marker = '        with open(REJECTION_FILE, "w", encoding="utf-8") as f:\n            json.dump(rejections, f, indent=2)\n'
        add = (
            marker
            + "\n        # v16.3: adaptive hotlist/cadence outputs.\n"
            + "        # Research/paper only: observes candidate development and recommends scanner cadence.\n"
            + "        # It does not place orders and does not request order/match projections.\n"
            + "        if update_hotlist_from_scan is not None:\n"
            + "            try:\n"
            + "                hotlist_status = update_hotlist_from_scan(db_path=DB_FILENAME, scan_time_utc=scan_time_str)\n"
            + "                print(f\"Hotlist scanner intelligence v16.3: {hotlist_status.get('hotlist_count', 0)} hotlist runners; next interval {hotlist_status.get('recommended_sleep_seconds')}s\")\n"
            + "            except Exception as exc:\n"
            + "                print(f\"Hotlist scanner intelligence warning: {exc}\")\n"
        )
        if marker not in text:
            raise RuntimeError("Could not find scanner rejection-file marker to patch.")
        text = text.replace(marker, add)

    old = '        cfg = load_config()\n        time.sleep(int(cfg["scan_interval_seconds"]))\n'
    new = (
        '        cfg = load_config()\n'
        '        sleep_seconds = int(cfg["scan_interval_seconds"])\n'
        '        if get_adaptive_sleep_seconds is not None:\n'
        '            try:\n'
        '                sleep_seconds = int(get_adaptive_sleep_seconds(CONFIG_FILE))\n'
        '            except Exception as exc:\n'
        '                print(f"Adaptive cadence warning: {exc}")\n'
        '        print(f"Next scan in {sleep_seconds}s")\n'
        '        time.sleep(max(1, sleep_seconds))\n'
    )
    if old in text and "Next scan in {sleep_seconds}s" not in text:
        text = text.replace(old, new)
    elif "Next scan in {sleep_seconds}s" not in text:
        raise RuntimeError("Could not find scanner sleep block to patch.")

    path.write_text(text, encoding="utf-8")


def patch_dashboard() -> None:
    path = ROOT / "Dashboards" / "executive_command_centre_v16_1.py"
    if not path.exists():
        print("Dashboard v16.1 file not found; skipping dashboard patch.")
        return
    backup(path)
    text = path.read_text(encoding="utf-8")

    if "from Engines.hotlist_scanner_intelligence_v16_3 import build_hotlist_summary" not in text:
        marker = "try:\n    from Engines.scanner_telemetry_v16_2_1 import build_scanner_telemetry\nexcept Exception:\n    build_scanner_telemetry = None\n"
        insert = marker + "\ntry:\n    from Engines.hotlist_scanner_intelligence_v16_3 import build_hotlist_summary\nexcept Exception:\n    build_hotlist_summary = None\n"
        if marker in text:
            text = text.replace(marker, insert)
        else:
            text = text.replace("import streamlit as st\n", "import streamlit as st\n\ntry:\n    from Engines.hotlist_scanner_intelligence_v16_3 import build_hotlist_summary\nexcept Exception:\n    build_hotlist_summary = None\n")

    if "def hotlist_tab(" not in text:
        insertion = '''
def hotlist_tab() -> None:
    st.markdown("## Hotlist scanner intelligence")
    st.caption("Research-only adaptive cadence. This highlights runners that deserve closer observation; it does not place Betfair orders.")

    if build_hotlist_summary is None:
        st.warning("Hotlist module not available yet.")
        return

    try:
        data = build_hotlist_summary()
    except Exception as exc:
        st.error(f"Could not build hotlist summary: {exc}")
        return

    status = data.get("status", {})
    hot = data.get("hotlist", pd.DataFrame())
    memory = data.get("memory", pd.DataFrame())

    c = st.columns(5)
    with c[0]: card("Hotlist Runners", status.get("hotlist_count", 0), "accelerated watch", "green" if int(status.get("hotlist_count", 0) or 0) else "amber")
    with c[1]: card("Candidate Ready", status.get("candidate_ready_count", 0), "highest watch tier", "green" if int(status.get("candidate_ready_count", 0) or 0) else "amber")
    with c[2]: card("Next Scan", f"{status.get('recommended_sleep_seconds', 60)}s", status.get("cadence_reason", "unknown"), "blue")
    with c[3]: card("Memory Runners", status.get("runners_in_memory", 0), "recent behavioural chains", "blue")
    with c[4]: card("API Mode", "SAFE", "no order/match projection", "green")

    st.markdown(
        """
        <div class="takeaway">
        <b>Operator takeaway:</b> v16.3 watches near-miss runners instead of throwing them away immediately.
        Strong movement, spread compression, liquidity growth and sweet-zone timing move a runner into the hotlist.
        The scanner then shortens its next sleep interval selectively, rather than hammering every market like a maniac with broadband.
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### Hotlist runners")
    if hot is None or hot.empty:
        st.info("No hotlist runners yet. That can be normal when markets are quiet or liquidity is poor.")
    else:
        cols = [c for c in [
            "watch_tier", "watch_score", "event_name", "market_name", "runner_name",
            "minutes_to_start", "best_back", "best_lay", "spread_ticks",
            "one_scan_momentum_ticks", "memory_momentum_ticks", "momentum_velocity_ticks_per_min",
            "pressure_ratio", "total_matched", "positive_reasons"
        ] if c in hot.columns]
        st.dataframe(hot[cols].head(100), hide_index=True)

    st.markdown("### Candidate memory")
    if memory is None or memory.empty:
        st.caption("No memory rows generated yet.")
    else:
        cols = [c for c in [
            "watch_tier", "watch_score", "event_name", "runner_name", "minutes_to_start",
            "best_back", "spread_ticks", "memory_points", "memory_momentum_ticks",
            "spread_compression_ticks", "liquidity_growth", "positive_reasons"
        ] if c in memory.columns]
        st.dataframe(memory[cols].head(200), hide_index=True)
'''
        text = text.replace("\ndef health_tab(tel: Dict[str, Any]) -> None:\n", "\n" + insertion + "\n\ndef health_tab(tel: Dict[str, Any]) -> None:\n")

    old_tabs = 'tabs = st.tabs(["Executive Summary", "Paper Trading", "Scanner Intelligence", "Regional Analysis", "Compliance & Health"])'
    new_tabs = 'tabs = st.tabs(["Executive Summary", "Paper Trading", "Scanner Intelligence", "Hotlist Intelligence", "Regional Analysis", "Compliance & Health"])'
    if old_tabs in text:
        text = text.replace(old_tabs, new_tabs)

    old_block = '    with tabs[3]:\n        regional_tab(tel)\n    with tabs[4]:\n        health_tab(tel)\n'
    new_block = '    with tabs[3]:\n        hotlist_tab()\n    with tabs[4]:\n        regional_tab(tel)\n    with tabs[5]:\n        health_tab(tel)\n'
    if old_block in text:
        text = text.replace(old_block, new_block)

    path.write_text(text, encoding="utf-8")


def main() -> None:
    print("Applying v16.3 Hotlist Timing Scanner...")
    copy_payload("Engines/hotlist_scanner_intelligence_v16_3.py")
    patch_config()
    patch_scanner()
    patch_dashboard()
    print(f"Backup created at: {BACKUP}")
    print("v16.3 patch applied.")
    print("Run Verify_v16_3.bat then Start_Command_Centre.bat")


if __name__ == "__main__":
    main()
