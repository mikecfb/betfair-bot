import json
import shutil
import tempfile
import unittest
from pathlib import Path
import pandas as pd

from aus_region_lab_v16_7.aus_region_lab import run_pipeline

class AusRegionLabTests(unittest.TestCase):
    def test_pipeline_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            exports = root / 'Exports'
            out = root / 'Out'
            exports.mkdir()
            rows = []
            base = pd.Timestamp('2026-05-15T00:00:00Z')
            for market in range(10):
                for runner in range(4):
                    price = 6.0 + runner
                    for scan in range(5):
                        rows.append({
                            'id': len(rows)+1,
                            'created_utc': base + pd.Timedelta(seconds=scan*30),
                            'scan_time_utc': base + pd.Timedelta(seconds=scan*30),
                            'market_id': f'1.{market}',
                            'market_country': 'AU',
                            'market_region': 'AUS',
                            'event_name': 'Synthetic AUS',
                            'market_name': 'R1',
                            'start_time_utc': base + pd.Timedelta(minutes=30),
                            'minutes_to_start': 30 - scan*0.5,
                            'selection_id': 1000+runner,
                            'runner_name': f'Runner {runner}',
                            'best_back': price - scan*0.1,
                            'best_lay': price + 0.2 - scan*0.1,
                            'spread_ticks': 2,
                            'spread_percent': 3,
                            'back_size': 20,
                            'lay_size': 20,
                            'total_matched': 5000 + scan*100,
                            'previous_best_back': price - (scan-1)*0.1 if scan else price,
                            'price_direction': 'shortening',
                            'momentum_ticks': 1,
                            'relaxed_pass': 1,
                            'strict_pass': 1,
                            'near_miss_score': 80,
                            'quality_band': 'AUS_RESEARCH_STRONG',
                            'primary_rejection': 'survived_strict_baseline',
                            'rejection_reasons_json': '[]',
                            'notes': 'synthetic',
                        })
            pd.DataFrame(rows).to_csv(exports / 'regional_research_candidates.csv', index=False)
            pd.DataFrame([{'market_region':'AUS','market_country':'AU','quality_band':'AUS_RESEARCH_STRONG','rows':len(rows)}]).to_csv(exports/'regional_market_quality_summary.csv', index=False)
            pd.DataFrame([{'market_region':'AUS','market_country':'AU','reason':'synthetic','severity':'low','rejection_count':1}]).to_csv(exports/'regional_rejection_summary.csv', index=False)
            files = run_pipeline(exports, out)
            for p in files.values():
                self.assertTrue(Path(p).exists(), p)
            report = json.loads(Path(files['aus_readiness_report']).read_text())
            self.assertEqual(report['inputs']['rows_aus'], len(rows))
            self.assertIn('readiness_gate', report)
            self.assertGreater(len(pd.read_csv(files['aus_strategy_hypotheses'])), 0)

if __name__ == '__main__':
    unittest.main()
