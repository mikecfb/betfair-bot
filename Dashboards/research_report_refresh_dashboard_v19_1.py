"""Streamlit dashboard for Research Report Refresh Orchestrator v19.1.

Permanent async fix:
- Buttons start refresh jobs using --start and return immediately.
- The dashboard reads JSON status/history instead of waiting for long report runs.
- Duplicate runs are prevented by the orchestrator lock file.
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

ROOT = Path.cwd()
EXPORT_DIR = ROOT / "Exports" / "ResearchReportRefreshOrchestrator_v19_1"
STATUS_JSON = EXPORT_DIR / "refresh_status_v19_1.json"
ASYNC_JOB_JSON = EXPORT_DIR / "refresh_async_job_v19_1.json"
LOCK_FILE = EXPORT_DIR / "refresh_orchestrator.lock"
HISTORY_CSV = EXPORT_DIR / "refresh_history_v19_1.csv"
ERRORS_CSV = EXPORT_DIR / "refresh_errors_v19_1.csv"
PLAIN_MD = EXPORT_DIR / "refresh_plain_english_report_v19_1.md"
ORCH = ROOT / "run_research_report_refresh_orchestrator_v19_1.py"
UK_TZ = ZoneInfo("Europe/London")

BUTTONS = [
    ("Refresh All", "all"),
    ("Refresh Stale Reports", "stale"),
    ("Refresh Live Shadow", "live_shadow"),
    ("Refresh Selectivity", "selectivity"),
    ("Refresh AUS", "aus"),
    ("Refresh Observation", "observation"),
]

st.set_page_config(page_title="Research Report Refresh Control", layout="wide")


def read_json(path: Path, default=None):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"error": str(exc)}
    return default if default is not None else {}


def pid_running(pid) -> bool:
    try:
        pid = int(pid)
    except Exception:
        return False
    if pid <= 0:
        return False
    try:
        proc = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=5)
        return str(pid) in (proc.stdout or "")
    except Exception:
        return False


def current_async_state(status: dict, async_job: dict, lock: dict) -> dict:
    state = status.get("async_job_state") if isinstance(status.get("async_job_state"), dict) else {}
    pid = (state.get("pid") if state else async_job.get("pid"))
    running = bool(state.get("running")) or bool(lock.get("pid_running")) or pid_running(pid)
    raw_mode = async_job.get("mode") or state.get("state") or "NO_ASYNC_JOB"
    if running:
        label = "RUNNING"
    elif raw_mode in {"ASYNC_REFRESH_START", "ASYNC_REFRESH_RUNNING"}:
        label = "ENDED_WITHOUT_COMPLETION_MARKER"
    elif raw_mode.startswith("ASYNC_REFRESH_"):
        label = raw_mode.replace("ASYNC_REFRESH_", "")
    else:
        label = str(raw_mode)
    return {"running": running, "label": label, "pid": pid, "raw_mode": raw_mode}


def to_uk_local(value):
    try:
        if value is None or str(value).strip() == "" or str(value).lower() == "nan":
            return ""
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(UK_TZ).strftime("%Y-%m-%d %H:%M:%S %Z")
    except Exception:
        return value


def decorate_time_columns(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    for col in list(df.columns):
        if col.endswith("_utc") or col in {"generated_utc", "started_utc", "finished_utc", "created_utc"}:
            df[col.replace("_utc", "_uk_local")] = df[col].apply(to_uk_local)
    return df


def read_csv(path: Path) -> pd.DataFrame:
    try:
        if path.exists() and path.stat().st_size > 0:
            return pd.read_csv(path)
    except Exception as exc:
        return pd.DataFrame([{"error": str(exc)}])
    return pd.DataFrame()


def quick_command(args: list[str], label: str) -> None:
    """Run only fast orchestrator commands from the dashboard.

    Refresh buttons use --start so Streamlit never waits for full downstream
    report completion. That is the entire point. We are not doing the 20-minute
    timeout circus again unless the computer union demands it.
    """
    if not ORCH.exists():
        st.error(f"Orchestrator runner not found: {ORCH}")
        return
    cmd = [sys.executable, str(ORCH)] + args
    try:
        proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=30)
    except subprocess.TimeoutExpired:
        st.error("The quick start command timed out after 30 seconds. This should not happen; run the command in PowerShell to inspect it.")
        return
    if proc.returncode == 0:
        st.success(label)
    else:
        st.error(f"Command failed with exit code {proc.returncode}.")
    with st.expander("Command output"):
        if proc.stdout:
            st.code((proc.stdout or "")[-8000:])
        if proc.stderr:
            st.code((proc.stderr or "")[-8000:])


def start_refresh(target: str) -> None:
    quick_command(["--start", target], f"Started {target} refresh in the background. Refresh this page to watch status.")


def write_status() -> None:
    quick_command(["--status"], "Status refreshed.")


st.title("Research Report Refresh Control v19.1")
st.caption("Async manual and stale-only refresh control for research reports. No scanner, strategy, DB or live betting actions.")
st.caption(f"Current UK local time: {datetime.now(UK_TZ).strftime('%Y-%m-%d %H:%M:%S %Z')}")

status = read_json(STATUS_JSON, {})
async_job = read_json(ASYNC_JOB_JSON, {})
lock = read_json(LOCK_FILE, {}) if LOCK_FILE.exists() else {}

async_state = current_async_state(status, async_job, lock)
running = bool(async_state.get("running"))
if running:
    st.warning("A refresh job appears to be genuinely running. Buttons are disabled to prevent duplicate jobs.")
    if lock:
        lock_display = dict(lock)
        if lock_display.get("created_utc"):
            lock_display["created_uk_local_display"] = to_uk_local(lock_display.get("created_utc"))
        st.json(lock_display)
elif LOCK_FILE.exists():
    st.warning("A stale lock file exists, but the original process is not running. Use Clear Stale Lock below. Software leaves crumbs. Naturally.")
    if lock:
        lock_display = dict(lock)
        if lock_display.get("created_utc"):
            lock_display["created_uk_local_display"] = to_uk_local(lock_display.get("created_utc"))
        st.json(lock_display)
elif async_state.get("label") == "ENDED_WITHOUT_COMPLETION_MARKER":
    st.info("The last async launch has ended and is no longer running, but it did not write a completion marker. This is now treated as NOT RUNNING.")
else:
    st.success("No refresh job is currently locked/running.")

cols = st.columns(5)
cols[0].metric("Success", status.get("success_count", 0))
cols[1].metric("Failures", status.get("failure_count", 0))
cols[2].metric("Skipped", status.get("skipped_count", 0))
cols[3].metric("Stale/Missing", status.get("stale_or_missing_reports_after_run", "?"))
cols[4].metric("Running", "YES" if running else "NO")
st.caption(f"Async lifecycle state: {async_state.get('label')}" )

st.subheader("Refresh Controls")
st.warning("These buttons start approved short-lived report scripts in a background process. Portfolio dashboard/server refresh is intentionally excluded until it has a true --once export mode.")
row1 = st.columns(3)
for i, (label, target) in enumerate(BUTTONS[:3]):
    if row1[i].button(label, use_container_width=True, disabled=running):
        start_refresh(target)
        st.rerun()
row2 = st.columns(4)
for i, (label, target) in enumerate(BUTTONS[3:]):
    if row2[i].button(label, use_container_width=True, disabled=running):
        start_refresh(target)
        st.rerun()

c1, c2, c3 = st.columns(3)
if c1.button("Refresh Dashboard Status Only", use_container_width=True, disabled=running):
    write_status()
    st.rerun()
if c2.button("Dry Run: Start Stale Refresh", use_container_width=True, disabled=running):
    quick_command(["--start", "stale", "--dry-run"], "Dry-run stale refresh started in background.")
    st.rerun()
if c3.button("Reload Page", use_container_width=True):
    st.rerun()

cl1, cl2 = st.columns(2)
if cl1.button("Clear Stale Lock Safely", use_container_width=True, disabled=running):
    quick_command(["--clear-stale-lock"], "Stale lock check completed.")
    st.rerun()
if cl2.button("Force Clear Lock (Use Only If No Refresh Window Is Running)", use_container_width=True, disabled=running):
    quick_command(["--force-clear-lock"], "Force lock clear attempted.")
    st.rerun()

st.subheader("Latest Async Job")
if async_job:
    show = {k: async_job.get(k) for k in ["generated_utc", "generated_uk_local", "mode", "accepted", "refresh", "pid", "reason", "plain_english", "command"] if k in async_job}
    show["interpreted_state"] = async_state.get("label")
    show["interpreted_running"] = async_state.get("running")
    if "generated_utc" in show:
        show["generated_uk_local_display"] = to_uk_local(show.get("generated_utc"))
    st.json(show)
else:
    st.info("No async job record yet.")

st.subheader("Freshness Status")
freshness = decorate_time_columns(pd.DataFrame(status.get("freshness", [])))
if freshness.empty:
    st.info("No freshness records yet.")
else:
    display_cols = [c for c in ["label", "freshness_status", "marker_age_minutes", "stale_after_minutes", "script_exists", "marker_exists", "plain_english"] if c in freshness.columns]
    st.dataframe(freshness[display_cols], use_container_width=True, hide_index=True)

st.subheader("Latest Refresh Results")
last = decorate_time_columns(pd.DataFrame(status.get("last_results", [])))
if last.empty:
    st.info("No completed refresh results recorded in the current status file yet. A background run may still be working.")
else:
    cols = [c for c in ["report_label", "success", "skipped", "duration_seconds", "exit_code", "finished_utc", "skip_reason"] if c in last.columns]
    st.dataframe(last[cols], use_container_width=True, hide_index=True)

st.subheader("Plain-English Report")
if PLAIN_MD.exists():
    st.markdown(PLAIN_MD.read_text(encoding="utf-8"))
else:
    st.info("Plain-English refresh report has not been generated yet.")

st.subheader("Refresh History")
history = decorate_time_columns(read_csv(HISTORY_CSV))
if history.empty:
    st.info("No refresh history yet.")
else:
    st.dataframe(history.tail(50), use_container_width=True, hide_index=True)

st.subheader("Refresh Errors")
errors = decorate_time_columns(read_csv(ERRORS_CSV))
if errors.empty:
    st.success("No refresh errors recorded.")
else:
    st.dataframe(errors.tail(25), use_container_width=True, hide_index=True)
