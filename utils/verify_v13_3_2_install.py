from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent
DB = ROOT / "betfair_trading_lab.db"
checks = []

def check(name, ok):
    checks.append((name, bool(ok)))
    print(f"{name}: {bool(ok)}")

print("V13.3.2 install verification")
check("betfair_edge_bot exists", (ROOT / "betfair_edge_bot.py").exists())
text = (ROOT / "betfair_edge_bot.py").read_text(encoding="utf-8", errors="ignore") if (ROOT / "betfair_edge_bot.py").exists() else ""
check("scanner imports session runtime", "paper_session_runtime" in text)
check("scanner inserts session_id", "session_id = active_paper_session_id" in text and "session_id" in text)
check("runtime helper exists", (ROOT / "Engines" / "paper_session_runtime.py").exists())
check("migration exists", (ROOT / "Engines" / "paper_session_migration_v13_3_2.py").exists())
if DB.exists():
    conn = sqlite3.connect(DB)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        check("paper_sessions table exists", "paper_sessions" in tables)
        if "paper_trades" in tables:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(paper_trades)").fetchall()]
            check("paper_trades.session_id exists", "session_id" in cols)
        active = conn.execute("SELECT COUNT(*) FROM paper_sessions WHERE active = 1").fetchone()[0] if "paper_sessions" in tables else 0
        check("one active session", active == 1)
    finally:
        conn.close()
else:
    print("database check skipped: DB not found")

if all(ok for _, ok in checks):
    print("OK: v13.3.2 session-aware integration installed.")
else:
    print("WARNING: one or more checks failed. Run migration, then verify again.")
