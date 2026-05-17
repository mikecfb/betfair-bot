import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from uk_ire_confirmation_layer_v16_8.confirmation_layer import run_analysis


class ConfirmationLayerTests(unittest.TestCase):
    def test_confirmation_layer_outputs_valid_json_and_csvs(self):
        with tempfile.TemporaryDirectory() as td:
            exports = Path(td) / "Exports"
            exports.mkdir()
            rows = []
            for i in range(120):
                rows.append({
                    "scan_time_utc": f"2026-05-10T12:{i%60:02d}:00+00:00",
                    "event_name": "Test UK",
                    "market_name": "Test Market",
                    "runner_name": f"Runner {i}",
                    "minutes_to_start": 12 if i % 3 else 50,
                    "best_back": 6.0 if i % 4 else 2.2,
                    "best_lay": 6.2,
                    "spread_ticks": 1 if i < 80 else 8,
                    "back_size": 20.0,
                    "lay_size": 20.0,
                    "total_matched": 20000 if i < 90 else 300,
                    "momentum_ticks": 1 if i % 2 else 0,
                    "acceleration_ticks": 1,
                    "quality_score": 80,
                    "quality_grade": "A" if i < 70 else "B",
                    "projected_one_tick_profit": 0.05,
                    "hit_1_tick_target": i % 2 == 0,
                    "hit_1_tick_stop": i % 5 == 0,
                    "first_hit": "TARGET_1" if i % 2 == 0 else "STOP_1",
                    "max_favourable_ticks": 2,
                    "max_adverse_ticks": -1,
                    "final_ticks": 1,
                })
            pd.DataFrame(rows).to_csv(exports / "quality_outcome_validation_detail.csv", index=False)
            outputs = run_analysis(exports)
            for p in outputs.values():
                self.assertTrue(p.exists())
            data = json.loads((exports / "uk_ire_confirmation_recommendations_v16_8.json").read_text())
            self.assertEqual(data["mode"], "RESEARCH_ONLY_NO_LIVE_BETTING")
            out = pd.read_csv(exports / "uk_ire_confirmation_candidates_v16_8.csv")
            self.assertIn("confirmation_decision_v16_8", out.columns)
            self.assertEqual(len(out), 120)
            self.assertTrue((out["confirmation_decision_v16_8"] == "BLOCK_MARKET_STRUCTURE").any())


if __name__ == "__main__":
    unittest.main()
