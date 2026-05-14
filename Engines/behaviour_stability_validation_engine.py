from __future__ import annotations
import json, sqlite3
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1] if Path(__file__).resolve().parent.name.lower()=="engines" else Path.cwd()
EXPORTS = ROOT / "Exports"
DB_PATH = ROOT / "betfair_trading_lab.db"

OUTPUT_DETAIL = ROOT / "behaviour_stability_detail.csv"
OUTPUT_SUMMARY = ROOT / "behaviour_stability_summary.csv"
OUTPUT_RULES = ROOT / "behaviour_stability_rule_validation.csv"
OUTPUT_RECOMMENDATIONS = ROOT / "behaviour_stability_recommendations.json"

def read_csv_any(name: str) -> pd.DataFrame:
    for p in [ROOT/name, EXPORTS/name]:
        if p.exists():
            return pd.read_csv(p)
    return pd.DataFrame()

def table_exists(conn, table):
    return conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None

def load_trades() -> pd.DataFrame:
    if not DB_PATH.exists():
        return pd.DataFrame()
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    try:
        if not table_exists(conn, "paper_trades"):
            return pd.DataFrame()
        df = pd.read_sql_query("SELECT * FROM paper_trades ORDER BY opened_time_utc ASC", conn)
    finally:
        conn.close()
    if df.empty:
        return df
    for col in ["opened_time_utc","closed_time_utc","start_time_utc"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    for col in ["entry_price","exit_price","actual_net_profit","expected_net_profit","edge_score","selection_id"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["trade_date"] = df["opened_time_utc"].dt.date.astype(str) if "opened_time_utc" in df.columns else "unknown"
    df["trade_hour_utc"] = df["opened_time_utc"].dt.hour if "opened_time_utc" in df.columns else -1
    df["meeting"] = df["event_name"].fillna("unknown").astype(str) if "event_name" in df.columns else "unknown"
    result = df["actual_result"].fillna("").astype(str).str.upper() if "actual_result" in df.columns else pd.Series([""]*len(df))
    df["is_target"] = result.eq("TARGET_HIT")
    df["is_stop"] = result.eq("STOP_HIT")
    df["is_closed"] = result.isin(["TARGET_HIT","STOP_HIT"])
    df["pnl"] = pd.to_numeric(df.get("actual_net_profit", 0), errors="coerce").fillna(0)
    return df

def merge_optional(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()

    # v12.9.1 schema-safe merge fix:
    # Different CSV/database sources sometimes infer market_id as text in one
    # place and float/int in another. Normalise join keys before merging,
    # otherwise pandas quite rightly throws its toys out of the pram.
    if "market_id" in out.columns:
        out["market_id"] = out["market_id"].astype(str).str.strip()

    regional = read_csv_any("market_region_map.csv")
    if not regional.empty and "market_id" in out.columns and "market_id" in regional.columns:
        regional = regional.copy()
        regional["market_id"] = regional["market_id"].astype(str).str.strip()
        cols = [c for c in ["market_id","region","market_region","country"] if c in regional.columns]
        out = out.merge(regional[cols].drop_duplicates("market_id"), on="market_id", how="left")
    if "region" not in out.columns:
        out["region"] = out["market_region"] if "market_region" in out.columns else "UNKNOWN"

    def merge_by_id(base, other, prefix):
        if other.empty:
            return base
        left = next((c for c in ["id","paper_trade_id","trade_id"] if c in base.columns), None)
        right = next((c for c in ["paper_trade_id","trade_id","id"] if c in other.columns), None)
        if not left or not right:
            return base
        other = other.copy()
        other = other.rename(columns={c:f"{prefix}_{c}" for c in other.columns if c != right and c in base.columns})
        return base.merge(other, left_on=left, right_on=right, how="left", suffixes=("", f"_{prefix}"))

    out = merge_by_id(out, read_csv_any("composite_behaviour_detail.csv"), "behaviour")
    out = merge_by_id(out, read_csv_any("early_behaviour_monitor_detail.csv"), "early")

    out["composite_behaviour_type_norm"] = "UNKNOWN"
    for c in ["composite_behaviour_type","behaviour_composite_behaviour_type"]:
        if c in out.columns:
            out["composite_behaviour_type_norm"] = out[c].fillna("UNKNOWN").astype(str)
            break
    out["early_monitor_profile_norm"] = "UNKNOWN"
    for c in ["early_monitor_profile","early_early_monitor_profile"]:
        if c in out.columns:
            out["early_monitor_profile_norm"] = out[c].fillna("UNKNOWN").astype(str)
            break
    return out

def metric(group, dimension, bucket):
    n = len(group)
    if n == 0:
        return {}
    wins = int(group["is_target"].sum())
    losses = int(group["is_stop"].sum())
    pnl = float(group["pnl"].sum())
    return {
        "dimension": dimension, "bucket": str(bucket), "trades": n,
        "closed": int(group["is_closed"].sum()), "wins": wins, "losses": losses,
        "strike_rate": round(wins/n*100,1), "loss_rate": round(losses/n*100,1),
        "total_pnl": round(pnl,3), "avg_pnl": round(pnl/n,4),
        "avg_entry_price": round(float(group["entry_price"].mean()),3) if "entry_price" in group.columns else None,
        "min_opened_time": str(group["opened_time_utc"].min()) if "opened_time_utc" in group.columns else "",
        "max_opened_time": str(group["opened_time_utc"].max()) if "opened_time_utc" in group.columns else "",
    }

def detail_rows(df):
    rows = []
    dims = [("trade_date","Day"),("meeting","Meeting"),("region","Region"),
            ("composite_behaviour_type_norm","Composite behaviour"),("early_monitor_profile_norm","Early behaviour")]
    if "entry_price" in df.columns:
        df["entry_odds_band"] = pd.cut(df["entry_price"], [0,3,6,10,20,1000], labels=["0_to_3","3_to_6","6_to_10","10_to_20","20_plus"], include_lowest=True)
        dims.append(("entry_odds_band","Entry odds band"))
    if "edge_score" in df.columns:
        df["edge_band"] = pd.cut(df["edge_score"].fillna(0), [-1,50,65,75,1000], labels=["under_50","50_to_65","65_to_75","75_plus"])
        dims.append(("edge_band","Edge score band"))
    for col, dim in dims:
        if col in df.columns:
            for bucket, group in df.groupby(col, dropna=False):
                rows.append(metric(group, dim, "UNKNOWN" if pd.isna(bucket) else bucket))
    return pd.DataFrame(rows).sort_values(["dimension","trades"], ascending=[True,False]) if rows else pd.DataFrame()

def cv(vals):
    s = pd.Series(vals).dropna()
    if len(s) < 2:
        return 0.0
    m = abs(float(s.mean()))
    if m < 1e-9:
        return 999.0
    return round(float(s.std(ddof=0))/m,3)

def summary_rows(detail):
    rows = []
    if detail.empty:
        return pd.DataFrame()
    for dim, g in detail.groupby("dimension"):
        total = int(g["trades"].sum())
        best = g.sort_values(["avg_pnl","strike_rate","trades"], ascending=[False,False,False]).iloc[0]
        worst = g.sort_values(["avg_pnl","strike_rate","trades"], ascending=[True,True,False]).iloc[0]
        sr_cv = cv(g["strike_rate"])
        pnl_cv = cv(g["avg_pnl"])
        if len(g) < 2:
            status = "INSUFFICIENT_BUCKETS"
        elif total < 100:
            status = "LOW_SAMPLE"
        elif sr_cv <= 0.15 and pnl_cv <= 0.75:
            status = "STABLE"
        elif sr_cv <= 0.30:
            status = "MODERATELY_STABLE"
        else:
            status = "UNSTABLE"
        rows.append({
            "dimension": dim, "buckets": len(g), "total_trades": total,
            "stability_status": status, "mean_strike_rate": round(float(g["strike_rate"].mean()),2),
            "strike_rate_cv": sr_cv, "mean_avg_pnl": round(float(g["avg_pnl"].mean()),4),
            "avg_pnl_cv": pnl_cv, "best_bucket": str(best["bucket"]), "best_bucket_avg_pnl": best["avg_pnl"],
            "worst_bucket": str(worst["bucket"]), "worst_bucket_avg_pnl": worst["avg_pnl"],
        })
    return pd.DataFrame(rows)

def rule_validation(df):
    rows = []
    def add(name, mask):
        if mask is None:
            return
        g = df[mask].copy()
        rest = df[~mask].copy()
        if g.empty:
            return
        row = metric(g, "Rule", name)
        base_sr = round(float(df["is_target"].mean())*100,1)
        base_pnl = round(float(df["pnl"].mean()),4)
        row.update({
            "base_strike_rate": base_sr, "strike_rate_lift": round(row["strike_rate"]-base_sr,1),
            "base_avg_pnl": base_pnl, "avg_pnl_lift": round(row["avg_pnl"]-base_pnl,4),
            "outside_trades": len(rest),
            "outside_strike_rate": round(float(rest["is_target"].mean())*100,1) if len(rest) else 0,
            "outside_avg_pnl": round(float(rest["pnl"].mean()),4) if len(rest) else 0,
        })
        rows.append(row)
    add("composite_clean_or_elite", df["composite_behaviour_type_norm"].isin(["ELITE_FAST_CLEAN","CLEAN_CONTINUATION"]))
    add("composite_false_positive_no_relief", df["composite_behaviour_type_norm"].str.contains("FALSE_POSITIVE|NO_RELIEF", case=False, regex=True))
    add("early_clean_or_low_risk", df["early_monitor_profile_norm"].str.contains("CLEAN|LOW_RISK", case=False, regex=True))
    add("early_heavy_no_relief_or_spread_shock", df["early_monitor_profile_norm"].str.contains("HEAVY_NO_RELIEF|SPREAD_SHOCK", case=False, regex=True))
    if "entry_price" in df.columns:
        add("entry_odds_3_to_6", df["entry_price"].between(3,6,inclusive="both"))
    if "opened_time_utc" in df.columns and len(df) >= 20:
        d = df.sort_values("opened_time_utc")
        cutoff = d["opened_time_utc"].iloc[len(d)//2]
        add("recent_half", df["opened_time_utc"] >= cutoff)
    out = pd.DataFrame(rows)
    return out.sort_values(["avg_pnl_lift","strike_rate_lift","trades"], ascending=[False,False,False]) if not out.empty else out

def main():
    trades = load_trades()
    if trades.empty:
        raise SystemExit("No paper_trades data found. Let the scanner create paper trades first.")
    data = merge_optional(trades)
    detail = detail_rows(data)
    summary = summary_rows(detail)
    rules = rule_validation(data)
    detail.to_csv(OUTPUT_DETAIL, index=False)
    summary.to_csv(OUTPUT_SUMMARY, index=False)
    rules.to_csv(OUTPUT_RULES, index=False)
    rec = {
        "generated_from": "v12_9_1_behaviour_stability_validation",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Research-only stability validation. No scanner or paper-trade logic is changed.",
        "trades_analysed": int(len(data)),
        "guardrails": [
            "Do not promote any rule unless it remains useful across several days and meetings.",
            "Small buckets can look perfect while being statistically useless.",
            "Prefer rules that improve average P/L and reduce loss rate without collapsing sample size.",
            "Check regional stability before adding international markets to a shared model."
        ],
        "summary": summary.to_dict(orient="records") if not summary.empty else [],
        "top_rules": rules.head(10).to_dict(orient="records") if not rules.empty else [],
    }
    OUTPUT_RECOMMENDATIONS.write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")
    EXPORTS.mkdir(exist_ok=True)
    for p in [OUTPUT_DETAIL, OUTPUT_SUMMARY, OUTPUT_RULES, OUTPUT_RECOMMENDATIONS]:
        try:
            (EXPORTS/p.name).write_bytes(p.read_bytes())
        except Exception:
            pass
    print("\n"+"="*80)
    print("BEHAVIOUR STABILITY VALIDATION v12.9.1")
    print("="*80)
    print(f"Trades analysed: {len(data)}")
    print(f"Detail rows: {len(detail)}")
    print(f"Summary rows: {len(summary)}")
    print(f"Rule rows: {len(rules)}")
    if not summary.empty:
        print("\nStability summary:")
        print(summary.to_string(index=False))
    if not rules.empty:
        print("\nTop rule stability checks:")
        print(rules.head(10).to_string(index=False))
    print("\nSaved:")
    print("- behaviour_stability_detail.csv")
    print("- behaviour_stability_summary.csv")
    print("- behaviour_stability_rule_validation.csv")
    print("- behaviour_stability_recommendations.json")

if __name__ == "__main__":
    main()
