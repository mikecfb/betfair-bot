
from __future__ import annotations
import json, sqlite3, math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name.lower() == "engines" else HERE
DB_PATH = ROOT / "betfair_trading_lab.db"
EXPORTS = ROOT / "Exports"
LOGS = ROOT / "Logs"
EXPORTS.mkdir(parents=True, exist_ok=True)
LOGS.mkdir(parents=True, exist_ok=True)

SUMMARY_JSON = EXPORTS / "behavioural_edge_optimizer_status_v16_6.json"
ARCHETYPES_CSV = EXPORTS / "behavioural_archetype_clusters_v16_6.csv"
WINDOWS_CSV = EXPORTS / "time_window_optimisation_v16_6.csv"
CONFIDENCE_CSV = EXPORTS / "confidence_weighting_v16_6.csv"
MARKET_FILTERS_CSV = EXPORTS / "market_type_filtering_v16_6.csv"
STAKE_SIM_CSV = EXPORTS / "adaptive_stake_simulation_v16_6.csv"
MOMENTUM_CSV = EXPORTS / "momentum_persistence_model_v16_6.csv"
ENTRY_CSV = EXPORTS / "entry_timing_refinement_v16_6.csv"
RECOMMENDATIONS_JSON = EXPORTS / "strategy_recommendations_v16_6.json"
LOG_PATH = LOGS / "behavioural_edge_optimizer_v16_6.log"

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()

def log(msg: str) -> None:
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"{utc_now()} | {msg}\n")
    except Exception:
        pass

def safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if v is None or pd.isna(v):
            return default
        return float(v)
    except Exception:
        return default

def safe_int(v: Any, default: int = 0) -> int:
    try:
        if v is None or pd.isna(v):
            return default
        return int(float(v))
    except Exception:
        return default

def read_csv_any(names: Iterable[str]) -> pd.DataFrame:
    for name in names:
        for path in (EXPORTS / name, ROOT / name, ROOT / "Reports" / name, ROOT / "Data" / name):
            try:
                if path.exists():
                    df = pd.read_csv(path)
                    if not df.empty:
                        return df
            except Exception as exc:
                log(f"read_csv failed {path}: {exc}")
    return pd.DataFrame()

def bucket_minutes(m: Any) -> str:
    x = safe_float(m, 999)
    if x < 0: return "POST_OFF"
    if x <= 2: return "0-2m"
    if x <= 5: return "2-5m"
    if x <= 10: return "5-10m"
    if x <= 20: return "10-20m"
    if x <= 30: return "20-30m"
    if x <= 60: return "30-60m"
    if x <= 120: return "60-120m"
    return "120m+"

def infer_market_type(row: Any) -> str:
    name = str(row.get("market_name", "") or "").lower()
    event = str(row.get("event_name", "") or "").lower()
    text = f"{event} {name}"
    if "mdn" in text or "maiden" in text: return "MAIDEN"
    if "hcp" in text or "handicap" in text: return "HANDICAP"
    if "nov" in text or "novice" in text: return "NOVICE"
    if "nursery" in text: return "NURSERY"
    if "stakes" in text or "stk" in text or "grp" in text or "group" in text or "listed" in text: return "CLASS_OR_STAKES"
    if "chase" in text or "chs" in text: return "CHASE"
    if "hurdle" in text or "hrd" in text: return "HURDLE"
    return "OTHER"

def read_recent_snapshots(scan_limit: int = 80) -> pd.DataFrame:
    if not DB_PATH.exists(): return pd.DataFrame()
    try:
        conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
        try:
            exists = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='price_snapshots'").fetchone()
            if not exists: return pd.DataFrame()
            scans = pd.read_sql_query("SELECT DISTINCT scan_time_utc FROM price_snapshots ORDER BY scan_time_utc DESC LIMIT ?", conn, params=(int(scan_limit),))
            if scans.empty: return pd.DataFrame()
            vals = scans["scan_time_utc"].astype(str).tolist()
            ph = ",".join("?" for _ in vals)
            df = pd.read_sql_query(f"SELECT * FROM price_snapshots WHERE scan_time_utc IN ({ph}) ORDER BY market_id, selection_id, scan_time_utc", conn, params=vals)
        finally:
            conn.close()
    except Exception as exc:
        log(f"read_recent_snapshots failed: {exc}")
        return pd.DataFrame()
    if df.empty: return df
    for col in ["scan_time_utc","start_time_utc"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    for col in ["selection_id","best_back","best_lay","spread_ticks","back_size","lay_size","total_matched","minutes_to_start"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    required=[c for c in ["scan_time_utc","market_id","selection_id","best_back"] if c in df.columns]
    return df.dropna(subset=required)

def assign_archetype(row: Any) -> str:
    price_change = safe_float(row.get("price_change"))
    last_change = safe_float(row.get("last_change"))
    persistence = safe_float(row.get("persistence_ratio"))
    reversal = safe_float(row.get("reversal_ratio"))
    spread_last = safe_float(row.get("spread_last"), 99)
    spread_comp = safe_float(row.get("spread_compression"))
    liq_growth = safe_float(row.get("liquidity_growth"))
    matched = safe_float(row.get("matched_last"))
    if price_change > 0 and persistence >= 0.65 and spread_last <= 3 and liq_growth > 0:
        return "CLEAN_MOMENTUM_CONTINUATION"
    if price_change > 0 and persistence >= 0.50 and spread_comp > 0:
        return "SPREAD_COMPRESSING_SHORTENER"
    if price_change > 0 and matched >= 5000 and spread_last <= 4:
        return "LIQUIDITY_SUPPORTED_SHORTENER"
    if last_change < 0 and price_change <= 0:
        return "LATE_REVERSAL_RISK"
    if reversal >= 0.50:
        return "CHOPPY_REVERSAL_PROFILE"
    if spread_last > 6:
        return "SPREAD_RISK_PROFILE"
    if matched < 1000:
        return "LOW_LIQUIDITY_PROFILE"
    if price_change <= 0:
        return "NO_CONTINUATION"
    return "WEAK_CONTINUATION"

def entry_signal_score(row: Any) -> float:
    score = 0.0
    minutes = safe_float(row.get("minutes_to_start"),999)
    price_change = safe_float(row.get("price_change"))
    last_change = safe_float(row.get("last_change"))
    persistence = safe_float(row.get("persistence_ratio"))
    reversal = safe_float(row.get("reversal_ratio"))
    spread = safe_float(row.get("spread_last"),99)
    spread_comp = safe_float(row.get("spread_compression"))
    matched = safe_float(row.get("matched_last"))
    liq_growth = safe_float(row.get("liquidity_growth"))
    depth = safe_float(row.get("visible_depth"))
    if price_change > 0: score += min(25, price_change*10)
    if last_change > 0: score += min(12, last_change*12)
    score += min(20, persistence*20)
    if 5 <= minutes <= 30: score += 15
    elif 2 <= minutes <= 60: score += 7
    else: score -= 8
    if spread <= 2: score += 12
    elif spread <= 4: score += 6
    else: score -= min(20, (spread-4)*3)
    if spread_comp > 0: score += min(8, spread_comp*3)
    if matched >= 5000: score += 10
    elif matched < 1000: score -= 8
    if liq_growth > 0: score += min(8, liq_growth/1000)
    if depth >= 20: score += min(6, depth/40)
    score -= min(20, reversal*20)
    return round(max(0, min(100, score)), 2)

def runner_features(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty: return pd.DataFrame()
    rows=[]
    for (market_id, selection_id), g in df.sort_values(["market_id","selection_id","scan_time_utc"]).groupby(["market_id","selection_id"], dropna=False):
        if len(g)<2: continue
        g=g.sort_values("scan_time_utc")
        first,last,prev=g.iloc[0],g.iloc[-1],g.iloc[-2]
        first_price=safe_float(first.get("best_back")); last_price=safe_float(last.get("best_back")); prev_price=safe_float(prev.get("best_back"),last_price)
        price_change=first_price-last_price; last_change=prev_price-last_price
        spread_first=safe_float(first.get("spread_ticks"),99); spread_last=safe_float(last.get("spread_ticks"),99); spread_prev=safe_float(prev.get("spread_ticks"),spread_last)
        matched_first=safe_float(first.get("total_matched")); matched_last=safe_float(last.get("total_matched"))
        depth_last=safe_float(last.get("back_size"))+safe_float(last.get("lay_size"))
        depth_prev=safe_float(prev.get("back_size"))+safe_float(prev.get("lay_size"))
        diffs=g["best_back"].diff().fillna(0)
        shortening=int((diffs<0).sum()); drifting=int((diffs>0).sum()); points=len(g)
        span=max(1/60, (last["scan_time_utc"]-first["scan_time_utc"]).total_seconds()/60) if pd.notna(last["scan_time_utc"]) and pd.notna(first["scan_time_utc"]) else 1
        minutes=safe_float(last.get("minutes_to_start"),999)
        row={
            "generated_utc":utc_now(),"market_id":market_id,"selection_id":safe_int(selection_id),
            "market_region":str(last.get("market_region","UNKNOWN") or "UNKNOWN"),
            "event_name":last.get("event_name",""),"market_name":last.get("market_name",""),
            "runner_name":last.get("runner_name",""),"market_type":infer_market_type(last),
            "start_time_utc":last.get("start_time_utc"),"last_seen_utc":last.get("scan_time_utc"),
            "minutes_to_start":round(minutes,2),"time_bucket":bucket_minutes(minutes),
            "memory_points":points,"first_back":round(first_price,4),"last_back":round(last_price,4),
            "price_change":round(price_change,4),"last_change":round(last_change,4),
            "momentum_velocity":round(price_change/span,4),
            "persistence_ratio":round(shortening/max(1,points-1),4),
            "reversal_ratio":round(drifting/max(1,points-1),4),
            "spread_first":spread_first,"spread_last":spread_last,
            "spread_compression":round(spread_first-spread_last,4),
            "spread_shock":round(spread_last-spread_prev,4),
            "matched_last":round(matched_last,2),"liquidity_growth":round(matched_last-matched_first,2),
            "visible_depth":round(depth_last,2),"depth_change":round(depth_last-depth_prev,2),
        }
        row["archetype"]=assign_archetype(row); row["entry_signal_score"]=entry_signal_score(row)
        rows.append(row)
    out=pd.DataFrame(rows)
    return out.sort_values(["entry_signal_score","matched_last"], ascending=[False,False]) if not out.empty else out

def normalise_profit_df() -> pd.DataFrame:
    df=read_csv_any(["paper_trade_visibility_detail_v14_9.csv","paper_trades_closed_v16.csv","trade_replay_detail.csv","trade_replay_summary.csv"])
    if df.empty: return pd.DataFrame()
    out=df.copy()
    profit_col=next((c for c in ["profit","pnl","realised_profit","pnl_if_closed"] if c in out.columns), None)
    if profit_col:
        out["profit_value"]=pd.to_numeric(out[profit_col], errors="coerce").fillna(0)
    elif "result" in out.columns:
        out["profit_value"]=out["result"].astype(str).str.upper().map(lambda x: 1.0 if "TARGET" in x or "WIN" in x else -1.0 if "STOP" in x or "LOSS" in x else 0.0)
    else:
        out["profit_value"]=0.0
    out["market_type"]=out.apply(infer_market_type, axis=1) if "market_name" in out.columns else "UNKNOWN"
    out["time_bucket"]=out["minutes_to_start"].apply(bucket_minutes) if "minutes_to_start" in out.columns else "UNKNOWN"
    if "behavioural_archetype" in out.columns:
        out["archetype"]=out["behavioural_archetype"].fillna("UNKNOWN").astype(str)
    elif "archetype" not in out.columns:
        out["archetype"]="UNKNOWN"
    if "result" not in out.columns:
        out["result"]=out["profit_value"].map(lambda x:"PROFIT" if x>0 else "LOSS" if x<0 else "FLAT")
    out["win"]=out["profit_value"]>0
    return out

def aggregate_performance(features: pd.DataFrame, profits: pd.DataFrame) -> Dict[str,pd.DataFrame]:
    frames={}
    if not profits.empty:
        for name, cols in {"confidence":["archetype","time_bucket","market_type"],"profit_windows":["time_bucket"],"profit_markets":["market_type"]}.items():
            usable=[c for c in cols if c in profits.columns]
            agg=profits.groupby(usable,dropna=False).agg(trades=("profit_value","size"),wins=("win","sum"),total_profit=("profit_value","sum"),avg_profit=("profit_value","mean"),median_profit=("profit_value","median")).reset_index()
            agg["win_rate"]=(agg["wins"]/agg["trades"]).round(4)
            frames[name]=agg.sort_values(["avg_profit","win_rate","trades"], ascending=[False,False,False])
    if not features.empty:
        features=features.copy()
        features["structural_pass"]=features["entry_signal_score"]>=55
        features["high_quality"]=features["entry_signal_score"]>=70
        for name, cols in {"feature_windows":["time_bucket"],"feature_markets":["market_type"],"feature_archetypes":["archetype"],"momentum":["archetype","time_bucket"]}.items():
            agg=features.groupby(cols,dropna=False).agg(rows=("entry_signal_score","size"),avg_signal=("entry_signal_score","mean"),max_signal=("entry_signal_score","max"),pass_rows=("structural_pass","sum"),high_quality_rows=("high_quality","sum"),avg_persistence=("persistence_ratio","mean"),avg_reversal=("reversal_ratio","mean"),avg_spread=("spread_last","mean"),avg_liquidity=("matched_last","mean")).reset_index()
            agg["pass_rate"]=(agg["pass_rows"]/agg["rows"]).round(4); agg["high_quality_rate"]=(agg["high_quality_rows"]/agg["rows"]).round(4)
            frames[name]=agg.sort_values(["avg_signal","pass_rate","rows"], ascending=[False,False,False])
    return frames

def build_confidence(features: pd.DataFrame, perf: Dict[str,pd.DataFrame]) -> pd.DataFrame:
    if features.empty: return pd.DataFrame()
    lookup={}
    cp=perf.get("confidence", pd.DataFrame())
    if not cp.empty:
        for _,r in cp.iterrows():
            key=(str(r.get("archetype","UNKNOWN")),str(r.get("time_bucket","UNKNOWN")),str(r.get("market_type","UNKNOWN")))
            n=safe_float(r.get("trades")); shrink=n/(n+20); avg=safe_float(r.get("avg_profit")); wr=safe_float(r.get("win_rate"),.5)
            lookup[key]={"sample_trades":int(n),"shrunk_avg_profit":round(avg*shrink,4),"shrunk_win_rate":round(.5*(1-shrink)+wr*shrink,4)}
    rows=[]
    for _,r in features.iterrows():
        key=(str(r.get("archetype")),str(r.get("time_bucket")),str(r.get("market_type")))
        hist=lookup.get(key,{"sample_trades":0,"shrunk_avg_profit":0.0,"shrunk_win_rate":0.5})
        conf=safe_float(r.get("entry_signal_score"))*.62 + safe_float(r.get("persistence_ratio"))*12 - safe_float(r.get("reversal_ratio"))*15 - max(0,safe_float(r.get("spread_last"),99)-3)*2
        conf += (hist["shrunk_win_rate"]-.5)*40 + max(-15,min(15,hist["shrunk_avg_profit"]*10))
        conf=round(max(0,min(100,conf)),2)
        state="EXECUTION_CANDIDATE" if conf>=75 else "WATCH" if conf>=60 else "RESEARCH_ONLY"
        d=r.to_dict(); d.update({"historical_sample_trades":hist["sample_trades"],"shrunk_win_rate":hist["shrunk_win_rate"],"shrunk_avg_profit":hist["shrunk_avg_profit"],"confidence_score_v16_6":conf,"confidence_state_v16_6":state})
        rows.append(d)
    return pd.DataFrame(rows).sort_values(["confidence_score_v16_6","entry_signal_score"], ascending=[False,False])

def stake_simulation(confidence: pd.DataFrame, bank: float=1000.0, base_stake: float=10.0) -> pd.DataFrame:
    if confidence.empty: return pd.DataFrame()
    rows=[]
    for _,r in confidence.iterrows():
        conf=safe_float(r.get("confidence_score_v16_6")); odds=safe_float(r.get("last_back")); allowed=str(r.get("market_region","")).upper()=="UK_IE"
        if conf<60 or not allowed:
            stake=0.0; mode="NO_STAKE"
        else:
            edge=max(0,(conf-55)/45); liq=max(2,min(25,safe_float(r.get("matched_last"))/500)); risk=bank*.015; odds_penalty=.75 if odds>=12 else 1
            stake=round(max(2,min(base_stake*(.5+edge*1.5)*odds_penalty, liq, risk)),2); mode="PAPER_SIM_STAKE"
        rows.append({"market_id":r.get("market_id"),"selection_id":r.get("selection_id"),"event_name":r.get("event_name"),"market_name":r.get("market_name"),"runner_name":r.get("runner_name"),"market_region":r.get("market_region"),"archetype":r.get("archetype"),"time_bucket":r.get("time_bucket"),"confidence_score_v16_6":conf,"last_back":odds,"suggested_paper_stake":stake,"stake_mode":mode,"bank_assumption":bank,"stake_notes":"Research-only stake simulation. No live orders."})
    return pd.DataFrame(rows).sort_values(["suggested_paper_stake","confidence_score_v16_6"], ascending=[False,False])

def recommendations(features: pd.DataFrame, confidence: pd.DataFrame, perf: Dict[str,pd.DataFrame]) -> Dict[str,Any]:
    rec={"generated_utc":utc_now(),"version":"v16.6","live_betting_enabled":False,"summary":[],"recommended_filters":{}}
    if not confidence.empty:
        execs=confidence[confidence["confidence_state_v16_6"].eq("EXECUTION_CANDIDATE")]
        rec["summary"].append(f"{len(execs)} high-confidence paper/research candidates from {len(confidence)} observed runner states.")
        rec["recommended_filters"]["preferred_archetypes"]=confidence.groupby("archetype")["confidence_score_v16_6"].mean().sort_values(ascending=False).head(5).index.tolist()
        rec["recommended_filters"]["minimum_confidence_score"]=75
        rec["recommended_filters"]["paper_execution_region"]="UK_IE only"
    fw=perf.get("feature_windows",pd.DataFrame())
    if not fw.empty: rec["recommended_filters"]["preferred_time_windows"]=fw.head(3)["time_bucket"].astype(str).tolist()
    fm=perf.get("feature_markets",pd.DataFrame())
    if not fm.empty: rec["recommended_filters"]["preferred_market_types"]=fm.head(5)["market_type"].astype(str).tolist()
    rec["summary"].append("Use all outputs for paper simulation only. No live order placement is enabled.")
    return rec

def run_optimizer(scan_limit:int=80) -> Dict[str,Any]:
    status={"generated_utc":utc_now(),"version":"v16.6","mode":"research_only_behavioural_edge_optimisation","live_betting_enabled":False}
    snapshots=read_recent_snapshots(scan_limit); features=runner_features(snapshots); profits=normalise_profit_df(); perf=aggregate_performance(features,profits)
    confidence=build_confidence(features,perf); stake=stake_simulation(confidence); rec=recommendations(features,confidence,perf)
    features.to_csv(ARCHETYPES_CSV,index=False)
    perf.get("feature_windows",pd.DataFrame()).to_csv(WINDOWS_CSV,index=False)
    confidence.to_csv(CONFIDENCE_CSV,index=False)
    perf.get("feature_markets",pd.DataFrame()).to_csv(MARKET_FILTERS_CSV,index=False)
    stake.to_csv(STAKE_SIM_CSV,index=False)
    perf.get("momentum",pd.DataFrame()).to_csv(MOMENTUM_CSV,index=False)
    cols=[c for c in ["confidence_state_v16_6","confidence_score_v16_6","entry_signal_score","archetype","market_region","market_type","time_bucket","event_name","market_name","runner_name","minutes_to_start","last_back","spread_last","persistence_ratio","reversal_ratio","liquidity_growth","matched_last","shrunk_win_rate","shrunk_avg_profit"] if c in confidence.columns]
    (confidence[cols].head(300) if not confidence.empty else pd.DataFrame()).to_csv(ENTRY_CSV,index=False)
    RECOMMENDATIONS_JSON.write_text(json.dumps(rec,indent=2,default=str),encoding="utf-8")
    status.update({"status":"OK","snapshot_rows":int(len(snapshots)),"archetype_rows":int(len(features)),"confidence_rows":int(len(confidence)),"execution_candidate_rows":int(confidence["confidence_state_v16_6"].eq("EXECUTION_CANDIDATE").sum()) if not confidence.empty else 0,"stake_sim_rows":int(len(stake)),"outputs":{"archetypes":str(ARCHETYPES_CSV),"time_windows":str(WINDOWS_CSV),"confidence":str(CONFIDENCE_CSV),"market_filters":str(MARKET_FILTERS_CSV),"stake_simulation":str(STAKE_SIM_CSV),"momentum":str(MOMENTUM_CSV),"entry_timing":str(ENTRY_CSV),"recommendations":str(RECOMMENDATIONS_JSON)}})
    SUMMARY_JSON.write_text(json.dumps(status,indent=2,default=str),encoding="utf-8")
    return status

def _load(path: Path) -> pd.DataFrame:
    try: return pd.read_csv(path) if path.exists() else pd.DataFrame()
    except Exception: return pd.DataFrame()

def load_optimizer_outputs() -> Dict[str,Any]:
    try: status=run_optimizer()
    except Exception as exc:
        status={"status":"ERROR","error":str(exc),"generated_utc":utc_now()}
        SUMMARY_JSON.write_text(json.dumps(status,indent=2,default=str),encoding="utf-8")
    rec={}
    try:
        if RECOMMENDATIONS_JSON.exists(): rec=json.loads(RECOMMENDATIONS_JSON.read_text(encoding="utf-8"))
    except Exception: rec={}
    return {"status":status,"archetypes":_load(ARCHETYPES_CSV),"time_windows":_load(WINDOWS_CSV),"confidence":_load(CONFIDENCE_CSV),"market_filters":_load(MARKET_FILTERS_CSV),"stake_simulation":_load(STAKE_SIM_CSV),"momentum":_load(MOMENTUM_CSV),"entry_timing":_load(ENTRY_CSV),"recommendations":rec}

def main() -> None:
    print(json.dumps(run_optimizer(),indent=2,default=str))

if __name__=="__main__":
    main()
