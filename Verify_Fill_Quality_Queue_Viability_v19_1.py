
import json, sys
from pathlib import Path
import pandas as pd
from Engines.fill_quality_queue_viability_v19_1 import run, REQUIRED_EXPORTS, EXPORT_DIR
REQ={
 'fill_viability_detail_v19_1.csv':['event_id','family','fill_viability_score','fill_viability_state'],
 'fill_viability_summary_v19_1.csv':['fill_viability_band','fill_viability_state','rows'],
 'fill_viability_by_family_v19_1.csv':['family','fill_viability_state','rows'],
 'fill_viability_reason_breakdown_v19_1.csv':['family','reason_code','rows'],
 'queue_deterioration_risk_detail_v19_1.csv':['event_id','family','queue_risk_score','queue_risk_band'],
 'queue_deterioration_risk_summary_v19_1.csv':['queue_risk_band','rows'],
 'queue_risk_by_family_v19_1.csv':['family','queue_risk_band','rows'],
 'queue_failure_trigger_report_v19_1.csv':['family','trigger','rows'],
 'fill_adjusted_expectancy_summary_v19_1.csv':['family','fill_condition','fill_adjusted_expectancy'],
 'fill_adjusted_expectancy_detail_v19_1.csv':['event_id','family','fill_condition','fill_adjusted_expectancy'],
 'fill_condition_sensitivity_matrix_v19_1.csv':['family'],
 'fill_expectancy_collapse_report_v19_1.csv':['family','collapse_warning'],
 'queue_aware_shadow_filter_log_v19_1.csv':['event_id','family','queue_shadow_state'],
 'queue_aware_shadow_filter_summary_v19_1.csv':['queue_shadow_state','family','rows'],
 'queue_aware_rejection_report_v19_1.csv':['event_id','family','rejection_reason'],
 'fill_quality_family_rankings_v19_1.csv':['family','ranking_score'],
 'family_fill_viability_scores_v19_1.csv':['family','avg_fill_viability'],
 'family_queue_risk_scores_v19_1.csv':['family','avg_queue_risk'],
 'realistic_executable_share_report_v19_1.csv':['family','realistic_executable_share'],
 'fill_viability_recommendations_v19_1.csv':['family','recommendation','recommended_next_action'],
}
def fail(m): print('Verification FAIL'); print(m); sys.exit(1)
def rj(p):
    try: return json.loads(Path(p).read_text(encoding='utf-8'))
    except Exception as e: fail(f'Could not read JSON {p}: {e}')
def main():
    first=run(); second=run()
    missing=[n for n in REQUIRED_EXPORTS if not (EXPORT_DIR/n).exists()]
    if missing: fail(f'Missing required exports: {missing}')
    for fn,cols in REQ.items():
        try: df=pd.read_csv(EXPORT_DIR/fn,low_memory=False)
        except Exception as e: fail(f'Could not read {fn}: {e}')
        if df.empty: fail(f'{fn} is empty')
        miss=[c for c in cols if c not in df.columns]
        if miss: fail(f'{fn} missing columns: {miss}')
    status=rj(EXPORT_DIR/'fill_quality_status_v19_1.json'); model=rj(EXPORT_DIR/'fill_quality_model_summary_v19_1.json'); decision=rj(EXPORT_DIR/'fill_viability_go_no_go_v19_1.json')
    safety=status.get('safety',{})
    if not safety.get('research_only',False): fail('research_only safety flag missing')
    for flag in ['calls_betfair_api','places_orders','opens_paper_trades','modifies_database_schema','modifies_database_rows','modifies_scanner_router_cadence','modifies_execution_gates']:
        if safety.get(flag,True): fail(f'Safety flag failed: {flag}')
    if int(status.get('rows_scored',0))<=0: fail('rows_scored must be > 0')
    if model.get('rows_scored')!=status.get('rows_scored'): fail('model rows_scored does not match status rows_scored')
    if decision.get('decision') not in {'FILL_RESEARCH_CONTINUE','FILL_RESEARCH_PROMISING','FILL_DEPENDENCY_TOO_HIGH','NEEDS_MORE_FILL_TELEMETRY','STRUCTURAL_EDGE_NOT_EXECUTABLE'}: fail('Unexpected go/no-go decision')
    if first.get('rows_scored')!=second.get('rows_scored'): fail('Repeated runs produced different rows_scored')
    print('Verification PASS')
if __name__=='__main__': main()
