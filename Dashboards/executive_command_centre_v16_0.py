
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
REPORTS = ROOT / "Reports"
LOGS = ROOT / "Logs"
EXPORTS.mkdir(exist_ok=True)
REPORTS.mkdir(exist_ok=True)
LOGS.mkdir(exist_ok=True)

REGISTRY_PATH = EXPORTS / "command_centre_engine_registry_v16_0.json"
ACTIVITY_LOG = LOGS / "command_centre_activity_v16_0.log"

st.set_page_config(page_title="Betfair Executive Command Centre", page_icon="🐎", layout="wide")

ENGINE_DEFINITIONS = [
    {
        "key": "scanner",
        "label": "Market Scanner Engine",
        "description": "Collects live market snapshots and candidates.",
        "command": [sys.executable, "betfair_edge_bot.py"],
        "kind": "process",
        "safe_stop": True,
        "critical": True,
    },
    {
        "key": "health_check",
        "label": "Health Check",
        "description": "Runs syntax, file, structure and data-health checks.",
        "command": [sys.executable, "Verify_v15_0.py"],
        "kind": "oneshot",
        "safe_stop": False,
        "critical": False,
    },
    {
        "key": "trade_replay",
        "label": "Trade Replay Engine",
        "description": "Rebuilds replay/archetype outputs from stored data.",
        "command": [sys.executable, "Run_v14_3_Behavioural_Replay.bat"],
        "kind": "oneshot_bat",
        "safe_stop": False,
        "critical": False,
    },
    {
        "key": "market_summary",
        "label": "Market Summary",
        "description": "Rebuilds confidence, execution and paper visibility summaries.",
        "command": [sys.executable, "Engines/paper_trade_visibility_bridge_v14_9.py"],
        "kind": "oneshot",
        "safe_stop": False,
        "critical": False,
    },
    {
        "key": "regional_collection",
        "label": "Regional Collection",
        "description": "Rebuilds regional AUS/UK research outputs where available.",
        "command": [sys.executable, "run_v14_2_regional_collection_mode.bat"],
        "kind": "oneshot_bat",
        "safe_stop": False,
        "critical": False,
    },
    {
        "key": "adaptive_paper",
        "label": "Adaptive Paper Trader",
        "description": "Rebuilds adaptive simulated paper trading outputs.",
        "command": [sys.executable, "Run_v14_6_Adaptive_Live_Paper_Trading.bat"],
        "kind": "oneshot_bat",
        "safe_stop": False,
        "critical": False,
    },
]

def log(msg: str) -> None:
    stamp = datetime.now(timezone.utc).isoformat()
    try:
        ACTIVITY_LOG.write_text((ACTIVITY_LOG.read_text(encoding="utf-8") if ACTIVITY_LOG.exists() else "") + f"{stamp} {msg}\n", encoding="utf-8")
    except Exception:
        pass

def load_registry() -> Dict:
    if REGISTRY_PATH.exists():
        try:
            return json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}

def save_registry(reg: Dict) -> None:
    reg["updated_utc"] = datetime.now(timezone.utc).isoformat()
    REGISTRY_PATH.write_text(json.dumps(reg, indent=2), encoding="utf-8")

def pid_is_running(pid: Optional[int]) -> bool:
    if not pid:
        return False
    try:
        os.kill(int(pid), 0)
        return True
    except Exception:
        # On Windows os.kill(pid, 0) is unreliable for non-child processes.
        try:
            result = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}"], capture_output=True, text=True, timeout=5)
            return str(pid) in result.stdout
        except Exception:
            return False

def engine_status(engine: Dict, reg: Dict) -> str:
    info = reg.get(engine["key"], {})
    pid = info.get("pid")
    if engine["kind"] == "process":
        return "RUNNING" if pid_is_running(pid) else "STOPPED"
    last_rc = info.get("last_returncode")
    if last_rc == 0:
        return "READY"
    if last_rc not in (None, 0):
        return "ERROR"
    return "STOPPED"

def run_command(engine: Dict) -> Dict:
    cmd = engine["command"]
    kind = engine["kind"]
    if kind.endswith("_bat"):
        # Older entries may store .bat inside the command list. Run through cmd.exe safely.
        bat = cmd[-1]
        if not Path(ROOT / bat).exists():
            return {"error": f"Missing launcher: {bat}", "returncode": 2}
        proc = subprocess.Popen(["cmd", "/c", bat], cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"pid": proc.pid, "started_utc": datetime.now(timezone.utc).isoformat(), "returncode": None}
    if kind == "oneshot":
        try:
            proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=90)
            out = (proc.stdout or "")[-4000:]
            err = (proc.stderr or "")[-4000:]
            return {"last_returncode": proc.returncode, "last_stdout": out, "last_stderr": err, "last_run_utc": datetime.now(timezone.utc).isoformat()}
        except Exception as e:
            return {"last_returncode": 1, "last_stderr": repr(e), "last_run_utc": datetime.now(timezone.utc).isoformat()}
    # long-running Python process
    if not Path(ROOT / cmd[-1]).exists():
        return {"error": f"Missing script: {cmd[-1]}", "returncode": 2}
    proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return {"pid": proc.pid, "started_utc": datetime.now(timezone.utc).isoformat(), "returncode": None}

def stop_engine(engine: Dict, reg: Dict) -> Dict:
    info = reg.get(engine["key"], {})
    pid = info.get("pid")
    if not pid:
        return {"stopped_utc": datetime.now(timezone.utc).isoformat(), "note": "No PID recorded."}
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, text=True, timeout=10)
        return {"pid": None, "stopped_utc": datetime.now(timezone.utc).isoformat(), "note": f"Stopped PID {pid}"}
    except Exception as e:
        return {"note": f"Stop failed: {e}", "pid": pid}

def read_csv_any(names: List[str]) -> pd.DataFrame:
    paths = []
    for name in names:
        paths += [ROOT / name, EXPORTS / name, ROOT / "Reports" / name, ROOT / "Data" / name]
    for p in paths:
        if p.exists():
            try:
                return pd.read_csv(p)
            except Exception:
                pass
    return pd.DataFrame()

def read_json_any(names: List[str]) -> Dict:
    paths = []
    for name in names:
        paths += [ROOT / name, EXPORTS / name, ROOT / "Reports" / name, ROOT / "Core" / "State" / name]
    for p in paths:
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                pass
    return {}

def money(v) -> str:
    try:
        return f"£{float(v):,.2f}"
    except Exception:
        return "£0.00"

def pct(v) -> str:
    try:
        return f"{float(v):.1f}%"
    except Exception:
        return "0.0%"

def status_badge(status: str) -> str:
    if status == "RUNNING":
        return "🟢 RUNNING"
    if status == "READY":
        return "🔵 READY"
    if status == "ERROR":
        return "🟠 ERROR"
    return "🔴 STOPPED"

def render_engine_controls():
    reg = load_registry()
    st.sidebar.title("🐎 Betfair")
    st.sidebar.caption("Executive Command Centre v16.0.2")
    st.sidebar.divider()
    st.sidebar.subheader("Engine Controls")
    for engine in ENGINE_DEFINITIONS:
        status = engine_status(engine, reg)
        st.sidebar.markdown(f"**{status_badge(status)}**")
        st.sidebar.caption(f"{engine['label']}  \n{engine['description']}")
        c1, c2 = st.sidebar.columns(2)
        if c1.button("Start / Run", key=f"start_{engine['key']}", use_container_width=True):
            if status == "RUNNING" and engine["kind"] == "process":
                st.sidebar.warning("Already running.")
            else:
                result = run_command(engine)
                reg[engine["key"]] = {**reg.get(engine["key"], {}), **result, "label": engine["label"]}
                save_registry(reg)
                log(f"START {engine['key']} {result}")
                st.rerun()
        if c2.button("Stop", key=f"stop_{engine['key']}", use_container_width=True, disabled=not engine.get("safe_stop", False)):
            result = stop_engine(engine, reg)
            reg[engine["key"]] = {**reg.get(engine["key"], {}), **result, "label": engine["label"]}
            save_registry(reg)
            log(f"STOP {engine['key']} {result}")
            st.rerun()
        st.sidebar.divider()
    if st.sidebar.button("Clear stale scanner lock", use_container_width=True):
        lock = ROOT / ".betfair_scanner_v14_7.lock"
        if lock.exists():
            lock.unlink()
            st.sidebar.success("Scanner lock cleared.")
            log("CLEARED scanner lock")
        else:
            st.sidebar.info("No scanner lock found.")

def render_exec_summary():
    conf = read_csv_any(["behavioural_confidence_summary_v14_4.csv"])
    exec_sum = read_csv_any(["adaptive_execution_summary_v14_8.csv"])
    paper_sum = read_csv_any(["paper_trade_visibility_summary_v14_9.csv"])
    compliance = read_json_any(["api_compliance_status_v14_7.json"])
    regional = read_csv_any(["regional_rejection_summary.csv", "regional_rejection_summary_v14_2.csv"])

    st.title("🐎 Betfair Executive Research Command Centre")
    st.caption("Research-only command centre. No live betting. No Betfair order placement.")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Compliance", compliance.get("compliance_status", "UNKNOWN"))
    if not paper_sum.empty and "profit" in paper_sum.columns:
        k2.metric("Visible Paper/Replay P&L", money(pd.to_numeric(paper_sum["profit"], errors="coerce").sum()))
        k3.metric("Visible Trade Rows", int(pd.to_numeric(paper_sum.get("trades", 0), errors="coerce").sum()))
    else:
        k2.metric("Visible Paper/Replay P&L", "No data")
        k3.metric("Visible Trade Rows", "No data")
    if not conf.empty and "avg_confidence" in conf.columns:
        best = conf.sort_values("avg_confidence", ascending=False).iloc[0]
        k4.metric("Best Archetype", str(best.get("behavioural_archetype", "Unknown")))
    else:
        k4.metric("Best Archetype", "No data")

    st.subheader("Current conclusion")
    if not conf.empty and "behavioural_archetype" in conf.columns:
        best_arch = conf.sort_values(conf.columns[1] if "avg_confidence" not in conf.columns else "avg_confidence", ascending=False).iloc[0]
        st.success(f"Highest-quality behavioural pattern currently appears to be **{best_arch.get('behavioural_archetype', 'unknown')}**. Use this as research priority, not live-betting permission. The lawyers and common sense both insist.")
    else:
        st.info("Confidence data not found yet. Run Market Summary / confidence rebuild.")

    if not paper_sum.empty:
        st.subheader("Strategy performance summary")
        cols = [c for c in ["source", "mode", "strategy", "trades", "profit", "roi_percent", "hit_rate_percent", "avg_confidence"] if c in paper_sum.columns]
        st.dataframe(paper_sum[cols].sort_values("profit", ascending=False) if "profit" in cols else paper_sum[cols], use_container_width=True, hide_index=True)
    else:
        st.warning("No unified paper-trade visibility summary found yet. Run Market Summary.")

def render_paper_trades():
    st.header("Paper Trading Monitor")
    detail = read_csv_any(["paper_trade_visibility_detail_v14_9.csv"])
    if detail.empty:
        st.warning("No paper-trade visibility detail found. Run the Market Summary button.")
        return

    for c in ["profit", "stake", "entry_price", "exit_price", "confidence_score"]:
        if c in detail.columns:
            detail[c] = pd.to_numeric(detail[c], errors="coerce")

    open_mask = detail.get("result", pd.Series([""]*len(detail))).astype(str).str.upper().eq("OPEN")
    live_mask = detail.get("mode", pd.Series([""]*len(detail))).astype(str).str.contains("LIVE", case=False, na=False)

    st.subheader("Open paper trades")
    open_trades = detail[open_mask | (live_mask & detail.get("closed_time_utc", pd.Series([""]*len(detail))).fillna("").astype(str).eq(""))].copy()
    if open_trades.empty:
        st.info("No open paper trades visible. This may be correct if scanner has not opened any current-session paper trades.")
    else:
        cols = [c for c in ["opened_time_utc", "event_name", "market_name", "runner_name", "strategy", "entry_price", "stake", "confidence_score", "behavioural_archetype", "market_regime", "result"] if c in open_trades.columns]
        st.dataframe(open_trades[cols].tail(50), use_container_width=True, hide_index=True)

    st.subheader("Closed / replay-simulated paper trades")
    closed = detail[~open_mask].copy()
    cols = [c for c in ["opened_time_utc", "closed_time_utc", "source", "mode", "event_name", "runner_name", "strategy", "entry_price", "exit_price", "stake", "profit", "result", "confidence_score", "behavioural_archetype"] if c in closed.columns]
    if closed.empty:
        st.info("No closed/replay trades visible yet.")
    else:
        st.dataframe(closed[cols].sort_values("opened_time_utc", ascending=False, na_position="last").head(250), use_container_width=True, hide_index=True)

def render_health():
    st.header("System Health")
    files = {
        "Database": ROOT / "betfair_trading_lab.db",
        "Scanner": ROOT / "betfair_edge_bot.py",
        "Paper visibility detail": EXPORTS / "paper_trade_visibility_detail_v14_9.csv",
        "Paper visibility summary": EXPORTS / "paper_trade_visibility_summary_v14_9.csv",
        "Compliance status": EXPORTS / "api_compliance_status_v14_7.json",
        "Engine registry": REGISTRY_PATH,
        "Scanner lock": ROOT / ".betfair_scanner_v14_7.lock",
    }
    rows = []
    now = time.time()
    for name, path in files.items():
        rows.append({
            "item": name,
            "exists": path.exists(),
            "path": str(path),
            "age_minutes": round((now - path.stat().st_mtime) / 60, 1) if path.exists() else None,
            "size_kb": round(path.stat().st_size / 1024, 1) if path.exists() and path.is_file() else None,
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.subheader("Recent command-centre activity")
    if ACTIVITY_LOG.exists():
        st.code("\n".join(ACTIVITY_LOG.read_text(encoding="utf-8", errors="replace").splitlines()[-80:]))
    else:
        st.info("No activity log yet.")

def main():
    render_engine_controls()
    tabs = st.tabs(["Executive Summary", "Paper Trading", "Market Intelligence", "Regional Analysis", "Compliance & Health"])
    with tabs[0]:
        render_exec_summary()
    with tabs[1]:
        render_paper_trades()
    with tabs[2]:
        st.header("Market Intelligence")
        conf = read_csv_any(["behavioural_confidence_summary_v14_4.csv"])
        if conf.empty:
            st.info("No confidence summary found.")
        else:
            st.dataframe(conf, use_container_width=True, hide_index=True)
    with tabs[3]:
        st.header("Regional Analysis")
        reg = read_csv_any(["regional_research_candidates.csv"])
        rej = read_csv_any(["regional_rejection_summary.csv"])
        if not reg.empty:
            st.subheader("Regional research candidates")
            st.dataframe(reg.head(300), use_container_width=True, hide_index=True)
        if not rej.empty:
            st.subheader("Regional rejection summary")
            st.dataframe(rej, use_container_width=True, hide_index=True)
        if reg.empty and rej.empty:
            st.info("No regional data found.")
    with tabs[4]:
        render_health()

if __name__ == "__main__":
    main()
