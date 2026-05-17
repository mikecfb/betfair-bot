import json
from pathlib import Path
import tempfile
import pandas as pd
from uk_ire_execution_state_engine_v16_13.uk_ire_execution_state_engine import run

def test_engine_smoke(tmp_path):
    exports = tmp_path / "Exports"
    exports.mkdir()
    df = pd.DataFrame({
        "trade_id": [1,1,2,2,3,3],
        "delay_seconds": [0,30,0,30,0,30],
        "delayed_entry_price": [2.5,2.4,12,11,5,5],
        "delayed_spread_ticks": [4,1,5,1,2,1],
        "delayed_total_matched": [100,2000,50,1500,500,800],
        "liquidity_change_pct": [-20,40,-50,80,5,20],
        "spread_change": [2,-1,3,-2,0,-1],
        "mfe_ticks_after_delay": [1,4,0,3,1,2],
        "mae_ticks_after_delay": [-4,-1,-6,-1,-2,-1],
        "final_ticks_after_delay": [-2,2,-3,1,0,1],
        "target_first": [False, True, False, True, False, True],
        "stop_first": [True, False, True, False, True, False],
        "phase2_decision_v16_10": ["BLOCK_DELAYED_ENTRY","PRIORITY_DELAYED_ENTRY_TEST","BLOCK_DELAYED_ENTRY","PRIORITY_DELAYED_ENTRY_TEST","WATCH_DELAYED_ENTRY","PRIORITY_DELAYED_ENTRY_TEST"],
        "odds_band_v16_10": ["1.8-3","1.8-3","10-20","10-20","3-6","3-6"],
        "spread_band_v16_10": ["3-4","0-1","5+","0-1","2","0-1"],
    })
    df.to_csv(exports / "uk_ire_delayed_entry_replay_v16_10.csv", index=False)
    outputs = run(exports)
    assert Path(outputs["execution_state_detail"]).exists()
    rec = json.load(open(outputs["recommendations"], encoding="utf-8"))
    assert rec["mode"] == "RESEARCH_ONLY_NO_LIVE_BETTING"
    comp = json.load(open(outputs["api_compliance"], encoding="utf-8"))
    assert comp["api_calls"] == 0
    assert comp["places_orders"] is False
