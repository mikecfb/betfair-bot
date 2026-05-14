from __future__ import annotations

from pathlib import Path
import shutil

# Single source of truth for project paths.
# This file is intentionally simple so older scripts can import it safely.
ROOT_DIR = Path(__file__).resolve().parents[1]
ENGINES_DIR = ROOT_DIR / "Engines"
DASHBOARDS_DIR = ROOT_DIR / "Dashboards"
EXPORTS_DIR = ROOT_DIR / "Exports"
ARCHIVE_DIR = ROOT_DIR / "Archive"
RESEARCH_RUNS_DIR = ROOT_DIR / "research_runs"
DB_PATH = ROOT_DIR / "betfair_trading_lab.db"
CONFIG_PATH = ROOT_DIR / "strategy_config.json"

GENERATED_PATTERNS = (
    "*_summary.csv",
    "*_detail.csv",
    "*_examples.csv",
    "*_recommendations.json",
    "*_diagnostics.csv",
    "*_analysis.csv",
    "*_shocks.csv",
    "*_signatures.csv",
    "*_scorecard.csv",
    "*_summary.json",
    "live_component_weights.json",
    "strategy_recommendation.json",
    "quality_candidates.csv",
    "quality_score_summary.csv",
    "quality_component_validation_summary.csv",
    "quality_outcome_validation_detail.csv",
    "quality_outcome_validation_summary.csv",
    "strategy_backtest_detail.csv",
    "strategy_backtest_results.csv",
    "temporal_edge_detail.csv",
    "temporal_edge_summary.csv",
    "trade_lifecycle_detail.csv",
    "trade_replay_detail.csv",
    "v12_latest_research_summary.json",
    "v12_latest_research_scorecard.csv",
)

def ensure_dirs() -> None:
    for folder in (ENGINES_DIR, DASHBOARDS_DIR, EXPORTS_DIR, ARCHIVE_DIR, RESEARCH_RUNS_DIR):
        folder.mkdir(exist_ok=True)

def project_file(name: str) -> Path:
    return ROOT_DIR / name

def engine_file(name: str) -> Path:
    return ENGINES_DIR / name

def dashboard_file(name: str) -> Path:
    return DASHBOARDS_DIR / name

def export_file(name: str) -> Path:
    return EXPORTS_DIR / name

def mirror_exports_to_root(overwrite: bool = False) -> int:
    """Copy generated outputs from Exports back to root for legacy scripts.
    This keeps old scripts working while the project is being refactored.
    """
    ensure_dirs()
    count = 0
    if not EXPORTS_DIR.exists():
        return 0
    for src in EXPORTS_DIR.iterdir():
        if not src.is_file():
            continue
        dst = ROOT_DIR / src.name
        if overwrite or not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime:
            shutil.copy2(src, dst)
            count += 1
    return count

def mirror_root_outputs_to_exports(overwrite: bool = True) -> int:
    """Copy generated research outputs from root into Exports.
    Leaves root copies in place for compatibility during v12.3.
    """
    ensure_dirs()
    count = 0
    matched = set()
    for pattern in GENERATED_PATTERNS:
        for src in ROOT_DIR.glob(pattern):
            if not src.is_file() or src.name in matched:
                continue
            if src.parent == EXPORTS_DIR:
                continue
            dst = EXPORTS_DIR / src.name
            if overwrite or not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime:
                shutil.copy2(src, dst)
                count += 1
            matched.add(src.name)
    return count
