# portfolio_intelligence_centre_v19_1.py
# Research-only, export-driven Streamlit dashboard.
# Plain-English command layer + research drill-down.
# Does NOT connect to Betfair, does NOT read/write DB, does NOT place orders.

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st


APP_TITLE = "Portfolio Intelligence & Comparative Research Control Centre v19.1"
ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "Exports"

EXPORT_FOLDERS = {
    "Expectancy / Early Edge": EXPORTS / "ExpectancyValidation_v19_1",
    "Forward Stability": EXPORTS / "ForwardStabilityValidation_v19_1",
    "Execution Realism": EXPORTS / "ExecutionRealismValidation_v19_1",
    "Fill / Queue Viability": EXPORTS / "FillQualityQueueViability_v19_1",
    "Shadow Discovery Paper Trader": EXPORTS / "ShadowDiscoveryPaperTrader_v19_1",
    "Adverse Sequencing / Current Advanced Bot": EXPORTS / "AdverseSequencingPortfolioRealism_v19_1",
}

KEY_FILES = {
    "shadow_bankroll_curve": ("Shadow Discovery Paper Trader", "shadow_bankroll_curve_v19_1.csv"),
    "shadow_go_no_go": ("Shadow Discovery Paper Trader", "shadow_discovery_go_no_go_v19_1.json"),
    "stress_summary": ("Adverse Sequencing / Current Advanced Bot", "stress_survivability_summary_v19_1.csv"),
    "portfolio_go_no_go": ("Adverse Sequencing / Current Advanced Bot", "portfolio_realism_go_no_go_v19_1.json"),
    "family_fragility": ("Adverse Sequencing / Current Advanced Bot", "family_fragility_ranking_v19_1.csv"),
    "governance": ("Adverse Sequencing / Current Advanced Bot", "portfolio_governance_effectiveness_v19_1.csv"),
}


def safe_read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        try:
            return pd.read_csv(path, encoding="latin1")
        except Exception:
            return pd.DataFrame()


def safe_read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {"value": data}
    except Exception:
        return {}


def locate_file(folder_label: str, filename: str) -> Path:
    return EXPORT_FOLDERS[folder_label] / filename


def normalise_col_map(df: pd.DataFrame) -> Dict[str, str]:
    return {str(c).strip().lower(): c for c in df.columns}


def find_first_column(df: pd.DataFrame, candidates: List[str]) -> Optional[str]:
    cmap = normalise_col_map(df)
    for c in candidates:
        if c.lower() in cmap:
            return cmap[c.lower()]
    # fuzzy contains fallback
    for low, original in cmap.items():
        for c in candidates:
            if c.lower() in low:
                return original
    return None


def numeric_value_from_json(data: Dict[str, Any], keys: List[str]) -> Optional[float]:
    for key in keys:
        for actual, value in data.items():
            if actual.lower() == key.lower():
                try:
                    return float(value)
                except Exception:
                    pass
    for actual, value in data.items():
        low = actual.lower()
        if any(k.lower() in low for k in keys):
            try:
                return float(value)
            except Exception:
                pass
    return None


def text_value_from_json(data: Dict[str, Any], keys: List[str], default: str = "UNKNOWN") -> str:
    for key in keys:
        for actual, value in data.items():
            if actual.lower() == key.lower():
                return str(value)
    for actual, value in data.items():
        low = actual.lower()
        if any(k.lower() in low for k in keys):
            return str(value)
    return default


def infer_curve_profit(df: pd.DataFrame) -> Tuple[Optional[float], Optional[float], Optional[float], Optional[str]]:
    """Return start_bank, end_bank, profit, value_col."""
    if df.empty:
        return None, None, None, None
    value_col = find_first_column(df, [
        "bankroll", "bank", "equity", "balance", "cumulative_pnl", "cumulative_profit",
        "running_pnl", "total_pnl", "pnl"
    ])
    if value_col is None:
        numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(pd.to_numeric(df[c], errors="coerce"))]
        if not numeric_cols:
            return None, None, None, None
        value_col = numeric_cols[-1]
    series = pd.to_numeric(df[value_col], errors="coerce").dropna()
    if series.empty:
        return None, None, None, value_col
    start = float(series.iloc[0])
    end = float(series.iloc[-1])
    # If the column itself is pnl/cumulative pnl, treat final value as profit unless it obviously starts away from zero.
    if "pnl" in value_col.lower() or "profit" in value_col.lower():
        profit = end if abs(start) < 1e-9 else end - start
    else:
        profit = end - start
    return start, end, profit, value_col


def extract_phase_profit(label: str, folder: Path) -> Dict[str, Any]:
    """Best-effort phase profit extraction from common v19.1 export files."""
    result = {
        "stage": label,
        "folder": str(folder.relative_to(ROOT)) if folder.exists() else str(folder),
        "status": "missing folder" if not folder.exists() else "found",
        "profit": None,
        "source_file": None,
        "source_detail": None,
        "verdict": "UNKNOWN",
        "drawdown": None,
        "collapse_risk": "UNKNOWN",
    }
    if not folder.exists():
        return result

    # Prefer known go/no-go JSON summaries because they often contain final total pnl.
    for jf in folder.glob("*.json"):
        data = safe_read_json(jf)
        if not data:
            continue
        pnl = numeric_value_from_json(data, [
            "total_pnl", "ungoverned_total_pnl", "governed_total_pnl", "final_pnl",
            "profit", "net_profit", "portfolio_total_pnl", "shadow_total_pnl"
        ])
        dd = numeric_value_from_json(data, [
            "worst_drawdown", "max_drawdown", "drawdown", "portfolio_max_drawdown"
        ])
        verdict = text_value_from_json(data, ["decision", "verdict", "go_no_go", "status"], result["verdict"])
        risk = text_value_from_json(data, ["collapse_risk_estimate", "collapse_risk", "risk"], result["collapse_risk"])
        if pnl is not None:
            result.update({
                "profit": pnl,
                "source_file": jf.name,
                "source_detail": "JSON total/profit field",
                "verdict": verdict,
                "drawdown": dd,
                "collapse_risk": risk,
            })
            return result
        if dd is not None or verdict != "UNKNOWN" or risk != "UNKNOWN":
            result.update({"verdict": verdict, "drawdown": dd, "collapse_risk": risk, "source_file": jf.name})

    # Then try equity/bankroll curves.
    preferred_patterns = ["*bankroll*curve*.csv", "*equity*curve*.csv", "*portfolio*curve*.csv", "*pnl*.csv"]
    seen = set()
    for pattern in preferred_patterns:
        for cf in folder.glob(pattern):
            if cf in seen:
                continue
            seen.add(cf)
            df = safe_read_csv(cf)
            start, end, profit, col = infer_curve_profit(df)
            if profit is not None:
                result.update({
                    "profit": profit,
                    "source_file": cf.name,
                    "source_detail": f"curve delta using column '{col}'",
                    "drawdown": result.get("drawdown"),
                })
                return result

    # Last resort: scan CSVs for total pnl style columns.
    for cf in folder.glob("*.csv"):
        df = safe_read_csv(cf)
        if df.empty:
            continue
        pnl_col = find_first_column(df, ["total_pnl", "net_pnl", "profit", "pnl", "portfolio_pnl"])
        if pnl_col:
            vals = pd.to_numeric(df[pnl_col], errors="coerce").dropna()
            if not vals.empty:
                result.update({
                    "profit": float(vals.iloc[-1]),
                    "source_file": cf.name,
                    "source_detail": f"last numeric value from '{pnl_col}'",
                })
                return result
    result["status"] = "found, no profit field detected"
    return result


def money(v: Optional[float]) -> str:
    if v is None:
        return "Not available"
    return f"£{v:,.2f}" if v >= 0 else f"-£{abs(v):,.2f}"


def plain_status_for_profit(v: Optional[float]) -> Tuple[str, str]:
    if v is None:
        return "⚪ Unknown", "No reliable profit/loss number found in exports."
    if v > 0:
        return "🟢 Profit", "Positive result after this phase."
    if v < 0:
        return "🔴 Loss", "Negative result after this phase."
    return "🟠 Flat", "No profit or loss detected."


def colour_risk(risk: str) -> str:
    r = str(risk).upper()
    if "LOW" in r:
        return "🟢 LOW"
    if "MEDIUM" in r or "MODERATE" in r:
        return "🟠 MEDIUM"
    if "HIGH" in r or "COLLAPSE" in r:
        return "🔴 HIGH"
    return f"⚪ {risk}"


def build_phase_table() -> pd.DataFrame:
    rows = [extract_phase_profit(label, folder) for label, folder in EXPORT_FOLDERS.items()]
    df = pd.DataFrame(rows)
    if not df.empty:
        df["profit_display"] = df["profit"].apply(money)
        df["drawdown_display"] = df["drawdown"].apply(money)
        df["plain_status"] = df["profit"].apply(lambda x: plain_status_for_profit(x)[0])
    return df


def load_named_exports() -> Dict[str, Any]:
    data: Dict[str, Any] = {}
    for key, (folder_label, filename) in KEY_FILES.items():
        path = locate_file(folder_label, filename)
        data[key] = safe_read_json(path) if filename.endswith(".json") else safe_read_csv(path)
    return data


def section_explainer(text: str):
    with st.expander("Why this matters"):
        st.write(text)


def main():
    st.set_page_config(page_title="Portfolio Intelligence Centre", layout="wide")
    st.title("Portfolio Intelligence & Comparative Research Control Centre")
    st.caption("Research-only. Export-driven. No Betfair API. No DB writes. No live betting. Which is reassuring, because accidental betting robots are frowned upon by reality.")

    st.sidebar.header("View mode")
    mode = st.sidebar.radio("Choose dashboard mode", ["Command Mode", "Research Mode"], index=0)
    st.sidebar.markdown("---")
    st.sidebar.caption(f"Project root detected: `{ROOT}`")

    phase_df = build_phase_table()
    named = load_named_exports()

    portfolio_go = named.get("portfolio_go_no_go", {}) if isinstance(named.get("portfolio_go_no_go"), dict) else {}
    shadow_go = named.get("shadow_go_no_go", {}) if isinstance(named.get("shadow_go_no_go"), dict) else {}

    current_profit = None
    early_profit = None
    if not phase_df.empty:
        early_row = phase_df[phase_df["stage"].str.contains("Expectancy|Early", case=False, na=False)]
        current_row = phase_df[phase_df["stage"].str.contains("Adverse|Current", case=False, na=False)]
        if not early_row.empty:
            early_profit = early_row.iloc[0].get("profit")
        if not current_row.empty:
            current_profit = current_row.iloc[0].get("profit")

    decision = text_value_from_json(portfolio_go, ["decision", "verdict", "status"], "UNKNOWN")
    collapse_risk = text_value_from_json(portfolio_go, ["collapse_risk_estimate", "collapse_risk", "risk"], "UNKNOWN")
    worst_dd = numeric_value_from_json(portfolio_go, ["worst_drawdown", "max_drawdown", "drawdown"])
    ungoverned = numeric_value_from_json(portfolio_go, ["ungoverned_total_pnl"])
    governed = numeric_value_from_json(portfolio_go, ["governed_total_pnl", "governed_pnl", "governance_total_pnl"])
    if current_profit is None and ungoverned is not None:
        current_profit = ungoverned

    if mode == "Command Mode":
        st.subheader("Plain-English Performance Summary")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Early-stage bot profit/loss", money(early_profit))
        col2.metric("Current advanced bot profit/loss", money(current_profit))
        if early_profit is not None and current_profit is not None:
            col3.metric("Change from early to current", money(current_profit - early_profit))
        else:
            col3.metric("Change from early to current", "Not available")
        col4.metric("Worst drawdown", money(worst_dd))

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Current verdict", decision)
        c2.metric("Collapse risk", colour_risk(collapse_risk))
        c3.metric("Ungoverned profit/loss", money(ungoverned))
        c4.metric("Governed profit/loss", money(governed))

        section_explainer(
            "This section converts the research exports into simple accounting: what the earlier bot made or lost, "
            "what the current advanced realism-tested version made or lost, and how much drawdown it suffered along the way."
        )

        st.markdown("### What this means")
        if current_profit is None:
            st.warning("I cannot find a reliable current profit/loss number in the available exports.")
        elif current_profit > 0 and worst_dd is not None and worst_dd < 0:
            st.success(
                f"The current advanced bot is profitable on the loaded exports: {money(current_profit)}. "
                f"However, it endured a worst drawdown of {money(worst_dd)}, so the main issue is not edge existence, "
                "it is selectivity and survivability under stress."
            )
        elif current_profit > 0:
            st.success(f"The current advanced bot is profitable on the loaded exports: {money(current_profit)}.")
        elif current_profit < 0:
            st.error(f"The current advanced bot is losing money on the loaded exports: {money(current_profit)}.")
        else:
            st.warning("The current advanced bot appears flat on the loaded exports.")

        if early_profit is not None and current_profit is not None:
            if current_profit > early_profit:
                st.info(f"Progression: current advanced bot is ahead of the early-stage result by {money(current_profit - early_profit)}.")
            elif current_profit < early_profit:
                st.warning(f"Progression: current advanced bot is behind the early-stage result by {money(early_profit - current_profit)}.")
            else:
                st.info("Progression: current and early-stage profit are the same on detected export values.")
        else:
            st.info("Progression comparison is partial because one or more phase exports did not expose a clear profit/loss field.")

        st.markdown("### Profit/loss by bot phase")
        display_cols = ["plain_status", "stage", "profit_display", "drawdown_display", "verdict", "collapse_risk", "source_file", "source_detail"]
        available_display_cols = [c for c in display_cols if c in phase_df.columns]
        st.dataframe(phase_df[available_display_cols], use_container_width=True, hide_index=True)

        st.markdown("### Simple profit progression chart")
        chart_df = phase_df.dropna(subset=["profit"]).copy()
        if not chart_df.empty:
            st.line_chart(chart_df.set_index("stage")["profit"])
        else:
            st.info("No chart shown because no phase profit/loss values were detected.")

        st.markdown("### Family leaderboard")
        family = named.get("family_fragility")
        if isinstance(family, pd.DataFrame) and not family.empty:
            st.dataframe(family, use_container_width=True, hide_index=True)
        else:
            st.info("Family fragility/ranking export not found or empty.")

        st.markdown("### Governance comparison")
        gov = named.get("governance")
        if isinstance(gov, pd.DataFrame) and not gov.empty:
            st.dataframe(gov, use_container_width=True, hide_index=True)
        else:
            if governed is not None or ungoverned is not None:
                st.write({"ungoverned_total_pnl": money(ungoverned), "governed_total_pnl": money(governed)})
            else:
                st.info("Governance export not found or does not expose simple profit fields.")

    else:
        st.subheader("Research Mode: Loaded Export Diagnostics")
        st.markdown("### Export folder status")
        status_rows = []
        for label, folder in EXPORT_FOLDERS.items():
            status_rows.append({
                "phase": label,
                "folder": str(folder.relative_to(ROOT)),
                "exists": folder.exists(),
                "csv_files": len(list(folder.glob("*.csv"))) if folder.exists() else 0,
                "json_files": len(list(folder.glob("*.json"))) if folder.exists() else 0,
            })
        st.dataframe(pd.DataFrame(status_rows), use_container_width=True, hide_index=True)

        st.markdown("### Full phase extraction table")
        st.dataframe(phase_df, use_container_width=True, hide_index=True)

        st.markdown("### Shadow bankroll curve")
        curve = named.get("shadow_bankroll_curve")
        if isinstance(curve, pd.DataFrame) and not curve.empty:
            st.dataframe(curve.head(250), use_container_width=True)
            start, end, profit, col = infer_curve_profit(curve)
            if col:
                st.line_chart(pd.to_numeric(curve[col], errors="coerce"))
        else:
            st.info("Shadow bankroll curve missing or unreadable.")

        st.markdown("### Portfolio go/no-go JSON")
        st.json(portfolio_go if portfolio_go else {"status": "missing or unreadable"})

        st.markdown("### Shadow discovery go/no-go JSON")
        st.json(shadow_go if shadow_go else {"status": "missing or unreadable"})

        for title, key in [
            ("Stress survivability summary", "stress_summary"),
            ("Family fragility ranking", "family_fragility"),
            ("Governance effectiveness", "governance"),
        ]:
            st.markdown(f"### {title}")
            obj = named.get(key)
            if isinstance(obj, pd.DataFrame) and not obj.empty:
                st.dataframe(obj, use_container_width=True, hide_index=True)
            else:
                st.info(f"{title} missing or unreadable.")

    st.markdown("---")
    st.caption("Read-only dashboard. It reads CSV/JSON exports only. No API calls, no DB writes, no strategy mutation.")


if __name__ == "__main__":
    main()
