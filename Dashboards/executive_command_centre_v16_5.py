from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
LOGS = ROOT / "Logs"
STATE_DIR = ROOT / "Core" / "State"
for p in (EXPORTS, LOGS, STATE_DIR):
    p.mkdir(parents=True, exist_ok=True)

TASK_STATE = STATE_DIR / "command_centre_task_state_v16_3_1.json"

try:
    from Engines.scanner_supervisor_v16_2 import (
        get_status as supervisor_status,
        supervise_once as supervisor_once,
        start_scanner,
        stop_scanner,
    )
except Exception:
    supervisor_status = None
    supervisor_once = None
    start_scanner = None
    stop_scanner = None

try:
    from Engines.scanner_telemetry_v16_2_1 import build_scanner_telemetry
except Exception:
    build_scanner_telemetry = None

try:
    from Engines.hotlist_scanner_intelligence_v16_3 import build_hotlist_summary
except Exception:
    build_hotlist_summary = None

try:
    from Engines.trade_settlement_supervisor_v16_4 import run_settlement_sweep
except Exception:
    run_settlement_sweep = None

try:
    from Engines.behavioural_watchlist_v16_5 import load_watchlist_outputs
except Exception:
    load_watchlist_outputs = None

st.set_page_config(
    page_title="Betfair Executive Command Centre",
    page_icon="🐎",
    layout="wide",
    initial_sidebar_state="expanded",
)


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_json(path: Path) -> Dict[str, Any]:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def read_csv(path: Path) -> pd.DataFrame:
    try:
        if path.exists():
            return pd.read_csv(path)
    except Exception:
        pass
    return pd.DataFrame()


def find_file(name: str) -> Path | None:
    candidates = [ROOT / name, EXPORTS / name, ROOT / "Reports" / name, ROOT / "Data" / name]
    for p in candidates:
        if p.exists():
            return p
    return None


def _safe_log_slug(label: str) -> str:
    cleaned = "".join(ch.lower() if ch.isalnum() else "_" for ch in str(label))
    while "__" in cleaned:
        cleaned = cleaned.replace("__", "_")
    return cleaned.strip("_") or "task"


def command_log_path(label: str) -> Path:
    return LOGS / f"command_centre_{_safe_log_slug(label)}.log"


def load_task_state() -> Dict[str, Any]:
    try:
        if TASK_STATE.exists():
            return json.loads(TASK_STATE.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {"tasks": {}}


def save_task_state(state: Dict[str, Any]) -> None:
    try:
        state["updated_utc"] = now_utc()
        TASK_STATE.write_text(json.dumps(state, indent=2, default=str), encoding="utf-8")
    except Exception:
        pass


def update_task_state(label: str, **fields: Any) -> None:
    state = load_task_state()
    tasks = state.setdefault("tasks", {})
    key = _safe_log_slug(label)
    current = tasks.setdefault(key, {"label": label})
    current.update(fields)
    current["label"] = label
    current["last_update_utc"] = now_utc()
    save_task_state(state)


def read_log_tail(path: Path, lines: int = 120) -> str:
    try:
        if not path.exists():
            return "Log file does not exist yet. Run the task first, then refresh. Yes, logs also demand rituals now."
        text_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        return "\n".join(text_lines[-lines:]) if text_lines else "Log file exists but is empty."
    except Exception as exc:
        return f"Could not read log: {exc}"


def list_command_logs() -> List[Path]:
    try:
        return sorted(LOGS.glob("command_centre_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    except Exception:
        return []


def select_log(path: Path | str, label: str = "Selected log") -> None:
    path = Path(path)
    st.session_state["selected_log"] = str(path)
    st.session_state["selected_log_label"] = label
    try:
        st.toast(f"Loaded {label}. Open the Logs tab or scroll to the log preview.")
    except Exception:
        pass


def run_background(label: str, command: List[str]) -> Dict[str, Any]:
    log_path = command_log_path(label)
    try:
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"\n{now_utc()} START {' '.join(command)}\n")
            proc = subprocess.Popen(command, cwd=str(ROOT), stdout=log, stderr=log, shell=False)
        update_task_state(label, status="RUNNING", pid=proc.pid, started_utc=now_utc(), finished_utc=None, log=str(log_path), command=command, last_error="")
        return {"ok": True, "log": str(log_path), "pid": proc.pid}
    except Exception as exc:
        update_task_state(label, status="ERROR", pid=None, finished_utc=now_utc(), log=str(log_path), command=command, last_error=str(exc))
        return {"ok": False, "error": str(exc), "log": str(log_path)}


def css() -> None:
    st.markdown(
        """
        <style>
        :root{
          --bg:#050b12; --panel:#0f1a2a; --panel2:#132235; --panel3:#182b42;
          --line:#34516f; --text:#f2f7ff; --muted:#b8c7d9; --dim:#8ba2b8;
          --green:#22e07a; --red:#ff4b5c; --amber:#ffb020; --blue:#35c7ff; --purple:#b572ff;
        }
        .stApp{background:radial-gradient(circle at top left,#10243b 0,#07111f 38%,#020817 100%) !important;color:var(--text) !important;}
        [data-testid="stSidebar"]{background:linear-gradient(180deg,#071322,#040916) !important;border-right:1px solid #263e56 !important;}
        [data-testid="stSidebar"] *{color:#e8f2ff !important;}
        [data-testid="stHeader"]{background:rgba(2,8,23,.65) !important;}
        .block-container{padding-top:1.4rem;padding-bottom:2rem;max-width:1500px;}
        h1,h2,h3{color:#ffffff !important;letter-spacing:-.03em;}
        p,span,div{font-size:15px;}
        .top-tabs button, [data-baseweb="tab"]{color:#dbeafe !important;font-weight:800 !important;border-radius:12px 12px 0 0 !important;padding:12px 16px !important;background:rgba(15,26,42,.58) !important;border:1px solid rgba(52,81,111,.45) !important;margin-right:6px !important;}
        [data-baseweb="tab"][aria-selected="true"]{color:#ffffff !important;background:linear-gradient(180deg,rgba(59,130,246,.28),rgba(15,26,42,.95)) !important;border-color:#60a5fa !important;box-shadow:0 0 18px rgba(53,199,255,.25) !important;}
        [data-baseweb="tab-highlight"]{background:#35c7ff !important;height:4px !important;}
        .card{background:linear-gradient(180deg,rgba(19,34,53,.98),rgba(10,20,34,.98));border:1px solid var(--line);border-radius:18px;padding:18px;box-shadow:0 18px 40px rgba(0,0,0,.30);height:100%;}
        .card-glow{box-shadow:0 0 0 1px rgba(53,199,255,.08),0 18px 40px rgba(0,0,0,.35);}
        .label{font-size:.78rem;text-transform:uppercase;letter-spacing:.09em;color:var(--muted);font-weight:800;}
        .big{font-size:2.05rem;font-weight:900;color:#fff;line-height:1.1;margin-top:6px;}
        .sub{font-size:.86rem;color:var(--muted);margin-top:8px;line-height:1.35;}
        .green{color:var(--green)!important}.red{color:var(--red)!important}.amber{color:var(--amber)!important}.blue{color:var(--blue)!important}.purple{color:var(--purple)!important}
        .pill{display:inline-block;border-radius:999px;padding:5px 11px;font-weight:900;font-size:.74rem;border:1px solid rgba(255,255,255,.18);margin-bottom:7px;}
        .pill-green{background:rgba(34,224,122,.15);color:#75f0ad;border-color:rgba(34,224,122,.55)}
        .pill-red{background:rgba(255,75,92,.13);color:#ff99a4;border-color:rgba(255,75,92,.55)}
        .pill-amber{background:rgba(255,176,32,.15);color:#ffd27a;border-color:rgba(255,176,32,.6)}
        .pill-blue{background:rgba(53,199,255,.14);color:#9de8ff;border-color:rgba(53,199,255,.55)}
        .engine-card{background:rgba(15,26,42,.96);border:1px solid #304861;border-radius:15px;padding:13px;margin:10px 0;}
        .engine-title{font-weight:900;color:#fff;font-size:.98rem;}
        .engine-desc{color:#b8c7d9;font-size:.82rem;line-height:1.35;margin-top:4px;}
        .scanner-live{background:linear-gradient(135deg,rgba(34,224,122,.15),rgba(53,199,255,.10));border:1px solid rgba(34,224,122,.40);border-radius:18px;padding:18px;margin:10px 0 20px 0;}
        .scanner-dead{background:linear-gradient(135deg,rgba(255,75,92,.15),rgba(255,176,32,.10));border:1px solid rgba(255,75,92,.45);border-radius:18px;padding:18px;margin:10px 0 20px 0;}
        .takeaway{background:rgba(15,26,42,.92);border:1px solid #34516f;border-radius:16px;padding:16px;margin:16px 0;color:#eaf4ff;}
        .takeaway b{color:#fff;}
        .stButton>button{background:#132235!important;color:#f3f8ff!important;border:1px solid #466986!important;border-radius:11px!important;font-weight:850!important;padding:.5rem .9rem!important;}
        .stButton>button:hover{background:#1a3654!important;border-color:#35c7ff!important;box-shadow:0 0 12px rgba(53,199,255,.25)!important;}
        div[data-testid="stMetric"]{background:linear-gradient(180deg,rgba(19,34,53,.96),rgba(9,19,32,.96));border:1px solid #34516f;border-radius:16px;padding:14px;}
        div[data-testid="stMetricLabel"]{color:#c7d7ea!important;font-weight:750!important;}
        div[data-testid="stMetricValue"]{color:#ffffff!important;font-weight:900!important;}
        .stDataFrame{border:1px solid #34516f!important;border-radius:14px!important;overflow:hidden!important;background:#0f1a2a!important;}
        .dataframe tbody tr:nth-child(even){background:#0f1a2a!important;}
        .dataframe tbody tr:nth-child(odd){background:#132235!important;}
        .dataframe th{background:#1a3654!important;color:white!important;}
        .dataframe td{color:#e8f2ff!important;}
        .small-note{color:#9fb4c9;font-size:.82rem;}
        </style>
        """,
        unsafe_allow_html=True,
    )


def card(label: str, value: Any, sub: str = "", colour: str = "") -> None:
    value_html = f'<div class="big {colour}">{value}</div>' if colour else f'<div class="big">{value}</div>'
    st.markdown(f'<div class="card card-glow"><div class="label">{label}</div>{value_html}<div class="sub">{sub}</div></div>', unsafe_allow_html=True)


def badge_class(status: str) -> str:
    s = str(status).upper()
    if "RUN" in s or "OK" in s or "GOOD" in s:
        return "pill-green"
    if "STOP" in s or "FAIL" in s or "ERROR" in s:
        return "pill-red"
    if "LOCK" in s or "WARN" in s or "STALE" in s:
        return "pill-amber"
    return "pill-blue"


def get_telemetry() -> Dict[str, Any]:
    if supervisor_once:
        try:
            supervisor_once()
        except Exception:
            pass
    if build_scanner_telemetry:
        try:
            return build_scanner_telemetry()
        except Exception as exc:
            return {"scanner_running": False, "scanner_health": "ERROR", "last_error": str(exc)}
    return read_json(EXPORTS / "scanner_telemetry_status_v16_2_1.json") or {"scanner_running": False, "scanner_health": "NO_TELEMETRY"}




def get_watchlist_outputs() -> tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    if load_watchlist_outputs is None:
        return pd.DataFrame(), pd.DataFrame(), {"status": "MODULE_MISSING"}
    try:
        return load_watchlist_outputs()
    except Exception as exc:
        return pd.DataFrame(), pd.DataFrame(), {"status": "ERROR", "error": str(exc)}


def compact_race_radar_panel(radar: pd.DataFrame, status: Dict[str, Any]) -> None:
    st.sidebar.markdown("### Race Radar v16.5")
    if radar is None or radar.empty:
        st.sidebar.caption("No Race Radar rows yet. Let the scanner gather fresh snapshots.")
        return
    view = radar.copy()
    if "minutes_to_start" in view.columns:
        view["minutes_to_start"] = pd.to_numeric(view["minutes_to_start"], errors="coerce")
        view = view.sort_values("minutes_to_start", ascending=True)
    for _, row in view.head(8).iterrows():
        priority = str(row.get("scanner_priority", "LOW"))
        pill = "pill-green" if priority == "HIGH" else "pill-amber" if priority in {"HOTLIST", "WATCH"} else "pill-blue"
        mode = str(row.get("execution_mode", "RESEARCH_ONLY"))
        mode_class = "pill-green" if mode == "PAPER_ELIGIBLE" else "pill-blue"
        html = f"""
            <div class="engine-card">
              <span class="pill {pill}">{priority}</span> <span class="pill {mode_class}">{mode}</span>
              <div class="engine-title">{row.get('event_name','')}</div>
              <div class="engine-desc">
                Starts in <b>{float(row.get('minutes_to_start', 999)):.1f}m</b> - {row.get('market_region','UNKNOWN')}<br>
                Watched: <b>{int(row.get('watched_runners',0) or 0)}</b> - Hot: <b>{int(row.get('hotlist_runners',0) or 0)}</b> - Candidates: <b>{int(row.get('entry_candidates',0) or 0)}</b><br>
                Top: <b>{row.get('top_runner','')}</b> ({float(row.get('top_behaviour_score',0) or 0):.1f})
              </div>
            </div>
            """
        st.sidebar.markdown(html, unsafe_allow_html=True)


def race_radar_tab() -> None:
    st.markdown("## Race Radar v16.5")
    st.caption("Behavioural continuity, watched runners and upcoming races ordered by time-to-start. Research/paper-only. No live betting.")
    watch, radar, status = get_watchlist_outputs()

    c = st.columns(5)
    with c[0]: card("Radar Races", status.get("race_radar_rows", 0), "upcoming observed markets", "blue")
    with c[1]: card("Watched Runners", status.get("watch_rows", 0), "continuity watch", "amber")
    with c[2]: card("Hot Watch", status.get("hot_watch_rows", 0), "promoted runners", "green" if int(status.get("hot_watch_rows",0) or 0) else "amber")
    with c[3]: card("Entry Candidates", status.get("entry_candidate_rows", 0), "highest state", "green" if int(status.get("entry_candidate_rows",0) or 0) else "amber")
    with c[4]: card("Research Only", status.get("research_only_rows", 0), "non UK/IE rows", "blue")

    if status.get("status") not in {"OK", None}:
        st.warning(f"Watchlist status: {status.get('status')} {status.get('error','')}")

    st.markdown("### Upcoming races")
    if radar is None or radar.empty:
        st.info("No Race Radar rows yet. Start the scanner and refresh after at least a couple of scans.")
    else:
        cols = [c for c in ["minutes_to_start", "market_region", "execution_mode", "scanner_priority", "event_name", "market_name", "runners_seen", "watched_runners", "hotlist_runners", "entry_candidates", "top_runner", "top_behaviour_score", "latest_total_matched"] if c in radar.columns]
        st.dataframe(radar[cols].head(50), hide_index=True)

    st.markdown("### Behavioural watchlist")
    if watch is None or watch.empty:
        st.caption("No behavioural watchlist rows yet.")
    else:
        cols = [c for c in ["behaviour_state", "scanner_priority", "behaviour_score", "market_region", "event_name", "runner_name", "minutes_to_start", "best_back", "best_lay", "spread_ticks", "one_scan_momentum_ticks", "memory_momentum_ticks", "momentum_velocity_ticks_per_min", "liquidity_growth", "positive_reasons", "risk_reasons"] if c in watch.columns]
        st.dataframe(watch[cols].head(200), hide_index=True)

def sidebar_engine_controls(tel: Dict[str, Any]) -> None:
    st.sidebar.markdown("### 🐎 BETFAIR")
    st.sidebar.caption("Research Platform • Command Centre")
    st.sidebar.caption("v16.5 clean rebuild")
    st.sidebar.markdown("---")
    st.sidebar.markdown("### Engine Controls")

    running = bool(tel.get("scanner_running"))
    status_text = "RUNNING" if running else str(tel.get("scanner_health", "STOPPED"))
    pill = badge_class(status_text)
    st.sidebar.markdown(
        f"""
        <div class="engine-card">
          <span class="pill {pill}">{status_text}</span>
          <div class="engine-title">Market Scanner Engine</div>
          <div class="engine-desc">Always-on supervised live market scanner.<br>
          Last scan: <b>{tel.get('last_scan_age_text','unknown')}</b><br>
          Markets: <b>{tel.get('markets_found',0)}</b> • Candidates: <b>{tel.get('candidates_found',0)}</b></div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    c1, c2 = st.sidebar.columns(2)
    with c1:
        if st.button("Restart", key="restart_scanner"):
            if stop_scanner:
                stop_scanner("dashboard_restart")
            if start_scanner:
                start_scanner("dashboard_restart")
            st.rerun()
    with c2:
        if st.button("Emergency Stop", key="stop_scanner"):
            if stop_scanner:
                stop_scanner("dashboard_emergency_stop")
            st.rerun()

    watch, radar, watch_status = get_watchlist_outputs()
    compact_race_radar_panel(radar, watch_status)

    engines = [
        ("market_summary", "Market Summary", "Rebuild confidence, execution and paper visibility outputs.", "READY", [sys.executable, "Engines/paper_trade_visibility_bridge_v14_9.py"]),
        ("health", "Health Check", "Run verification and structure checks in the background.", "READY", [sys.executable, "Verify_v15_0.py"]),
        ("replay", "Trade Replay", "Rebuild replay/archetype research outputs.", "READY", ["cmd", "/c", "Run_v14_3_Behavioural_Replay.bat"]),
        ("regional", "Regional Analysis", "Rebuild regional collection outputs.", "READY", ["cmd", "/c", "run_v14_2_regional_collection_mode.bat"]),
        ("settlement", "Settlement Sweep", "Close stale finished-race paper trades and refresh settlement outputs.", "READY", [sys.executable, "Engines/trade_settlement_supervisor_v16_4.py"]),
    ]
    for key, title, desc, status, cmd in engines:
        st.sidebar.markdown(
            f"""
            <div class="engine-card">
              <span class="pill {badge_class(status)}">{status}</span>
              <div class="engine-title">{title}</div>
              <div class="engine-desc">{desc}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        b1, b2 = st.sidebar.columns(2)
        with b1:
            if st.button("Run", key=f"run_{key}"):
                res = run_background(title, cmd)
                select_log(res.get("log", command_log_path(title)), f"{title} log")
                if res.get("ok"):
                    st.sidebar.success(f"Started. PID {res.get('pid', '-')}")
                else:
                    st.sidebar.error(res.get("error", "Failed"))
        with b2:
            if st.button("View Log", key=f"log_{key}"):
                select_log(command_log_path(title), f"{title} log")
                st.sidebar.info("Log selected. Open the Logs tab or scroll down for preview.")

    selected_log = st.session_state.get("selected_log")
    if selected_log:
        st.sidebar.markdown("---")
        st.sidebar.markdown("### Selected Log")
        st.sidebar.caption(Path(selected_log).name)
        st.sidebar.code(read_log_tail(Path(selected_log), lines=8))

    st.sidebar.markdown("---")
    if st.sidebar.button("Refresh Dashboard", key="refresh_all"):
        st.rerun()


def executive_summary(tel: Dict[str, Any]) -> None:
    running = bool(tel.get("scanner_running"))
    live_class = "scanner-live" if running else "scanner-dead"
    headline = "Scanner is actively supervised and reporting telemetry." if running else "Scanner is not reporting as active."
    st.markdown(f'<div class="{live_class}"><div class="label">Live Scanner Telemetry</div><div class="big">{"🟢 RUNNING" if running else "🔴 NOT ACTIVE"}</div><div class="sub">{headline} Last scan: <b>{tel.get("last_scan_age_text", "unknown")}</b>. API mode remains safe. No live betting.</div></div>', unsafe_allow_html=True)

    c = st.columns(6)
    with c[0]: card("Markets Found", tel.get("markets_found", 0), "latest scan", "blue")
    with c[1]: card("Runners Seen", tel.get("runners_seen", 0), "latest scan", "blue")
    with c[2]: card("Candidates", tel.get("candidates_found", 0), "latest scan", "green" if int(tel.get("candidates_found") or 0) > 0 else "amber")
    with c[3]: card("Paper Opened", tel.get("paper_trades_opened", 0), "latest scan", "green")
    with c[4]: card("Visible P/L", f"£{float(tel.get('visible_profit', 0)):.2f}", "paper + replay visibility", "green" if float(tel.get("visible_profit", 0)) >= 0 else "red")
    with c[5]: card("Best Archetype", tel.get("best_archetype", "No data"), f"confidence {float(tel.get('best_confidence',0)):.1f}", "amber" if tel.get("best_archetype") == "No data" else "green")

    regions = tel.get("regions_found", "unknown")
    st.markdown(
        f"""
        <div class="takeaway">
        <b>Operator takeaway:</b> The command centre now surfaces scanner heartbeat, race/market scan counts and candidate flow directly on the front page. 
        Current regions: <b>{regions}</b>. Visible trades: <b>{tel.get('visible_trade_rows', 0)}</b>. Regional research rows: <b>{tel.get('regional_rows', 0)}</b>.
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### Scanner operational detail")
    d = {
        "Scanner health": tel.get("scanner_health", "UNKNOWN"),
        "Supervisor status": tel.get("scanner_status", "UNKNOWN"),
        "PID": tel.get("pid") or "-",
        "Lock file": "present" if tel.get("lock_exists") else "clear",
        "Last scan time": tel.get("last_scan_time", "unknown"),
        "Last scan age": tel.get("last_scan_age_text", "unknown"),
        "Regions": tel.get("regions_found", "unknown"),
        "Last error": tel.get("last_error", "") or "none",
    }
    st.dataframe(pd.DataFrame([{"Metric": k, "Value": v} for k, v in d.items()]), hide_index=True)


def paper_tab(tel: Dict[str, Any]) -> None:
    detail_path = find_file("paper_trade_visibility_detail_v14_9.csv")
    detail = read_csv(detail_path) if detail_path else pd.DataFrame()
    st.markdown("## Paper trading visibility")
    c = st.columns(4)
    with c[0]: card("Visible Rows", len(detail), "open + closed + replay", "blue")
    with c[1]: card("Open Trades", tel.get("open_rows", 0), "currently open", "amber")
    with c[2]: card("Closed / Replay", tel.get("closed_rows", 0), "completed or simulated", "green")
    with c[3]: card("Visible P/L", f"£{float(tel.get('visible_profit', 0)):.2f}", "all visible rows", "green" if float(tel.get("visible_profit",0)) >= 0 else "red")

    if detail.empty:
        st.info("No paper visibility detail found yet. Run Market Summary from the sidebar.")
        return
    result_col = "result" if "result" in detail.columns else None
    open_df = detail[detail[result_col].astype(str).str.upper().eq("OPEN")] if result_col else pd.DataFrame()
    closed_df = detail if open_df.empty else detail.drop(open_df.index)

    st.markdown("### Open paper trades")
    if open_df.empty:
        st.caption("No open scanner paper trades are currently visible. Replay-simulated trades appear below as closed/simulated evidence.")
    else:
        cols = [c for c in ["runner_name", "market_name", "mode", "strategy", "entry_price", "exit_price", "stake", "profit", "confidence_score", "opened_time_utc"] if c in open_df.columns]
        st.dataframe(open_df[cols].tail(50), hide_index=True)

    st.markdown("### Recently closed / replay-simulated paper trades")
    cols = [c for c in ["runner_name", "market_name", "mode", "strategy", "entry_price", "exit_price", "stake", "profit", "result", "confidence_score", "behavioural_archetype", "opened_time_utc"] if c in closed_df.columns]
    st.dataframe(closed_df[cols].tail(100), hide_index=True)


def intelligence_tab(tel: Dict[str, Any]) -> None:
    st.markdown("## Market intelligence")
    summary_path = find_file("behavioural_confidence_summary_v14_4.csv")
    conf = read_csv(summary_path) if summary_path else pd.DataFrame()
    if conf.empty:
        st.info("Confidence summary not found. Run Market Summary from the sidebar.")
        return
    st.markdown("### Behavioural confidence summary")
    st.dataframe(conf, hide_index=True)


def regional_tab(tel: Dict[str, Any]) -> None:
    st.markdown("## Regional analysis")
    c = st.columns(3)
    with c[0]: card("Regional Rows", tel.get("regional_rows", 0), "near-miss research", "blue")
    with c[1]: card("AUS Rows", tel.get("aus_rows", 0), "AUS collection", "amber")
    with c[2]: card("UK/IE Rows", tel.get("uk_ie_rows", 0), "UK/IE separation", "green")
    for fname, title in [("regional_rejection_summary.csv", "Regional rejection summary"), ("regional_market_quality_summary.csv", "Regional market quality"), ("regional_research_candidates.csv", "Regional research candidates")]:
        path = find_file(fname)
        df = read_csv(path) if path else pd.DataFrame()
        st.markdown(f"### {title}")
        if df.empty:
            st.caption(f"{fname} not found yet.")
        else:
            st.dataframe(df.head(100), hide_index=True)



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


def health_tab(tel: Dict[str, Any]) -> None:
    st.markdown("## Compliance & health")
    c = st.columns(4)
    with c[0]: card("Compliance", "OK", "research-only", "green")
    with c[1]: card("Live Betting", "OFF", "no Betfair order placement", "green")
    with c[2]: card("AUS Paper", "OFF", "unless explicitly enabled later", "green")
    with c[3]: card("Scanner Lock", "present" if tel.get("lock_exists") else "clear", "supervisor managed", "amber" if tel.get("lock_exists") else "green")
    st.markdown("### Scanner supervisor log")
    lines = tel.get("supervisor_log_tail", []) or []
    if lines:
        st.code("\n".join(lines[-20:]))
    else:
        st.caption("No scanner supervisor log lines found yet.")
    selected = st.session_state.get("selected_log")
    if selected:
        st.markdown("### Selected background task log")
        path = Path(selected)
        st.caption(str(path))
        st.code(read_log_tail(path, lines=100))


def logs_tab() -> None:
    st.markdown("## Command Centre Logs")
    st.caption("Logs are now shown directly here instead of being hidden in a different tab like some cursed filing cabinet.")

    state = load_task_state()
    tasks = state.get("tasks", {}) if isinstance(state, dict) else {}
    if tasks:
        rows = []
        for key, item in tasks.items():
            rows.append({
                "task": item.get("label", key),
                "status": item.get("status", "UNKNOWN"),
                "pid": item.get("pid"),
                "started_utc": item.get("started_utc"),
                "last_update_utc": item.get("last_update_utc"),
                "last_error": item.get("last_error", ""),
                "log": item.get("log", ""),
            })
        st.markdown("### Recent task state")
        st.dataframe(pd.DataFrame(rows), hide_index=True)
    else:
        st.info("No task state recorded yet. Run a sidebar task first.")

    logs = list_command_logs()
    st.markdown("### Available logs")
    if not logs:
        st.info("No command centre logs found yet.")
        return

    names = [p.name for p in logs]
    selected_name = st.selectbox("Choose a log", names, index=0, key="log_selectbox")
    selected_path = logs[names.index(selected_name)]

    c1, c2 = st.columns([1, 4])
    with c1:
        if st.button("Load selected log", key="load_selected_log"):
            select_log(selected_path, selected_name)
            st.rerun()
    with c2:
        st.caption(f"{selected_path} | size {selected_path.stat().st_size if selected_path.exists() else 0} bytes")

    current = Path(st.session_state.get("selected_log", str(selected_path)))
    st.markdown("### Log preview")
    st.caption(str(current))
    if st.button("Refresh log preview", key="refresh_log_preview"):
        st.rerun()
    st.code(read_log_tail(current, lines=180))


def render_selected_log_preview() -> None:
    selected = st.session_state.get("selected_log")
    if not selected:
        return
    path = Path(selected)
    label = st.session_state.get("selected_log_label", path.name)
    with st.expander(f"📜 Selected log preview: {label}", expanded=True):
        st.caption(str(path))
        st.code(read_log_tail(path, lines=80))


def main() -> None:
    css()
    tel = get_telemetry()
    sidebar_engine_controls(tel)

    st.markdown("# 🐎 Betfair Executive Research Command Centre v16.5")
    st.caption("Research-only. No live betting. No Betfair order placement. v16.5 adds Race Radar and behavioural continuity watchlist.")

    tabs = st.tabs(["Executive Summary", "Race Radar", "Paper Trading", "Scanner Intelligence", "Hotlist Intelligence", "Settlement", "Regional Analysis", "Compliance & Health", "Logs"])
    with tabs[0]:
        executive_summary(tel)
    with tabs[1]:
        race_radar_tab()
    with tabs[2]:
        paper_tab(tel)
    with tabs[3]:
        executive_summary(tel)
        latest = tel.get("recent_scan_runs", [])
        if latest:
            st.markdown("### Recent scanner runs")
            st.dataframe(pd.DataFrame(latest), hide_index=True)
    with tabs[4]:
        hotlist_tab()
    with tabs[5]:
        settlement_tab()
    with tabs[6]:
        regional_tab(tel)
    with tabs[7]:
        health_tab(tel)
    with tabs[8]:
        logs_tab()


if __name__ == "__main__":
    main()
