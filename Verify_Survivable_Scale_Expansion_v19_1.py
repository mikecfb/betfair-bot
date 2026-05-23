
from pathlib import Path
import json, sys
import pandas as pd
from Engines.survivable_scale_expansion_v19_1 import run, REQUIRED_EXPORTS, EXPORT_DIR
REQ={
'scale_frontier_summary_v19_1.csv':['gate_name','rows_retained','survival_rate','expectancy_after_costs','scale_quality_rating'],
'scale_frontier_detail_v19_1.csv':['gate_name','event_id','archetype'],
'scale_quality_tradeoff_curve_v19_1.csv':['gate_name','survival_rate','expectancy_after_costs'],
'gate_relaxation_failure_points_v19_1.csv':['gate_name','failure_reason'],
'adjacent_state_candidates_v19_1.csv':['event_id','archetype','near_miss_type','promotion_recommendation'],
'near_miss_survivability_summary_v19_1.csv':['near_miss_type','archetype','rows'],
'near_miss_failure_reason_breakdown_v19_1.csv':['failure_reason','archetype','rows'],
'adjacent_state_promotion_recommendations_v19_1.csv':['promotion_recommendation','archetype','rows'],
'archetype_scale_expansion_summary_v19_1.csv':['archetype','rows','scalable_rows','recommended_treatment'],
'archetype_relaxation_tolerance_v19_1.csv':['archetype','safe_relaxation_tolerance','recommended_treatment'],
'archetype_inclusion_recommendations_v19_1.csv':['archetype','recommended_treatment'],
'archetype_exclusion_recommendations_v19_1.csv':['archetype','recommended_treatment'],
'conditional_relaxation_simulation_summary_v19_1.csv':['rule_name','rows_retained','expectancy_after_costs','adds_genuine_scale_or_noise'],
'conditional_relaxation_simulation_detail_v19_1.csv':['rule_name','event_id','archetype'],
'conditional_rule_performance_matrix_v19_1.csv':['rule_name','rows_retained','expectancy_after_costs'],
'conditional_rule_risk_warnings_v19_1.csv':['rule_name','risk_warning'],
'scale_aware_entry_recommendations_v19_1.csv':['candidate_name','recommendation_class','next_research_action'],
'future_shadow_gate_candidates_v19_1.csv':['candidate_name','recommendation_class']}
def fail(m): print('Verification FAIL'); print(m); sys.exit(1)
def main():
    a=run(); b=run()
    missing=[x for x in REQUIRED_EXPORTS if not (EXPORT_DIR/x).exists()]
    if missing: fail(f'Missing required exports: {missing}')
    for fn,cols in REQ.items():
        df=pd.read_csv(EXPORT_DIR/fn, low_memory=False)
        if df.empty: fail(f'{fn} is empty')
        miss=[c for c in cols if c not in df.columns]
        if miss: fail(f'{fn} missing columns: {miss}')
    frontier=pd.read_csv(EXPORT_DIR/'scale_frontier_summary_v19_1.csv')
    if frontier.gate_name.nunique()<6: fail('scale frontier must contain multiple gate families')
    cond=pd.read_csv(EXPORT_DIR/'conditional_relaxation_simulation_summary_v19_1.csv')
    if cond.rule_name.nunique()<4: fail('conditional relaxation outputs must contain multiple rules')
    arch=pd.read_csv(EXPORT_DIR/'archetype_scale_expansion_summary_v19_1.csv')
    if 'CALM_PERSISTENCE' not in set(arch.archetype.astype(str)): fail('CALM_PERSISTENCE missing')
    status=json.loads((EXPORT_DIR/'survivable_scale_status_v19_1.json').read_text())
    model=json.loads((EXPORT_DIR/'survivable_scale_model_summary_v19_1.json').read_text())
    decision=json.loads((EXPORT_DIR/'survivable_scale_go_no_go_v19_1.json').read_text())
    safety=status.get('safety',{})
    if not safety.get('research_only'): fail('research_only flag missing')
    if safety.get('calls_betfair_api') or safety.get('places_orders') or safety.get('modifies_database_rows'): fail('safety flags failed')
    if int(status.get('rows_scored',0))<=0: fail('rows_scored must be > 0')
    if model.get('rows_scored') != status.get('rows_scored'): fail('model rows mismatch')
    if decision.get('decision') not in {'RESEARCH_CONTINUE_SCALE_PROMISING','RESEARCH_CONTINUE_NARROW_EDGE','NO_GO_SCALE_EXPANSION'}: fail('bad decision')
    if a.get('rows_scored') != b.get('rows_scored'): fail('non deterministic rows')
    print('Verification PASS')
if __name__=='__main__': main()
