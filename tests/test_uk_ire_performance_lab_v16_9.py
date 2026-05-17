
import shutil
import tempfile
import unittest
from pathlib import Path
import pandas as pd
import json

from uk_ire_performance_lab_v16_9.uk_ire_performance_lab import run

class TestUKIREPerformanceLab(unittest.TestCase):
    def test_pipeline_outputs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            exp = root / "Exports"
            exp.mkdir()

            detail = []
            for tid in range(1, 4):
                for step, mins in enumerate([0, 0.25, 0.5, 1.0]):
                    detail.append({
                        "trade_id": tid,
                        "step": step,
                        "scan_time_utc": "2026-05-10T12:00:00+00:00",
                        "minutes_since_entry": mins,
                        "event_name": "Test",
                        "market_name": "Test",
                        "runner_name": f"Runner {tid}",
                        "entry_price": 3.0,
                        "current_best_back": 3.0 - step * 0.1,
                        "current_best_lay": 3.1,
                        "spread_ticks": 1,
                        "total_matched": 1000 + step * 100,
                        "momentum_ticks_step": 1 if step > 0 else 0,
                        "tick_move_from_entry": step,
                        "target_hit_here": step >= 1,
                        "stop_hit_here": False,
                    })
            pd.DataFrame(detail).to_csv(exp / "trade_replay_detail.csv", index=False)
            pd.DataFrame([
                {"trade_id": 1, "actual_net_profit": 1.0, "actual_result": "TARGET_HIT", "entry_price": 3.0, "first_hit": "TARGET_FIRST"},
                {"trade_id": 2, "actual_net_profit": 1.0, "actual_result": "TARGET_HIT", "entry_price": 3.0, "first_hit": "TARGET_FIRST"},
                {"trade_id": 3, "actual_net_profit": 1.0, "actual_result": "TARGET_HIT", "entry_price": 3.0, "first_hit": "TARGET_FIRST"},
            ]).to_csv(exp / "trade_replay_summary.csv", index=False)
            pd.DataFrame([
                {"trade_id": 1, "actual_net_profit": 1.0, "entry_price": 3.0},
                {"trade_id": 2, "actual_net_profit": 1.0, "entry_price": 3.0},
                {"trade_id": 3, "actual_net_profit": 1.0, "entry_price": 3.0},
            ]).to_csv(exp / "trade_lifecycle_detail.csv", index=False)
            pd.DataFrame([{"mode":"TEST", "profit": 3.0}]).to_csv(exp / "paper_trades_summary_v16.csv", index=False)
            pd.DataFrame([{"profit": 1.0},{"profit": -1.0}]).to_csv(exp / "paper_trades_closed_v16.csv", index=False)

            old = Path.cwd()
            try:
                # run with explicit path
                outputs = run(exp)
            finally:
                pass

            for p in outputs.values():
                self.assertTrue(Path(p).exists())

            payload = json.loads((exp / "uk_ire_paper_trade_dashboard_summary_v16_9.json").read_text())
            self.assertEqual(payload["status"], "READY")
            self.assertGreater(payload["source_rows"], 0)

if __name__ == "__main__":
    unittest.main()
