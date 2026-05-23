
from pathlib import Path
import json, sys
import pandas as pd
from Engines.execution_realism_validation_v19_1 import run, REQUIRED_EXPORTS, EXPORT_DIR
REQ={
 'latency_degradation_summary_v19_1.csv':['family','latency_scenario','degraded_expectancy'],
 'latency_degradation_detail_v19_1.csv':['event_id','family','latency_scenario','degraded_expectancy'],
 'latency_collapse_warning_report_v19_1.csv':['family','warning'],
 'latency_survivability_rankings_v19_1.csv':['family','latency_scenario','degraded_expectancy'],
 'slippage_impact_summary_v19_1.csv':['family','slippage_scenario','degraded_expectancy'],
 'spread_expansion_resilience_v19_1.csv':['family','spread_expansion_ticks','degraded_expectancy'],
 'spread_fragility_report_v19_1.csv':['family','warning'],
 'post_slippage_expectancy_rankings_v19_1.csv':['family','slippage_scenario','degraded_expectancy'],
 'queue_position_survivability_v19_1.csv':['family','queue_scenario','degraded_expectancy'],
 'partial_fill_impact_summary_v19_1.csv':['family','queue_scenario','degraded_expectancy'],
 'fill_quality_dependence_report_v19_1.csv':['family','queue_scenario','fill_rate'],
 'execution_completion_matrix_v19_1.csv':['family'],
 'execution_stress_matrix_v19_1.csv':['family','latency_scenario','slippage_scenario','queue_scenario','degraded_expectancy'],
 'structural_breakpoint_report_v19_1.csv':['family','breakpoint_warning'],
 'edge_survival_heatmap_v19_1.csv':['family','execution_zone'],
 'degradation_failure_zones_v19_1.csv':['family','failure_warning'],
 'live_execution_resilience_rankings_v19_1.csv':['family','execution_resilience_score'],
 'execution_realism_family_scores_v19_1.csv':['family','average_degraded_expectancy','execution_resilience_score'],
 'post_degradation_expectancy_summary_v19_1.csv':['family','average_degraded_expectancy','degradation_rate'],
 'execution_stability_recommendations_v19_1.csv':['family','recommended_next_action'],
 'realistic_shadow_execution_log_v19_1.csv':['event_id','family','realistic_shadow_state'],
 'realistic_shadow_execution_summary_v19_1.csv':['realistic_shadow_state','family','rows'],
 'realistic_execution_failure_report_v19_1.csv':['event_id','family','failure_reason'],
}
def fail(m): print('Verification FAIL'); print(m); sys.exit(1)
def readj(p):
 try: return json.loads(Path(p).read_text(encoding='utf-8'))
 except Exception as e: fail(f'Could not read JSON {p}: {e}')
def main():
 first=run(); second=run()
 miss=[n for n in REQUIRED_EXPORTS if not (EXPORT_DIR/n).exists()]
 if miss: fail(f'Missing required exports: {miss}')
 for fn,cols in REQ.items():
  try: df=pd.read_csv(EXPORT_DIR/fn,low_memory=False)
  except Exception as e: fail(f'Could not read {fn}: {e}')
  if df.empty: fail(f'{fn} is empty')
  m=[c for c in cols if c not in df.columns]
  if m: fail(f'{fn} missing columns: {m}')
 status=readj(EXPORT_DIR/'execution_realism_status_v19_1.json'); model=readj(EXPORT_DIR/'execution_realism_model_summary_v19_1.json'); decision=readj(EXPORT_DIR/'execution_realism_go_no_go_v19_1.json')
 safety=status.get('safety',{})
 if not safety.get('research_only',False): fail('research_only safety flag missing')
 for flag in ['calls_betfair_api','places_orders','opens_paper_trades','modifies_database_schema','modifies_database_rows','modifies_scanner_router_cadence','modifies_execution_gates']:
  if safety.get(flag,True): fail(f'Safety flag failed: {flag}')
 if int(status.get('rows_scored',0))<=0: fail('rows_scored must be > 0')
 if model.get('rows_scored') != status.get('rows_scored'): fail('model rows_scored does not match status rows_scored')
 if decision.get('decision') not in {'RESEARCH_CONTINUE_EXECUTION_REALISM_SURVIVES','RESEARCH_CONTINUE_EDGE_FRAGILE'}: fail('Unexpected go/no-go decision')
 if first.get('rows_scored') != second.get('rows_scored'): fail('Repeated runs produced different rows_scored')
 print('Verification PASS')
if __name__=='__main__': main()
