from __future__ import annotations

"""
v15.0 Schema Registry
Central helpers for tolerant CSV/dataframe normalisation.
This is deliberately dependency-light and research-only.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Any
import json
import pandas as pd


@dataclass
class FieldSpec:
    canonical: str
    aliases: List[str] = field(default_factory=list)
    dtype: str = "string"  # string, numeric, datetime
    default: Any = ""


TRADE_VISIBILITY_SCHEMA: List[FieldSpec] = [
    FieldSpec("source", [], "string", "UNKNOWN"),
    FieldSpec("mode", [], "string", "UNKNOWN"),
    FieldSpec("opened_time_utc", ["scan_time_utc", "generated_utc", "opened_at", "timestamp_utc"], "string", ""),
    FieldSpec("closed_time_utc", ["closed_at", "exit_time_utc"], "string", ""),
    FieldSpec("strategy", ["policy", "execution_policy", "simulated_strategy", "decision"], "string", "SIMULATED"),
    FieldSpec("event_name", ["event", "race_name"], "string", ""),
    FieldSpec("market_name", ["market", "market_type"], "string", ""),
    FieldSpec("runner_name", ["selection_name", "runner", "horse"], "string", ""),
    FieldSpec("entry_price", ["best_back", "back_price", "entry_odds"], "numeric", 0.0),
    FieldSpec("exit_price", ["exit_odds"], "numeric", 0.0),
    FieldSpec("stake", ["paper_stake", "simulated_stake"], "numeric", 10.0),
    FieldSpec("profit", ["simulated_profit", "profit_proxy", "net_profit", "expected_profit", "actual_net_profit"], "numeric", 0.0),
    FieldSpec("result", ["simulated_result", "decision", "actual_result"], "string", "SIMULATED"),
    FieldSpec("confidence_score", ["confidence"], "numeric", 0.0),
    FieldSpec("behavioural_archetype", ["archetype"], "string", ""),
    FieldSpec("market_regime", ["regime"], "string", ""),
    FieldSpec("notes", [], "string", ""),
]


def _as_series(value: Any, index: pd.Index, default: Any = "") -> pd.Series:
    """Return a pandas Series regardless of whether value is Series, scalar, None, list."""
    if isinstance(value, pd.Series):
        return value.reindex(index)
    if value is None:
        return pd.Series([default] * len(index), index=index)
    if isinstance(value, list):
        if len(value) == len(index):
            return pd.Series(value, index=index)
        return pd.Series([default] * len(index), index=index)
    return pd.Series([value] * len(index), index=index)


def pick_column(df: pd.DataFrame, spec: FieldSpec) -> pd.Series:
    for name in [spec.canonical] + list(spec.aliases):
        if name in df.columns:
            return _as_series(df[name], df.index, spec.default)
    return _as_series(spec.default, df.index, spec.default)


def coerce_series(series: pd.Series, dtype: str, default: Any) -> pd.Series:
    if dtype == "numeric":
        return pd.to_numeric(series, errors="coerce").fillna(default)
    if dtype == "datetime":
        return pd.to_datetime(series, errors="coerce", utc=True).astype(str).replace("NaT", "")
    return series.fillna(default).astype(str)


def normalise_dataframe(df: pd.DataFrame, schema: Iterable[FieldSpec]) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for spec in schema:
        out[spec.canonical] = coerce_series(pick_column(df, spec), spec.dtype, spec.default)
    return out.reset_index(drop=True)


def normalise_trade_visibility(df: pd.DataFrame, source: str = "UNKNOWN", mode: str = "REPLAY_SIMULATED_PAPER") -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=[s.canonical for s in TRADE_VISIBILITY_SCHEMA])
    out = normalise_dataframe(df, TRADE_VISIBILITY_SCHEMA)
    if not out.empty:
        out["source"] = source
        out["mode"] = mode
    return out


def export_schema_registry(path: Path) -> None:
    payload = {
        "generated_by": "schema_registry_v15_0",
        "schemas": {
            "trade_visibility": [spec.__dict__ for spec in TRADE_VISIBILITY_SCHEMA],
        },
        "purpose": "Central alias/type/default contract to stop CSV drift breaking dashboards and bridges.",
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


if __name__ == "__main__":
    export_schema_registry(Path("schema_registry_v15_0_export.json"))
    print("OK schema registry exported.")
