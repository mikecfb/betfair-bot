from pathlib import Path
import json
import pandas as pd

from uk_ire_execution_realism_v16_11.uk_ire_execution_realism import run_execution_realism, write_api_compliance


def test_execution_realism_smoke():
    root = Path.cwd()
    rec = run_execution_realism(root)
    assert rec["mode"] == "RESEARCH_ONLY_NO_LIVE_BETTING"
    assert rec["api_compliance"]["calls_betfair_api"] is False
    assert (root / "Exports/uk_ire_execution_realism_summary_v16_11.csv").exists()
    assert (root / "Exports/uk_ire_execution_realism_recommendations_v16_11.json").exists()
    summary = pd.read_csv(root / "Exports/uk_ire_execution_realism_summary_v16_11.csv")
    assert not summary.empty
    assert {"optimistic", "base", "conservative"}.issubset(set(summary["regime"]))


def test_api_compliance():
    result = write_api_compliance(Path.cwd())
    assert result["status"] == "PASS"
    assert result["order_placement"] is False
