
from __future__ import annotations
import json, math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
EXPORTS = PROJECT_ROOT / "Exports"
DB_PATH = PROJECT_ROOT / "betfair_trading_lab.db"

def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
    except Exception:
        return default

def _read_csv(path: Path, max_rows: Optional[int] = None) -> pd.DataFrame:
    try:
        return pd.read_csv(path, nrows=max_rows) if path.exists() else pd.DataFrame()
    except Exception:
        return pd.DataFrame()

def _num(x, default=0.0):
    try:
        v=float(x)
        return default if math.isnan(v) or math.isinf(v) else v
    except Exception:
        return default

def _age(dt_text):
    try:
        dt=datetime.fromisoformat(str(dt_text).replace("Z","+00:00"))
        if dt.tzinfo is None: dt=dt.replace(tzinfo=timezone.utc)
        return max(0,(datetime.now(timezone.utc)-dt).total_seconds())
    except Exception:
        return None

def _fresh(age):
    if age is None: return "UNKNOWN"
    if age <= 180: return "FRESH"
    if age <= 540: return "STALE"
    return "DEAD"

def load_operations_snapshot():
    tel=_read_json(EXPORTS/"scanner_telemetry_status_v16_2_1.json", {})
    reg=_read_json(PROJECT_ROOT/"regional_collection_status_v14_2.json", {})
    comp=_read_json(EXPORTS/"uk_ire_execution_realism_api_compliance_v16_11.json", {})
    age=tel.get("last_scan_age_seconds")
    if age is None: age=_age(tel.get("last_scan_time"))
    return {
        "scanner_health": tel.get("scanner_health","UNKNOWN"),
        "scanner_running": bool(tel.get("scanner_running", False)),
        "scanner_status": tel.get("scanner_status","UNKNOWN"),
        "pid": tel.get("pid"),
        "last_scan_time": tel.get("last_scan_time"),
        "last_scan_age_seconds": _num(age, -1),
        "freshness": _fresh(_num(age, 999999)),
        "markets_found": int(_num(tel.get("markets_found"),0)),
        "runners_seen": int(_num(tel.get("runners_seen"),0)),
        "candidates_found": int(_num(tel.get("candidates_found"),0)),
        "regions_found": tel.get("regions_found","UNKNOWN"),
        "db_exists": DB_PATH.exists(),
        "db_size_mb": round(DB_PATH.stat().st_size/(1024*1024),1) if DB_PATH.exists() else 0,
        "regional_rows": reg.get("research_candidates_rows"),
        "regional_mode": reg.get("mode"),
        "api_compliance_status": comp.get("status","NO_COMPLIANCE_FILE"),
        "live_betting": "OFF",
        "order_placement": "DISABLED_BY_DESIGN",
    }

def load_execution_state_summary():
    df=_read_csv(EXPORTS/"uk_ire_execution_state_summary_v16_13.csv")
    for col in df.columns:
        if col.startswith("avg_") or col in ["rows","trades","delay_seconds","positive_expectancy_rate"]:
            df[col]=pd.to_numeric(df[col], errors="coerce")
    return df

def load_execution_quality():
    rec=_read_json(EXPORTS/"uk_ire_execution_state_recommendations_v16_13.json", {})
    return {
        "status": rec.get("status","NO_DATA"),
        "rows_processed": rec.get("rows_processed",0),
        "unique_trades": rec.get("unique_trades",0),
        "state_counts": rec.get("state_counts",{}),
        "favourable_pool": rec.get("favourable_pool",{}),
        "hostile_pool": rec.get("hostile_pool",{}),
        "cautions": rec.get("cautions",[]),
        "recommendations": rec.get("recommendations",[]),
    }

def load_edge_survival():
    delay=_read_csv(EXPORTS/"uk_ire_delay_summary_v16_10.csv")
    realism=_read_csv(EXPORTS/"uk_ire_execution_realism_summary_v16_11.csv")
    queue=_read_csv(EXPORTS/"uk_ire_queue_execution_summary_v16_12.csv")
    state=_read_json(EXPORTS/"uk_ire_execution_state_recommendations_v16_13.json", {})
    out={"raw_signal_ticks":None,"delayed_entry_ticks":None,"execution_realistic_ticks":None,"queue_realistic_ticks":None,"state_favourable_ticks":None,"state_hostile_ticks":None,"status":state.get("status","INSUFFICIENT_DATA"),"warnings":[]}
    if not delay.empty and "avg_final_ticks" in delay.columns:
        delay["delay_seconds"]=pd.to_numeric(delay["delay_seconds"], errors="coerce")
        delay["avg_final_ticks"]=pd.to_numeric(delay["avg_final_ticks"], errors="coerce")
        zero=delay[delay["delay_seconds"]==0]
        if not zero.empty: out["raw_signal_ticks"]=round(float(zero.iloc[0]["avg_final_ticks"]),4)
        out["delayed_entry_ticks"]=round(float(delay["avg_final_ticks"].max()),4)
    if not realism.empty and "avg_net_realistic_ticks" in realism.columns:
        realism["delay_seconds"]=pd.to_numeric(realism["delay_seconds"], errors="coerce")
        r=realism[(realism.get("regime")=="base") & (realism["delay_seconds"]==30)]
        if not r.empty: out["execution_realistic_ticks"]=round(float(r.iloc[0]["avg_net_realistic_ticks"]),4)
    if not queue.empty and "avg_net_queue_realistic_ticks" in queue.columns:
        queue["delay_seconds"]=pd.to_numeric(queue["delay_seconds"], errors="coerce")
        q=queue[(queue.get("queue_regime")=="base_queue") & (queue["delay_seconds"]==30)]
        if not q.empty: out["queue_realistic_ticks"]=round(float(q.iloc[0]["avg_net_queue_realistic_ticks"]),4)
    fav=state.get("favourable_pool",{})
    hos=state.get("hostile_pool",{})
    if fav: out["state_favourable_ticks"]=round(_num(fav.get("avg_execution_adjusted_expectancy_ticks")),4)
    if hos: out["state_hostile_ticks"]=round(_num(hos.get("avg_execution_adjusted_expectancy_ticks")),4)
    if out["queue_realistic_ticks"] is not None and out["queue_realistic_ticks"]<0: out["warnings"].append("Queue-aware expectancy remains negative.")
    if out["state_favourable_ticks"] is not None and out["state_favourable_ticks"]<0: out["warnings"].append("Broad favourable execution state remains negative.")
    return out

def load_research_integrity():
    df=load_execution_state_summary()
    top=int(df["trades"].max()) if (not df.empty and "trades" in df.columns) else 0
    risk="HIGH"
    if top>=150: risk="LOW"
    elif top>=50: risk="MEDIUM"
    return {"walk_forward_status":"NOT_STARTED_OR_NOT_FOUND","overfit_risk":risk,"largest_segment_trades":top,"minimum_reliable_trades":50,"warning":"Positive segments with small samples are clues, not proof."}

def load_paper_trade_audit():
    closed=_read_csv(PROJECT_ROOT/"paper_trades_closed_v16.csv", 5000)
    open_trades=_read_csv(PROJECT_ROOT/"paper_trades_open_v16.csv", 1000)
    summary=_read_csv(PROJECT_ROOT/"paper_trades_summary_v16.csv")
    return {"closed_rows":len(closed),"open_rows":len(open_trades),"summary_rows":len(summary), "status": _read_json(PROJECT_ROOT/"paper_trades_status_v16.json", {})}

def strategic_status():
    ops=load_operations_snapshot(); edge=load_edge_survival(); q=load_execution_quality(); integ=load_research_integrity()
    status=q.get("status","RESEARCH_FRAMEWORK_VIABLE_EDGE_UNPROVEN")
    return {"status":status,"primary_bottleneck":"EXECUTION_FRICTION","main_positive":"Hostile execution-state suppression appears useful.","main_risk":"Small favourable pools and overfitting risk remain high.","recommended_action":"Freeze rules and perform walk-forward validation on unseen UK/IRE racing sessions.","scanner_health":ops.get("scanner_health"),"freshness":ops.get("freshness"),"edge_survival":edge,"research_integrity":integ}
