
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from uk_ire_delayed_entry_replay_v16_10.uk_ire_delayed_entry_replay import build_delayed_entry_replay


class TestDelayedEntryReplay(unittest.TestCase):
    def test_outputs_and_json_are_valid(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            detail = pd.DataFrame([
                {"trade_id": 1, "minutes_since_entry": 0.0, "current_best_back": 5.0, "tick_move_from_entry": 0, "spread_ticks": 2, "total_matched": 1000},
                {"trade_id": 1, "minutes_since_entry": 0.3, "current_best_back": 4.8, "tick_move_from_entry": 1, "spread_ticks": 1, "total_matched": 1200},
                {"trade_id": 1, "minutes_since_entry": 1.0, "current_best_back": 4.6, "tick_move_from_entry": 2, "spread_ticks": 1, "total_matched": 1500},
                {"trade_id": 2, "minutes_since_entry": 0.0, "current_best_back": 8.0, "tick_move_from_entry": 0, "spread_ticks": 6, "total_matched": 100},
                {"trade_id": 2, "minutes_since_entry": 0.5, "current_best_back": 8.4, "tick_move_from_entry": -1, "spread_ticks": 7, "total_matched": 90},
            ])
            summary = pd.DataFrame([
                {"trade_id": 1, "event_name": "A", "market_name": "M", "runner_name": "R", "entry_price": 5.0, "actual_result": "TARGET_HIT"},
                {"trade_id": 2, "event_name": "B", "market_name": "M", "runner_name": "S", "entry_price": 8.0, "actual_result": "STOP_HIT"},
            ])
            detail_path = root / "trade_replay_detail.csv"
            summary_path = root / "trade_replay_summary.csv"
            detail.to_csv(detail_path, index=False)
            summary.to_csv(summary_path, index=False)

            outs = build_delayed_entry_replay(detail_path, summary_path, None, root / "Exports", delays=(0, 15, 30))
            for p in outs.values():
                self.assertTrue(Path(p).exists())

            rec = json.loads(Path(outs["recommendations"]).read_text())
            self.assertEqual(rec["mode"], "RESEARCH_ONLY_NO_LIVE_BETTING")
            self.assertGreater(rec["source"]["replay_rows"], 0)


if __name__ == "__main__":
    unittest.main()
