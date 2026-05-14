from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

DB_PATH = "betfair_trading_lab.db"

OUTPUT_MARKET_MAP = "market_region_map.csv"
OUTPUT_SUMMARY = "regional_market_summary.csv"
OUTPUT_BEHAVIOUR = "regional_behaviour_summary.csv"
OUTPUT_FALSE_POSITIVES = "regional_false_positive_summary.csv"
OUTPUT_RECOMMENDATIONS = "regional_market_recommendations.json"

# These are intentionally conservative. Unknown is better than pretending.
GB_VENUES = {
    "aintree", "ascot", "ayr", "bangor", "bath", "beverley", "brighton", "carlisle", "cartmel",
    "catterick", "chelmsford", "chepstow", "chester", "doncaster", "epsom", "exeter", "fakenham",
    "ffos las", "fontwell", "goodwood", "hamilton", "haydock", "hereford", "hexham", "huntingdon",
    "kelso", "kempton", "leicester", "lingfield", "ludlow", "market rasen", "musselburgh", "newbury",
    "newcastle", "newmarket", "newton abbot", "nottingham", "perth", "plumpton", "pontefract",
    "redcar", "ripon", "salisbury", "sandown", "sedgefield", "southwell", "stratford", "taunton",
    "thirsk", "uttoxeter", "warwick", "wetherby", "wincanton", "windsor", "wolverhampton", "worcester",
    "yarmouth", "york", "towcester", "cheltenham"
}

IE_VENUES = {
    "ballinrobe", "bellewstown", "clonmel", "cork", "curragh", "dingle", "down royal", "downpatrick",
    "dundalk", "fairyhouse", "galway", "gowran", "kilbeggan", "killarney", "laytown", "leopardstown",
    "limerick", "listowel", "naas", "navan", "punchestown", "roscommon", "sligo", "thurles",
    "tipperary", "tralee", "tramore", "wexford"
}

AUS_VENUES = {
    "flemington", "caulfield", "moonee valley", "randwick", "rosehill", "warwick farm", "doomben",
    "eagle farm", "morphettville", "ascot aus", "belmont", "geelong", "bendigo", "ballarat",
    "sandown aus", "sale", "cranbourne", "pakenham", "gosford", "newcastle aus", "canterbury",
    "kemble grange", "sunshine coast", "gold coast", "toowoomba", "ipswich", "launceston", "hobart"
}

US_VENUES = {
    "aqueduct", "belmont park", "churchill", "del mar", "gulfstream", "keeneland", "laurel park",
    "monmouth", "pimlico", "santa anita", "saratoga", "tampa bay", "woodbine", "parx", "fair grounds",
    "finger lakes", "mountaineer", "presque isle", "sam houston", "turf paradise"
}

ZA_VENUES = {"turffontein", "kenilworth", "greyville", "fairview", "vaal", "scottsville"}
FR_VENUES = {"auteuil", "chantilly", "deauville", "longchamp", "saint-cloud", "vincennes", "cagnes-sur-mer"}

COUNTRY_TO_REGION = {
    "GB": "UK_IE_CORE",
    "IE": "UK_IE_CORE",
    "AU": "AUS",
    "US": "USA_CANADA",
    "CA": "USA_CANADA",
    "ZA": "SOUTH_AFRICA",
    "FR": "EUROPE",
    "DE": "EUROPE",
    "IT": "EUROPE",
    "ES": "EUROPE",
    "SE": "EUROPE",
    "NO": "EUROPE",
}

MANUAL_OVERRIDES = "market_region_overrides.csv"


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    conn.execute("PRAGMA busy_timeout=20000")
    return conn


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


def ensure_column(conn: sqlite3.Connection, table: str, column: str, col_type: str) -> None:
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def normalise_text(value: object) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def infer_country_from_text(event_name: object, market_name: object = "") -> Tuple[str, str, str]:
    text = normalise_text(f"{event_name} {market_name}")

    def contains_any(venues: set[str]) -> str | None:
        for venue in sorted(venues, key=len, reverse=True):
            token = venue.lower()
            if token in text:
                return venue
        return None

    # Some Betfair event names include country codes or exchange-style tags.
    explicit_patterns = [
        (r"\b(gb|uk)\b", "GB"),
        (r"\b(ire|ie|irish)\b", "IE"),
        (r"\b(aus|australia|australian)\b", "AU"),
        (r"\b(usa|us)\b", "US"),
        (r"\b(can|canada)\b", "CA"),
        (r"\b(sa|south africa)\b", "ZA"),
        (r"\b(fr|france|french)\b", "FR"),
    ]
    for pattern, country in explicit_patterns:
        if re.search(pattern, text):
            return country, COUNTRY_TO_REGION.get(country, "OTHER"), "explicit_text"

    venue_sets = [
        (GB_VENUES, "GB"),
        (IE_VENUES, "IE"),
        (AUS_VENUES, "AU"),
        (US_VENUES, "US"),
        (ZA_VENUES, "ZA"),
        (FR_VENUES, "FR"),
    ]
    for venues, country in venue_sets:
        matched = contains_any(venues)
        if matched:
            return country, COUNTRY_TO_REGION.get(country, "OTHER"), f"venue:{matched}"

    return "UNKNOWN", "UNKNOWN", "unmatched"


def load_overrides() -> pd.DataFrame:
    path = Path(MANUAL_OVERRIDES)
    if not path.exists():
        pd.DataFrame(columns=["market_id", "market_country", "market_region", "note"]).to_csv(path, index=False)
        return pd.DataFrame(columns=["market_id", "market_country", "market_region", "note"])
    try:
        df = pd.read_csv(path)
    except Exception:
        return pd.DataFrame(columns=["market_id", "market_country", "market_region", "note"])
    for col in ["market_id", "market_country", "market_region"]:
        if col not in df.columns:
            df[col] = ""
    return df


def collect_market_rows(conn: sqlite3.Connection) -> pd.DataFrame:
    frames = []
    for table in ["price_snapshots", "candidates", "paper_trades"]:
        if not table_exists(conn, table):
            continue
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        wanted = [c for c in ["market_id", "event_name", "market_name", "start_time_utc"] if c in cols]
        if "market_id" not in wanted:
            continue
        sql = "SELECT DISTINCT " + ", ".join(wanted) + f" FROM {table}"
        df = pd.read_sql_query(sql, conn)
        for col in ["event_name", "market_name", "start_time_utc"]:
            if col not in df.columns:
                df[col] = ""
        df["source_table"] = table
        frames.append(df[["market_id", "event_name", "market_name", "start_time_utc", "source_table"]])
    if not frames:
        return pd.DataFrame(columns=["market_id", "event_name", "market_name", "start_time_utc", "source_table"])
    combined = pd.concat(frames, ignore_index=True)
    combined["market_id"] = combined["market_id"].astype(str)
    combined = combined.sort_values(["market_id", "source_table"]).drop_duplicates("market_id", keep="first")
    return combined


def build_market_map(conn: sqlite3.Connection) -> pd.DataFrame:
    markets = collect_market_rows(conn)
    if markets.empty:
        return markets

    rows = []
    for _, row in markets.iterrows():
        country, region, method = infer_country_from_text(row.get("event_name", ""), row.get("market_name", ""))
        rows.append({
            "market_id": str(row.get("market_id", "")),
            "event_name": row.get("event_name", ""),
            "market_name": row.get("market_name", ""),
            "start_time_utc": row.get("start_time_utc", ""),
            "market_country": country,
            "market_region": region,
            "region_inference_method": method,
            "region_confidence": "high" if method.startswith("venue") or method == "explicit_text" else "low",
        })

    out = pd.DataFrame(rows)
    overrides = load_overrides()
    if not overrides.empty:
        overrides["market_id"] = overrides["market_id"].astype(str)
        out = out.merge(overrides[["market_id", "market_country", "market_region"]].rename(columns={
            "market_country": "override_country",
            "market_region": "override_region",
        }), on="market_id", how="left")
        has_override = out["override_country"].notna() & (out["override_country"].astype(str).str.strip() != "")
        out.loc[has_override, "market_country"] = out.loc[has_override, "override_country"]
        out.loc[has_override, "market_region"] = out.loc[has_override, "override_region"]
        out.loc[has_override, "region_inference_method"] = "manual_override"
        out.loc[has_override, "region_confidence"] = "manual"
        out = out.drop(columns=["override_country", "override_region"])

    out.to_csv(OUTPUT_MARKET_MAP, index=False)
    return out


def apply_region_columns(conn: sqlite3.Connection, market_map: pd.DataFrame) -> None:
    if market_map.empty:
        return
    conn.execute("""
        CREATE TABLE IF NOT EXISTS market_region_map (
            market_id TEXT PRIMARY KEY,
            event_name TEXT,
            market_name TEXT,
            start_time_utc TEXT,
            market_country TEXT,
            market_region TEXT,
            region_inference_method TEXT,
            region_confidence TEXT,
            updated_utc TEXT
        )
    """)

    now = datetime.now(timezone.utc).isoformat()
    for _, row in market_map.iterrows():
        conn.execute("""
            INSERT OR REPLACE INTO market_region_map (
                market_id, event_name, market_name, start_time_utc,
                market_country, market_region, region_inference_method,
                region_confidence, updated_utc
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            row.get("market_id"), row.get("event_name"), row.get("market_name"), row.get("start_time_utc"),
            row.get("market_country"), row.get("market_region"), row.get("region_inference_method"),
            row.get("region_confidence"), now,
        ))

    for table in ["price_snapshots", "candidates", "paper_trades"]:
        if not table_exists(conn, table):
            continue
        ensure_column(conn, table, "market_country", "TEXT")
        ensure_column(conn, table, "market_region", "TEXT")
        conn.execute(f"""
            UPDATE {table}
            SET market_country = (
                    SELECT market_country FROM market_region_map m WHERE m.market_id = {table}.market_id
                ),
                market_region = (
                    SELECT market_region FROM market_region_map m WHERE m.market_id = {table}.market_id
                )
            WHERE market_id IN (SELECT market_id FROM market_region_map)
        """)
    conn.commit()


def load_table(conn: sqlite3.Connection, table: str) -> pd.DataFrame:
    if not table_exists(conn, table):
        return pd.DataFrame()
    try:
        return pd.read_sql_query(f"SELECT * FROM {table}", conn)
    except Exception:
        return pd.DataFrame()


def safe_num(df: pd.DataFrame, cols: List[str]) -> pd.DataFrame:
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def build_regional_summary(conn: sqlite3.Connection, market_map: pd.DataFrame) -> pd.DataFrame:
    snapshots = load_table(conn, "price_snapshots")
    candidates = load_table(conn, "candidates")
    trades = load_table(conn, "paper_trades")

    regions = sorted(set(market_map.get("market_region", pd.Series(dtype=str)).fillna("UNKNOWN").astype(str).tolist()))
    if not regions:
        regions = ["UNKNOWN"]

    rows = []
    for region in regions:
        snap = snapshots[snapshots.get("market_region", "UNKNOWN").fillna("UNKNOWN").astype(str) == region] if not snapshots.empty and "market_region" in snapshots else pd.DataFrame()
        cand = candidates[candidates.get("market_region", "UNKNOWN").fillna("UNKNOWN").astype(str) == region] if not candidates.empty and "market_region" in candidates else pd.DataFrame()
        tr = trades[trades.get("market_region", "UNKNOWN").fillna("UNKNOWN").astype(str) == region] if not trades.empty and "market_region" in trades else pd.DataFrame()

        tr = safe_num(tr.copy(), ["actual_net_profit"])
        closed = tr[tr.get("actual_result", "") != "OPEN"] if not tr.empty and "actual_result" in tr else pd.DataFrame()
        wins = closed[closed.get("actual_result", "") == "TARGET_HIT"] if not closed.empty and "actual_result" in closed else pd.DataFrame()
        losses = closed[closed.get("actual_result", "") == "STOP_HIT"] if not closed.empty and "actual_result" in closed else pd.DataFrame()

        rows.append({
            "market_region": region,
            "market_count": int((market_map[market_map["market_region"].astype(str) == region]["market_id"].nunique()) if not market_map.empty else 0),
            "snapshot_rows": len(snap),
            "candidate_rows": len(cand),
            "paper_trades": len(tr),
            "closed_trades": len(closed),
            "wins": len(wins),
            "losses": len(losses),
            "strike_rate": round((len(wins) / len(closed) * 100), 1) if len(closed) else 0.0,
            "total_pnl": round(float(closed["actual_net_profit"].fillna(0).sum()), 2) if not closed.empty and "actual_net_profit" in closed else 0.0,
            "avg_pnl": round(float(closed["actual_net_profit"].fillna(0).mean()), 3) if not closed.empty and "actual_net_profit" in closed else 0.0,
        })

    out = pd.DataFrame(rows).sort_values(["paper_trades", "snapshot_rows"], ascending=[False, False])
    out.to_csv(OUTPUT_SUMMARY, index=False)
    return out


def build_regional_behaviour() -> Tuple[pd.DataFrame, pd.DataFrame]:
    behaviour_path = Path("composite_behaviour_detail.csv")
    map_path = Path(OUTPUT_MARKET_MAP)
    if not behaviour_path.exists() or not map_path.exists():
        empty = pd.DataFrame()
        empty.to_csv(OUTPUT_BEHAVIOUR, index=False)
        empty.to_csv(OUTPUT_FALSE_POSITIVES, index=False)
        return empty, empty

    detail = pd.read_csv(behaviour_path)
    market_map = pd.read_csv(map_path)
    if detail.empty or market_map.empty or "market_id" not in detail.columns:
        empty = pd.DataFrame()
        empty.to_csv(OUTPUT_BEHAVIOUR, index=False)
        empty.to_csv(OUTPUT_FALSE_POSITIVES, index=False)
        return empty, empty

    detail["market_id"] = detail["market_id"].astype(str)
    market_map["market_id"] = market_map["market_id"].astype(str)
    detail = detail.merge(market_map[["market_id", "market_country", "market_region", "region_confidence"]], on="market_id", how="left")
    detail["market_region"] = detail["market_region"].fillna("UNKNOWN")

    for col in ["actual_net_profit", "composite_behaviour_score", "mfe_ticks", "mae_ticks", "spread_widened_by", "depth_fade_percent"]:
        if col in detail.columns:
            detail[col] = pd.to_numeric(detail[col], errors="coerce")

    rows = []
    group_cols = ["market_region", "composite_behaviour_type"]
    if "composite_behaviour_type" in detail.columns:
        for (region, behaviour), g in detail.groupby(group_cols):
            target = (g.get("actual_result", "") == "TARGET_HIT") if "actual_result" in g else pd.Series([False] * len(g))
            stop = (g.get("actual_result", "") == "STOP_HIT") if "actual_result" in g else pd.Series([False] * len(g))
            rows.append({
                "market_region": region,
                "composite_behaviour_type": behaviour,
                "trades": len(g),
                "target_hit_rate": round(float(target.mean()) * 100, 1) if len(g) else 0.0,
                "stop_hit_rate": round(float(stop.mean()) * 100, 1) if len(g) else 0.0,
                "avg_behaviour_score": round(float(g.get("composite_behaviour_score", pd.Series(dtype=float)).mean()), 1) if "composite_behaviour_score" in g else 0.0,
                "avg_mfe_ticks": round(float(g.get("mfe_ticks", pd.Series(dtype=float)).mean()), 2) if "mfe_ticks" in g else 0.0,
                "avg_mae_ticks": round(float(g.get("mae_ticks", pd.Series(dtype=float)).mean()), 2) if "mae_ticks" in g else 0.0,
                "avg_spread_widened_by": round(float(g.get("spread_widened_by", pd.Series(dtype=float)).mean()), 2) if "spread_widened_by" in g else 0.0,
                "avg_depth_fade_percent": round(float(g.get("depth_fade_percent", pd.Series(dtype=float)).mean()), 1) if "depth_fade_percent" in g else 0.0,
                "total_pnl": round(float(g.get("actual_net_profit", pd.Series(dtype=float)).fillna(0).sum()), 2) if "actual_net_profit" in g else 0.0,
            })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["market_region", "total_pnl", "trades"], ascending=[True, False, False])
    out.to_csv(OUTPUT_BEHAVIOUR, index=False)

    fp_path = Path("composite_false_positive_signatures.csv")
    fp_out = pd.DataFrame()
    if fp_path.exists():
        fp = pd.read_csv(fp_path)
        # Current false-positive signatures are global. Keep them global and flag until regional detail grows.
        fp_out = fp.copy()
        fp_out.insert(0, "market_region", "GLOBAL_UNSEGMENTED")
    fp_out.to_csv(OUTPUT_FALSE_POSITIVES, index=False)
    return out, fp_out


def build_recommendations(summary: pd.DataFrame, behaviour: pd.DataFrame, market_map: pd.DataFrame) -> Dict[str, object]:
    unknown_count = int((market_map["market_region"].astype(str) == "UNKNOWN").sum()) if not market_map.empty else 0
    total_markets = int(len(market_map)) if not market_map.empty else 0
    recs = [
        "Keep UK/IE as the baseline model until regional buckets have meaningful closed trade samples.",
        "Do not merge Australia/USA/minor regions into UK/IE calibration without region-specific validation.",
        "Use regional_market_dashboard.py to compare candidate flow, strike rate, spread behaviour and false-positive signatures by region.",
    ]
    if unknown_count:
        recs.append(f"{unknown_count}/{total_markets} markets could not be confidently mapped. Add rows to market_region_overrides.csv for recurring unknown venues.")
    if not summary.empty:
        low_sample = summary[(pd.to_numeric(summary.get("closed_trades", 0), errors="coerce") < 50) & (summary["paper_trades"] > 0)]
        if not low_sample.empty:
            recs.append("Some regions have paper trades but too few closed trades for reliable conclusions. Treat region stats as exploratory.")
    return {
        "generated_from": "regional_market_intelligence_v12_2",
        "note": "Research-only market segmentation. This prepares separate regional models but does not change scanner or trading logic.",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "market_map_rows": total_markets,
        "unknown_market_rows": unknown_count,
        "recommendations": recs,
    }


def main() -> None:
    if not Path(DB_PATH).exists():
        raise SystemExit("betfair_trading_lab.db not found. Run from the project folder.")

    conn = connect()
    try:
        market_map = build_market_map(conn)
        apply_region_columns(conn, market_map)
        summary = build_regional_summary(conn, market_map)
        behaviour, fp = build_regional_behaviour()
        rec = build_recommendations(summary, behaviour, market_map)
        Path(OUTPUT_RECOMMENDATIONS).write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")
    finally:
        conn.close()

    print("\n" + "=" * 80)
    print("REGIONAL MARKET INTELLIGENCE v12.2")
    print("=" * 80)
    print(f"Markets mapped: {len(market_map)}")
    if not market_map.empty:
        print("\nMarket regions:")
        print(market_map["market_region"].value_counts(dropna=False).to_string())
    print("\nRegional summary:")
    if summary.empty:
        print("No regional summary available yet.")
    else:
        print(summary.to_string(index=False))
    print("\nSaved:")
    for name in [OUTPUT_MARKET_MAP, OUTPUT_SUMMARY, OUTPUT_BEHAVIOUR, OUTPUT_FALSE_POSITIVES, OUTPUT_RECOMMENDATIONS, MANUAL_OVERRIDES]:
        print(f"- {name}")


if __name__ == "__main__":
    main()
