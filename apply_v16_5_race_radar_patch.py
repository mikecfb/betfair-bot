from __future__ import annotations

import json
import py_compile
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent


RACE_ENGINE_CODE = 'from __future__ import annotations\n\n"""\nBetfair Research Platform v16.5\nRace Radar + Adaptive Region Intelligence\n\nResearch-only module.\nNo Betfair API calls.\nNo live betting.\nNo order placement.\n\nReads local scanner database/snapshot outputs and builds:\n- Exports/race_radar_v16_5.csv\n- Exports/race_radar_status_v16_5.json\n"""\n\nimport json\nimport sqlite3\nfrom datetime import datetime, timezone\nfrom pathlib import Path\nfrom typing import Any, Dict, List\n\nimport pandas as pd\n\nROOT = Path(__file__).resolve().parent.parent\nEXPORTS = ROOT / "Exports"\nEXPORTS.mkdir(parents=True, exist_ok=True)\nDB_PATH = ROOT / "betfair_trading_lab.db"\n\nRADAR_CSV = EXPORTS / "race_radar_v16_5.csv"\nRADAR_JSON = EXPORTS / "race_radar_status_v16_5.json"\n\nREGION_TIERS = {\n    "UK_IE": {"tier": "TIER_1", "mode": "ACTIVE", "paper": "ENABLED", "cadence": "adaptive"},\n    "AUS": {"tier": "TIER_1", "mode": "COLLECTION", "paper": "OFF", "cadence": "adaptive"},\n    "FR": {"tier": "TIER_2", "mode": "RESEARCH", "paper": "OFF", "cadence": "low_frequency_unless_hot"},\n    "UNKNOWN": {"tier": "UNKNOWN", "mode": "OBSERVE", "paper": "OFF", "cadence": "normal"},\n}\n\n\ndef utc_now() -> str:\n    return datetime.now(timezone.utc).isoformat()\n\n\ndef connect() -> sqlite3.Connection | None:\n    if not DB_PATH.exists():\n        return None\n    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)\n    conn.execute("PRAGMA busy_timeout=20000")\n    return conn\n\n\ndef table_exists(conn: sqlite3.Connection, table: str) -> bool:\n    return conn.execute(\n        "SELECT name FROM sqlite_master WHERE type=\'table\' AND name=?",\n        (table,),\n    ).fetchone() is not None\n\n\ndef read_table(conn: sqlite3.Connection, table: str) -> pd.DataFrame:\n    if not table_exists(conn, table):\n        return pd.DataFrame()\n    try:\n        return pd.read_sql_query(f"SELECT * FROM {table}", conn)\n    except Exception:\n        return pd.DataFrame()\n\n\ndef region_meta(region: Any) -> Dict[str, str]:\n    key = str(region or "UNKNOWN").upper()\n    return REGION_TIERS.get(key, REGION_TIERS["UNKNOWN"])\n\n\ndef load_hotlist_by_market() -> pd.DataFrame:\n    try:\n        from Engines.hotlist_scanner_intelligence_v16_3 import build_hotlist_summary\n        data = build_hotlist_summary()\n        frames = []\n        for label in ["hotlist", "memory"]:\n            df = data.get(label, pd.DataFrame())\n            if isinstance(df, pd.DataFrame) and not df.empty and "market_id" in df.columns:\n                temp = df.copy()\n                temp["radar_source"] = label\n                frames.append(temp)\n        if not frames:\n            return pd.DataFrame()\n        all_rows = pd.concat(frames, ignore_index=True)\n        if "selection_id" not in all_rows.columns:\n            all_rows["selection_id"] = range(len(all_rows))\n        if "watch_tier" not in all_rows.columns:\n            all_rows["watch_tier"] = ""\n        if "watch_score" not in all_rows.columns:\n            all_rows["watch_score"] = 0\n        all_rows["watch_score"] = pd.to_numeric(all_rows["watch_score"], errors="coerce").fillna(0)\n        grouped = all_rows.groupby("market_id", dropna=False).agg(\n            watched_runners=("selection_id", "nunique"),\n            hotlist_rows=("market_id", "count"),\n            max_watch_score=("watch_score", "max"),\n            candidate_ready=("watch_tier", lambda s: int((s.astype(str).str.upper().str.contains("CANDIDATE|READY")).sum())),\n        ).reset_index()\n        return grouped\n    except Exception:\n        return pd.DataFrame()\n\n\ndef build_race_radar(limit: int = 14) -> Dict[str, Any]:\n    conn = connect()\n    if conn is None:\n        payload = {\n            "generated_utc": utc_now(),\n            "finding": "Database not found. Let the scanner run first.",\n            "summary": {"races": 0, "watched_runners": 0, "candidate_ready": 0, "scanner_candidates": 0, "fr_races_visible": 0},\n            "rows": [],\n        }\n        RADAR_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")\n        pd.DataFrame().to_csv(RADAR_CSV, index=False)\n        return payload\n\n    try:\n        snaps = read_table(conn, "price_snapshots")\n        candidates = read_table(conn, "candidates")\n    finally:\n        conn.close()\n\n    if snaps.empty:\n        payload = {\n            "generated_utc": utc_now(),\n            "finding": "No price snapshots found yet.",\n            "summary": {"races": 0, "watched_runners": 0, "candidate_ready": 0, "scanner_candidates": 0, "fr_races_visible": 0},\n            "rows": [],\n        }\n        RADAR_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")\n        pd.DataFrame().to_csv(RADAR_CSV, index=False)\n        return payload\n\n    snaps = snaps.copy()\n    for col in ["scan_time_utc", "start_time_utc"]:\n        if col in snaps.columns:\n            snaps[col] = pd.to_datetime(snaps[col], errors="coerce", utc=True)\n    for col in ["minutes_to_start", "selection_id", "total_matched", "spread_ticks", "best_back", "best_lay"]:\n        if col in snaps.columns:\n            snaps[col] = pd.to_numeric(snaps[col], errors="coerce")\n\n    latest_scan = snaps["scan_time_utc"].max() if "scan_time_utc" in snaps.columns else pd.NaT\n    if pd.notna(latest_scan):\n        recent = snaps[snaps["scan_time_utc"] >= latest_scan - pd.Timedelta(minutes=25)].copy()\n    else:\n        recent = snaps.copy()\n    if recent.empty:\n        recent = snaps.tail(1000).copy()\n\n    hot = load_hotlist_by_market()\n\n    if candidates.empty:\n        cand = pd.DataFrame(columns=["market_id", "candidates", "avg_edge_score"])\n    else:\n        candidates = candidates.copy()\n        if "scan_time_utc" in candidates.columns:\n            candidates["scan_time_utc"] = pd.to_datetime(candidates["scan_time_utc"], errors="coerce", utc=True)\n            if pd.notna(latest_scan):\n                candidates = candidates[candidates["scan_time_utc"] >= latest_scan - pd.Timedelta(minutes=90)]\n        if "edge_score" not in candidates.columns:\n            candidates["edge_score"] = 0\n        if "selection_id" not in candidates.columns:\n            candidates["selection_id"] = range(len(candidates))\n        cand = candidates.groupby("market_id", dropna=False).agg(\n            candidates=("selection_id", "nunique"),\n            avg_edge_score=("edge_score", "mean"),\n        ).reset_index()\n\n    rows: List[Dict[str, Any]] = []\n    now = pd.Timestamp.now(tz="UTC")\n\n    for market_id, g in recent.groupby("market_id", dropna=False):\n        g = g.copy()\n        start = g["start_time_utc"].dropna().min() if "start_time_utc" in g.columns else pd.NaT\n        if pd.notna(start):\n            minutes_to_start = round((start - now).total_seconds() / 60, 1)\n            start_text = start.isoformat()\n        elif "minutes_to_start" in g.columns and not g["minutes_to_start"].dropna().empty:\n            minutes_to_start = round(float(g["minutes_to_start"].dropna().median()), 1)\n            start_text = ""\n        else:\n            minutes_to_start = None\n            start_text = ""\n\n        def last_text(col: str, default: str = "") -> str:\n            if col in g.columns and not g[col].dropna().empty:\n                return str(g[col].dropna().iloc[-1])\n            return default\n\n        region = last_text("market_region", "UNKNOWN").upper()\n        meta = region_meta(region)\n        runners = int(g["selection_id"].nunique()) if "selection_id" in g.columns else int(len(g))\n        avg_liq = round(float(pd.to_numeric(g.get("total_matched", pd.Series(dtype=float)), errors="coerce").mean()), 1) if "total_matched" in g.columns else 0\n        avg_spread = round(float(pd.to_numeric(g.get("spread_ticks", pd.Series(dtype=float)), errors="coerce").mean()), 2) if "spread_ticks" in g.columns else 0\n\n        rows.append({\n            "market_id": str(market_id),\n            "start_time_utc": start_text,\n            "minutes_to_start": minutes_to_start,\n            "event_name": last_text("event_name"),\n            "market_name": last_text("market_name"),\n            "market_country": last_text("market_country"),\n            "market_region": region,\n            "region_tier": meta["tier"],\n            "region_mode": meta["mode"],\n            "paper_mode": meta["paper"],\n            "scan_cadence": meta["cadence"],\n            "runners": runners,\n            "avg_total_matched": avg_liq,\n            "avg_spread_ticks": avg_spread,\n        })\n\n    radar = pd.DataFrame(rows)\n    if radar.empty:\n        out_rows = []\n    else:\n        if not hot.empty:\n            radar = radar.merge(hot, on="market_id", how="left")\n        else:\n            radar["watched_runners"] = 0\n            radar["hotlist_rows"] = 0\n            radar["max_watch_score"] = 0\n            radar["candidate_ready"] = 0\n\n        if not cand.empty:\n            radar = radar.merge(cand, on="market_id", how="left")\n        else:\n            radar["candidates"] = 0\n            radar["avg_edge_score"] = 0\n\n        for col in ["watched_runners", "hotlist_rows", "candidate_ready", "candidates"]:\n            radar[col] = pd.to_numeric(radar.get(col, 0), errors="coerce").fillna(0).astype(int)\n        for col in ["max_watch_score", "avg_edge_score"]:\n            radar[col] = pd.to_numeric(radar.get(col, 0), errors="coerce").fillna(0).round(1)\n\n        def funnel_note(row: pd.Series) -> str:\n            if int(row.get("candidates", 0)) > 0:\n                return "candidate survived filters"\n            if int(row.get("candidate_ready", 0)) > 0:\n                return "hotlist runner candidate-ready"\n            if int(row.get("watched_runners", 0)) > 0:\n                return "near-miss/watch behaviour"\n            if float(row.get("avg_total_matched", 0) or 0) < 500:\n                return "low liquidity likely blocking candidates"\n            if float(row.get("avg_spread_ticks", 0) or 0) > 6:\n                return "wide spread likely blocking candidates"\n            return "no qualifying momentum yet"\n\n        radar["candidate_funnel_note"] = radar.apply(funnel_note, axis=1)\n        radar["_sort_minutes"] = pd.to_numeric(radar["minutes_to_start"], errors="coerce").fillna(999999)\n        radar["_sort_group"] = radar["_sort_minutes"].apply(lambda x: 0 if x >= -10 else 1)\n        radar = radar.sort_values(["_sort_group", "_sort_minutes"], ascending=[True, True]).head(limit)\n        radar.drop(columns=["_sort_group"], errors="ignore").to_csv(RADAR_CSV, index=False)\n        out_rows = radar.drop(columns=["_sort_minutes", "_sort_group"], errors="ignore").to_dict(orient="records")\n\n    summary = {\n        "races": int(len(out_rows)),\n        "watched_runners": int(sum(int(r.get("watched_runners", 0) or 0) for r in out_rows)),\n        "candidate_ready": int(sum(int(r.get("candidate_ready", 0) or 0) for r in out_rows)),\n        "scanner_candidates": int(sum(int(r.get("candidates", 0) or 0) for r in out_rows)),\n        "fr_races_visible": int(sum(1 for r in out_rows if str(r.get("market_region", "")).upper() == "FR")),\n        "latest_snapshot_utc": latest_scan.isoformat() if pd.notna(latest_scan) else "",\n    }\n    payload = {\n        "generated_utc": utc_now(),\n        "finding": "Race Radar built from local database snapshots/hotlist data. No Betfair API calls made by this module.",\n        "summary": summary,\n        "rows": out_rows,\n    }\n    RADAR_JSON.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")\n    return payload\n\n\nif __name__ == "__main__":\n    print(json.dumps(build_race_radar(), indent=2, default=str))\n'


README = """# v16.5 Race Radar + Adaptive Region Intelligence

This patch adds a right-side Race Radar panel showing current races being scanned, runners, watched runners, candidates, region mode, and candidate funnel notes.

It also adds France/FR as a low-priority research-only region where the scanner supports it.

Safety:
- No live betting.
- No Betfair order placement.
- FR paper trading remains OFF.
- AUS paper trading remains OFF.
- UK/IE remains the only paper-trading region.
"""


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")


def backup(path: Path) -> None:
    if path.exists():
        b = path.with_name(path.name + ".pre_v16_5_" + stamp())
        shutil.copy2(path, b)
        print(f"Backup created: {b.name}")


def write_engine() -> None:
    path = ROOT / "Engines" / "race_radar_engine_v16_5.py"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(RACE_ENGINE_CODE, encoding="utf-8")
    print("Wrote Engines/race_radar_engine_v16_5.py")


def write_readme() -> None:
    path = ROOT / "Docs" / "README_v16_5_RACE_RADAR.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(README, encoding="utf-8")
    print("Wrote Docs/README_v16_5_RACE_RADAR.md")


def patch_config() -> None:
    path = ROOT / "strategy_config.json"
    if not path.exists():
        print("strategy_config.json missing - skipped")
        return
    backup(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["regional_scan_policy_v16_5"] = {
        "UK_IE": {"tier": "TIER_1", "mode": "ACTIVE", "paper_trading": "ENABLED", "cadence": "adaptive"},
        "AUS": {"tier": "TIER_1", "mode": "COLLECTION", "paper_trading": "OFF", "cadence": "adaptive"},
        "FR": {"tier": "TIER_2", "mode": "RESEARCH", "paper_trading": "OFF", "cadence": "low_frequency_unless_hot"},
        "compliance_note": "FR is research-only. No live orders. Paper trading remains UK/IE only."
    }
    sched = data.setdefault("adaptive_scan_scheduler_v16_3", {})
    sched["fr_research_mode_enabled"] = True
    sched.setdefault("minimum_interval_seconds", 12)
    sched.setdefault("max_hotlist_markets", 8)
    sched.setdefault("max_hotlist_runners", 24)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    print("Patched strategy_config.json")


def patch_scanner() -> None:
    path = ROOT / "betfair_edge_bot.py"
    if not path.exists():
        print("betfair_edge_bot.py missing - skipped")
        return
    text = path.read_text(encoding="utf-8")
    changed = False
    if '"FR": "FR"' not in text:
        backup(path)
        if 'COUNTRIES = ["GB", "IE", "AU"]' in text:
            text = text.replace('COUNTRIES = ["GB", "IE", "AU"]', 'COUNTRIES = ["GB", "IE", "AU", "FR"]  # v16.5 FR research region')
            changed = True
        if '"AU": "AUS",' in text and '"FR": "FR"' not in text:
            text = text.replace('"AU": "AUS",', '"AU": "AUS",\n    "FR": "FR",')
            changed = True
        if changed:
            path.write_text(text, encoding="utf-8")
            print("Patched betfair_edge_bot.py for FR research visibility")
        else:
            print("Could not locate expected scanner country block - scanner left unchanged")
    else:
        print("Scanner already contains FR mapping")

    final = path.read_text(encoding="utf-8")
    if 'PAPER_TRADE_ENABLED_REGIONS = {"UK_IE"}' not in final:
        print("WARNING: could not confirm UK/IE-only paper trading line")


RADAR_FUNCTION = r