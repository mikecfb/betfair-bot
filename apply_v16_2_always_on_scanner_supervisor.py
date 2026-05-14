from pathlib import Path
import shutil
import py_compile

ROOT = Path(__file__).resolve().parent
for d in ["Engines", "Dashboards", "Launchers", "Core/State", "Logs", "Exports"]:
    (ROOT / d).mkdir(parents=True, exist_ok=True)

src_engine = ROOT / "_v16_2_payload" / "Engines" / "scanner_supervisor_v16_2.py"
if not src_engine.exists():
    # fallback if extracted flat/normal zip layout
    src_engine = ROOT / "Engines" / "scanner_supervisor_v16_2.py"

target_engine = ROOT / "Engines" / "scanner_supervisor_v16_2.py"
if src_engine.resolve() != target_engine.resolve():
    shutil.copy2(src_engine, target_engine)

# Patch v16.1 dashboard if present to supervise scanner on each rerun and expose cleaner controls.
dash = ROOT / "Dashboards" / "executive_command_centre_v16_1.py"
if dash.exists():
    text = dash.read_text(encoding="utf-8")
    backup = dash.with_suffix(".py.pre_v16_2_supervisor")
    if not backup.exists():
        backup.write_text(text, encoding="utf-8")

    inject = '''\n# --- v16.2 Always-On Scanner Supervisor integration ---\ntry:\n    from Engines.scanner_supervisor_v16_2 import get_status as v162_scanner_status, supervise_once as v162_supervise_once, start_scanner as v162_start_scanner, stop_scanner as v162_stop_scanner\nexcept Exception:\n    v162_scanner_status = None\n    v162_supervise_once = None\n    v162_start_scanner = None\n    v162_stop_scanner = None\n\ndef v162_autostart_scanner_once():\n    if v162_supervise_once is None:\n        return {"status": "ERROR", "last_error": "scanner supervisor import failed"}\n    try:\n        return v162_supervise_once()\n    except Exception as exc:\n        return {"status": "ERROR", "last_error": str(exc)}\n\ndef v162_render_scanner_supervisor_panel(st):\n    status = v162_scanner_status() if v162_scanner_status else {"running": False, "status": "ERROR", "last_error": "Supervisor unavailable"}\n    running = bool(status.get("running"))\n    badge = "🟢 RUNNING" if running else "🔴 STOPPED"\n    st.markdown(f"### Market Scanner Supervisor {badge}")\n    st.caption("v16.2 keeps the scanner running whenever the command centre is active. No live betting. No order placement.")\n    c1, c2, c3 = st.columns(3)\n    c1.metric("Scanner", status.get("status", "UNKNOWN"))\n    c2.metric("PID", status.get("pid") or "-")\n    c3.metric("Lock", "present" if status.get("lock_exists") else "clear")\n    b1, b2, b3 = st.columns(3)\n    with b1:\n        if st.button("Restart Scanner", key="v162_restart_scanner") and v162_start_scanner and v162_stop_scanner:\n            v162_stop_scanner("dashboard_restart")\n            v162_start_scanner("dashboard_restart")\n            st.rerun()\n    with b2:\n        if st.button("Emergency Stop Scanner", key="v162_stop_scanner") and v162_stop_scanner:\n            v162_stop_scanner("dashboard_emergency_stop")\n            st.rerun()\n    with b3:\n        if st.button("Refresh Scanner Status", key="v162_refresh_scanner"):\n            st.rerun()\n    if status.get("last_error"):\n        st.warning(status.get("last_error"))\n\n_v162_supervisor_boot = v162_autostart_scanner_once()\n# --- end v16.2 integration ---\n'''
    if "v16.2 Always-On Scanner Supervisor integration" not in text:
        # Put after imports for best chance of availability.
        lines = text.splitlines()
        insert_at = 0
        for i, line in enumerate(lines[:80]):
            if line.startswith("import ") or line.startswith("from ") or line.strip() == "":
                insert_at = i + 1
        lines.insert(insert_at, inject)
        text = "\n".join(lines) + "\n"

    # Add scanner panel to page if obvious location exists. Otherwise append harmless note at end.
    if "v162_render_scanner_supervisor_panel(st)" not in text:
        marker = "st.tabs"
        pos = text.find(marker)
        if pos != -1:
            # Insert panel before first tabs call.
            text = text[:pos] + "\nv162_render_scanner_supervisor_panel(st)\n\n" + text[pos:]
        else:
            text += "\ntry:\n    v162_render_scanner_supervisor_panel(st)\nexcept Exception:\n    pass\n"
    dash.write_text(text, encoding="utf-8")

# Create or update cleaner Start_Command_Centre.bat
start_bat = ROOT / "Start_Command_Centre.bat"
start_bat.write_text(r'''@echo off
cd /d "%~dp0"

echo Starting Betfair Executive Command Centre v16.2 on http://localhost:8620
echo Scanner supervisor will start/maintain the scanner while the dashboard is active.

if not exist "Dashboards\executive_command_centre_v16_1.py" (
    echo ERROR: Missing Dashboards\executive_command_centre_v16_1.py
    pause
    exit /b 1
)

call .venv\Scripts\activate.bat

start http://localhost:8620
streamlit run Dashboards\executive_command_centre_v16_1.py --server.port 8620 --server.headless true
pause
''', encoding="utf-8")

# Convenience launchers
(ROOT / "Launch_v16_2_Command_Centre.bat").write_text('@echo off\ncall "%~dp0Start_Command_Centre.bat"\n', encoding="utf-8")
(ROOT / "Start_Scanner_Supervisor_v16_2.bat").write_text('@echo off\ncd /d "%~dp0"\ncall .venv\\Scripts\\activate.bat\npython Engines\\scanner_supervisor_v16_2.py start\npause\n', encoding="utf-8")
(ROOT / "Stop_Scanner_Supervisor_v16_2.bat").write_text('@echo off\ncd /d "%~dp0"\ncall .venv\\Scripts\\activate.bat\npython Engines\\scanner_supervisor_v16_2.py stop\npause\n', encoding="utf-8")

# Verify syntax
for path in [target_engine, dash if dash.exists() else target_engine]:
    py_compile.compile(str(path), doraise=True)
print("v16.2 always-on scanner supervisor applied successfully.")
print("Run Verify_v16_2.bat, then Start_Command_Centre.bat")
