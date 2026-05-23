
from __future__ import annotations
import json, hashlib
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Tuple, Optional, Iterable
import pandas as pd
VERSION='v19_1'
TOOL_NAME='Survivable Scale Expansion v19.1'
EXPORT_DIR=Path('Exports')/'SurvivableScaleExpansion_v19_1'
INPUT_PATHS={
 'continuation_quality':Path('Exports/ContinuationEntryOptimisation_v19_1/continuation_quality_scores_v19_1.csv'),
 'entry_readiness':Path('Exports/ContinuationEntryOptimisation_v19_1/entry_readiness_states_v19_1.csv'),
 'entry_readiness_transitions':Path('Exports/ContinuationEntryOptimisation_v19_1/entry_readiness_transition_events_v19_1.csv'),
 'expectancy_events':Path('Exports/ExpectancyValidation_v19_1/expectancy_validation_events_v19_1.csv'),
 'archetype_profiles':Path('Exports/ContinuationEntryOptimisation_v19_1/archetype_entry_profiles_v19_1.csv'),
 'mae_gate_summary':Path('Exports/ContinuationEntryOptimisation_v19_1/mae_reduction_gate_simulation_summary_v19_1.csv'),
 'friction_archetype':Path('Exports/ExecutionFriction_v19_1/archetype_execution_survivability_v19_1.csv'),
 'candidate_survivability':Path('Exports/CandidateSurvivability_v19_1/candidate_survivability_states_v19_1.csv'),
 'maturation_events':Path('Exports/SignalMaturation_v19_1/signal_maturation_transition_events_v19_1.csv'),
}
REQUIRED_EXPORTS=['survivable_scale_status_v19_1.json','scale_frontier_summary_v19_1.csv','scale_frontier_detail_v19_1.csv','scale_quality_tradeoff_curve_v19_1.csv','gate_relaxation_failure_points_v19_1.csv','adjacent_state_candidates_v19_1.csv','near_miss_survivability_summary_v19_1.csv','near_miss_failure_reason_breakdown_v19_1.csv','adjacent_state_promotion_recommendations_v19_1.csv','archetype_scale_expansion_summary_v19_1.csv','archetype_relaxation_tolerance_v19_1.csv','archetype_inclusion_recommendations_v19_1.csv','archetype_exclusion_recommendations_v19_1.csv','conditional_relaxation_simulation_summary_v19_1.csv','conditional_relaxation_simulation_detail_v19_1.csv','conditional_rule_performance_matrix_v19_1.csv','conditional_rule_risk_warnings_v19_1.csv','scale_aware_entry_recommendations_v19_1.csv','future_shadow_gate_candidates_v19_1.csv','survivable_scale_model_summary_v19_1.json','survivable_scale_go_no_go_v19_1.json']
STRUCTURED={'CALM_PERSISTENCE','ORDERLY_LIQUIDITY_ACCUMULATION','COMPRESSION_LED_CONTINUATION'}
WATCH={'LATE_ACCELERATION'}
EXCLUDED={'VOLATILE_FRAGMENT','CHAOTIC_SPIKE','POST_PEAK_DECAY'}
def now(): return datetime.now(timezone.utc).isoformat()
def read_csv(p:Path, max_rows:Optional[int]=75000)->Tuple[pd.DataFrame,dict]:
    meta={'path':str(p),'exists':p.exists(),'rows':0,'loaded':False,'error':None}
    if not p.exists(): return pd.DataFrame(), meta
    try:
        df=pd.read_csv(p, low_memory=False)
        if max_rows and len(df)>max_rows:
            df=df.tail(max_rows).copy(); meta['truncated_to_tail_rows']=max_rows
        meta.update(rows=int(len(df)), loaded=True); return df, meta
    except Exception as e:
        meta['error']=repr(e); return pd.DataFrame(), meta
def first_col(df,names):
    lower={str(c).lower():c for c in df.columns}
    for n in names:
        if n in df.columns: return n
        if str(n).lower() in lower: return lower[str(n).lower()]
    return None
def num(df,names,default=0.0):
    c=first_col(df,names)
    return pd.Series([default]*len(df), index=df.index, dtype='float64') if c is None else pd.to_numeric(df[c],errors='coerce').fillna(default).astype('float64')
def string(df,names,default=''):
    c=first_col(df,names)
    return pd.Series([default]*len(df), index=df.index, dtype='object') if c is None else df[c].fillna(default).astype(str)
def arch(v):
    t=str(v).strip().upper().replace(' ','_').replace('-','_') if v is not None else ''
    if not t or t in {'NAN','NONE','NULL'}: return 'UNCLASSIFIED_RESEARCH'
    if 'CALM' in t or 'PERSIST' in t: return 'CALM_PERSISTENCE'
    if 'ORDERLY' in t or 'LIQUIDITY' in t: return 'ORDERLY_LIQUIDITY_ACCUMULATION'
    if 'COMPRESSION' in t or 'COMPRESS' in t: return 'COMPRESSION_LED_CONTINUATION'
    if 'LATE' in t or 'ACCEL' in t: return 'LATE_ACCELERATION'
    if 'VOLATILE' in t or 'FRAGMENT' in t: return 'VOLATILE_FRAGMENT'
    if 'CHAOTIC' in t or 'SPIKE' in t: return 'CHAOTIC_SPIKE'
    if 'DECAY' in t or 'PEAK' in t: return 'POST_PEAK_DECAY'
    return t
def eid(i): return hashlib.sha1(f'{i}|{VERSION}'.encode()).hexdigest()[:16]
def dataset(inputs):
    src='continuation_quality'; df=inputs.get(src,pd.DataFrame()).copy()
    if df.empty: src='expectancy_events'; df=inputs.get(src,pd.DataFrame()).copy()
    if df.empty:
        src='deterministic_fallback'; df=pd.DataFrame([
          {'archetype':'CALM_PERSISTENCE','entry_spread_ticks':1,'mae_ticks':1,'mfe_ticks':6,'expectancy_score':1.0,'continuation_quality_score':88,'minutes_to_off':8,'entry_readiness_state':'ENTRY_CANDIDATE_SHADOW','liquidity':12000},
          {'archetype':'ORDERLY_LIQUIDITY_ACCUMULATION','entry_spread_ticks':2,'mae_ticks':2,'mfe_ticks':5,'expectancy_score':0.5,'continuation_quality_score':74,'minutes_to_off':10,'entry_readiness_state':'WATCH_ENTRY','liquidity':9000},
          {'archetype':'COMPRESSION_LED_CONTINUATION','entry_spread_ticks':3,'mae_ticks':3,'mfe_ticks':5,'expectancy_score':0.2,'continuation_quality_score':72,'minutes_to_off':12,'entry_readiness_state':'WATCH_ENTRY','liquidity':8000},
          {'archetype':'VOLATILE_FRAGMENT','entry_spread_ticks':5,'mae_ticks':6,'mfe_ticks':2,'expectancy_score':-1.2,'continuation_quality_score':35,'minutes_to_off':18,'entry_readiness_state':'ENTRY_TOO_EXPENSIVE','liquidity':1000},
          {'archetype':'CHAOTIC_SPIKE','entry_spread_ticks':4,'mae_ticks':5,'mfe_ticks':3,'expectancy_score':-0.8,'continuation_quality_score':42,'minutes_to_off':15,'entry_readiness_state':'ENTRY_DECAYING','liquidity':1500}])
    if len(df)>75000: df=df.tail(75000).copy()
    out=pd.DataFrame(index=df.index)
    out['event_id']=string(df,['event_id'],'')
    out.loc[out['event_id'].str.len()==0,'event_id']=[eid(i) for i in range((out['event_id'].str.len()==0).sum())]
    out['source']=src
    out['archetype']=string(df,['archetype','trajectory_state','maturation_stage','state'],'UNCLASSIFIED_RESEARCH').map(arch)
    out['entry_spread_ticks']=num(df,['entry_spread_ticks','spread_ticks','spread','median_spread_ticks'],4).abs()
    out['mae_ticks']=num(df,['mae_ticks','max_adverse_ticks_after_signal','mean_mae_ticks','expected_adverse_ticks'],3).abs()
    out['mfe_ticks']=num(df,['mfe_ticks','max_favourable_ticks_after_signal','mfe_ticks'],0).abs()
    out['expectancy_score']=num(df,['expectancy_score','expectancy_after_costs','mean_expectancy','net_expectancy_ticks'],0)
    out['continuation_quality_score']=num(df,['continuation_quality_score','mean_continuation_quality'],50)
    out['minutes_to_off']=num(df,['minutes_to_off','minutes_to_start','time_to_off_minutes'],999)
    out['liquidity']=num(df,['liquidity','total_matched','market_total_matched','entry_total_matched'],0)
    out['entry_readiness_state']=string(df,['entry_readiness_state','readiness_state'],'NOT_READY')
    out['mfe_mae_ratio']=(out['mfe_ticks']+0.001)/(out['mae_ticks']+0.001)
    out['liquidity_percentile']=0.5
    if out['liquidity'].max()>out['liquidity'].min(): out['liquidity_percentile']=((out['liquidity']-out['liquidity'].min())/(out['liquidity'].max()-out['liquidity'].min())).clip(0,1)
    out['is_structured']=out['archetype'].isin(STRUCTURED); out['is_positive']=out['expectancy_score']>0
    return out.reset_index(drop=True), {'selected_source':src,'rows':int(len(out)),'columns':list(out.columns)}
def severity(r):
    return 'SEVERE_DELETION_OVERFIT_RISK' if r<0.01 else 'LOW_SCALE_WARNING' if r<0.05 else 'MODERATE_DELETION' if r<0.15 else 'USABLE_SCALE'
def owarn(n): return 'HIGH' if n<50 else 'MEDIUM' if n<250 else 'LOW'
def rating(exp,r,mae,spread):
    if exp>0 and r>=0.10 and mae<=3 and spread<=3: return 'PROMISING_EXTENSION'
    if exp>0 and r>=0.02 and mae<=3 and spread<=3: return 'SAFE_CORE_OR_NARROW_EXTENSION'
    if exp>0: return 'OVERFIT_RISK_TOO_HIGH'
    if exp<=0 and (spread>4 or mae>5): return 'REJECT_EXPANSION'
    return 'WATCH_ONLY_EXTENSION'
def mix(s):
    if s.empty: return ''
    return '|'.join(f'{k}:{v:.3f}' for k,v in s['archetype'].value_counts(normalize=True).head(5).items())
def gate_row(df,name,mask,base):
    s=df.loc[mask].copy(); n=len(s); br=max(len(df),1); sr=n/br
    exp=float(s['expectancy_score'].mean()) if n else 0.0; pos=float((s['expectancy_score']>0).mean()) if n else 0.0
    mae=float(s['mae_ticks'].mean()) if n else 0.0; sp=float(s['entry_spread_ticks'].median()) if n else 0.0
    q=float(s['continuation_quality_score'].mean()) if n else 0.0; ratio=float(s['mfe_mae_ratio'].mean()) if n else 0.0
    return {'gate_name':name,'rows_retained':int(n),'base_rows':int(br),'survival_rate':round(sr,6),'expectancy_after_costs':round(exp,4),'expectancy_delta_vs_all':round(exp-base,4),'positive_after_costs_rate':round(pos,4),'mean_mae_ticks':round(mae,4),'median_spread_ticks':round(sp,4),'mean_continuation_quality':round(q,4),'mean_mfe_mae_ratio':round(ratio,4),'archetype_mix':mix(s),'deletion_severity':severity(sr),'overfit_warning':owarn(n),'scale_quality_rating':rating(exp,sr,mae,sp)}
def frontier(df):
    base=float(df['expectancy_score'].mean()) if len(df) else 0.0; highliq=df['liquidity_percentile']>=0.7; besttime=(df['minutes_to_off']>=2)&(df['minutes_to_off']<=15)
    gates=[('STRICT_CORE',(df.entry_spread_ticks<=2)&(df.mae_ticks<=2)&(df.continuation_quality_score>=75)),('CALM_CORE',(df.entry_spread_ticks<=2)&(df.mae_ticks<=3)&(df.archetype=='CALM_PERSISTENCE')),('STRUCTURED_CORE',(df.entry_spread_ticks<=2)&(df.mae_ticks<=3)&(df.archetype.isin(STRUCTURED))),('CONTROLLED_EXTENSION',(df.entry_spread_ticks<=3)&(df.mae_ticks<=3)&(df.continuation_quality_score>=70)),('QUALITY_COMPENSATED',(df.entry_spread_ticks<=3)&(df.mae_ticks<=4)&(df.continuation_quality_score>=80)),('LIQUIDITY_COMPENSATED',(df.entry_spread_ticks<=3)&(df.mae_ticks<=4)&highliq&(df.continuation_quality_score>=70)),('TIME_BANDED_EXTENSION',(df.entry_spread_ticks<=3)&(df.mae_ticks<=4)&(df.continuation_quality_score>=70)&besttime),('FAILURE_BOUNDARY_SPREAD4_OR_MAE5',(df.entry_spread_ticks<=4)|(df.mae_ticks>=5))]
    rows=[]; details=[]
    for name,mask in gates:
        rows.append(gate_row(df,name,mask,base)); sub=df.loc[mask].head(1000).copy(); sub['gate_name']=name; details.append(sub)
    summary=pd.DataFrame(rows).sort_values(['expectancy_after_costs','rows_retained'],ascending=False)
    detail=pd.concat(details,ignore_index=True) if details else pd.DataFrame()
    curve=summary[['gate_name','rows_retained','survival_rate','expectancy_after_costs','positive_after_costs_rate','mean_mae_ticks','median_spread_ticks','mean_continuation_quality','scale_quality_rating']].copy()
    fail=summary.loc[(summary.expectancy_after_costs<=0)|(summary.mean_mae_ticks>4)|(summary.median_spread_ticks>4)|(summary.scale_quality_rating=='REJECT_EXPANSION')].copy()
    if fail.empty: fail=summary.tail(1).copy(); fail['failure_reason']='NO_CLEAR_FAILURE_GATE_FOUND'
    else: fail['failure_reason']=fail.apply(lambda r:'EXPECTANCY_COLLAPSE' if r.expectancy_after_costs<=0 else 'EXECUTION_FRICTION_BOUNDARY',axis=1)
    return summary,detail,curve,fail
def near_type(r):
    if r.entry_spread_ticks>2 and r.mae_ticks<=3 and r.continuation_quality_score>=70: return 'KILLED_BY_SPREAD_ONLY'
    if r.mae_ticks>2 and r.entry_spread_ticks<=2 and r.continuation_quality_score>=70: return 'KILLED_BY_MAE_ONLY'
    if r.continuation_quality_score>=80 and r.entry_spread_ticks<=3 and r.mae_ticks<=4: return 'HIGH_QUALITY_ADJACENT'
    if r.archetype in STRUCTURED: return 'STRUCTURED_BUT_REJECTED'
    return 'WATCH_STATE_NEAR_MISS'
def promo(r):
    if r.continuation_quality_score>=75 and r.entry_spread_ticks<=3 and r.mae_ticks<=3: return 'PROMOTE_HOT_REPLAY_NEXT'
    if r.continuation_quality_score>=65 and r.archetype in STRUCTURED: return 'WATCHLIST_DENSE_TELEMETRY'
    return 'RETAIN_DISCOVERY_ONLY'
def fail_reason(r):
    x=[]
    if r.entry_spread_ticks>2: x.append('SPREAD_TOO_WIDE')
    if r.mae_ticks>2: x.append('MAE_TOO_HIGH')
    if r.continuation_quality_score<75: x.append('QUALITY_BELOW_STRICT_CORE')
    if r.archetype not in STRUCTURED: x.append('ARCHETYPE_NOT_CORE')
    return '|'.join(x) or 'NO_FAILURE_REASON'
def near_miss(df):
    strict=(df.entry_spread_ticks<=2)&(df.mae_ticks<=2)&(df.continuation_quality_score>=75)
    near=(~strict)&(df.continuation_quality_score>=65)&(df.entry_spread_ticks<=4)&(df.mae_ticks<=4)&(df.archetype.isin(STRUCTURED|WATCH))
    c=df.loc[near].copy();
    if c.empty: c=df.loc[~strict].head(100).copy()
    c['near_miss_type']=c.apply(near_type,axis=1); c['promotion_recommendation']=c.apply(promo,axis=1); c['failure_reason']=c.apply(fail_reason,axis=1)
    summary=c.groupby(['near_miss_type','archetype']).agg(rows=('event_id','count'),mean_expectancy=('expectancy_score','mean'),mean_mae_ticks=('mae_ticks','mean'),median_spread_ticks=('entry_spread_ticks','median'),mean_continuation_quality=('continuation_quality_score','mean')).reset_index().round(4)
    failure=c.groupby(['failure_reason','archetype']).agg(rows=('event_id','count'),mean_expectancy=('expectancy_score','mean'),mean_mae_ticks=('mae_ticks','mean'),median_spread_ticks=('entry_spread_ticks','median')).reset_index().round(4)
    pr=c.groupby(['promotion_recommendation','archetype']).agg(rows=('event_id','count'),mean_expectancy=('expectancy_score','mean'),mean_quality=('continuation_quality_score','mean'),mean_mae=('mae_ticks','mean'),median_spread=('entry_spread_ticks','median')).reset_index().round(4)
    return c.head(5000),summary,failure,pr
def archetype_exp(df):
    rows=[]
    for a,s in df.groupby('archetype'):
        relaxed=s[(s.entry_spread_ticks<=3)&(s.mae_ticks<=4)&(s.continuation_quality_score>=70)]; strict=s[(s.entry_spread_ticks<=2)&(s.mae_ticks<=3)&(s.continuation_quality_score>=75)]
        re=float(relaxed.expectancy_score.mean()) if len(relaxed) else 0.0
        tol='CAN_TEST_RELAXED_GATE' if len(relaxed)>=100 and re>0 else 'STRICT_ONLY' if len(strict)>=50 and (float(strict.expectancy_score.mean()) if len(strict) else 0)>0 else 'EXCLUDE_BY_DEFAULT' if a in EXCLUDED else 'NONE'
        treat='INCLUDE_RELAXED' if a in STRUCTURED and len(relaxed)>=100 and re>0 else 'INCLUDE_STRICT_ONLY' if a=='CALM_PERSISTENCE' and len(strict)>=50 else 'WATCH_FOR_EXPANSION' if a in WATCH and re>0 else 'EXCLUDE_DEFAULT' if a in EXCLUDED else 'REJECT_UNTIL_MORE_EVIDENCE'
        rows.append({'archetype':a,'rows':int(len(s)),'scalable_rows':int(len(relaxed)),'strict_rows':int(len(strict)),'mean_expectancy':round(float(s.expectancy_score.mean()),4),'relaxed_expectancy':round(re,4),'mean_mae_ticks':round(float(s.mae_ticks.mean()),4),'median_spread_ticks':round(float(s.entry_spread_ticks.median()),4),'mean_continuation_quality':round(float(s.continuation_quality_score.mean()),4),'entry_candidate_shadow_rows':int((s.entry_readiness_state=='ENTRY_CANDIDATE_SHADOW').sum()),'watch_entry_rows':int((s.entry_readiness_state=='WATCH_ENTRY').sum()),'safe_relaxation_tolerance':tol,'failure_boundary':'SPREAD>3_OR_MAE>4' if tol!='EXCLUDE_BY_DEFAULT' else 'ARCHETYPE_EXCLUSION','recommended_treatment':treat})
    summ=pd.DataFrame(rows).sort_values(['relaxed_expectancy','mean_expectancy'],ascending=False)
    tol=summ[['archetype','rows','scalable_rows','safe_relaxation_tolerance','failure_boundary','recommended_treatment']].copy()
    inc=summ[summ.recommended_treatment.isin(['INCLUDE_RELAXED','INCLUDE_STRICT_ONLY','WATCH_FOR_EXPANSION'])].copy()
    if inc.empty: inc=summ.head(1).copy()
    exc=summ[~summ.recommended_treatment.isin(['INCLUDE_RELAXED','INCLUDE_STRICT_ONLY','WATCH_FOR_EXPANSION'])].copy()
    if exc.empty: exc=summ.tail(1).copy()
    return summ,tol,inc,exc
def conditional(df):
    strict=(df.entry_spread_ticks<=2)&(df.mae_ticks<=2)&(df.continuation_quality_score>=75); b=int(strict.sum()); be=float(df.loc[strict,'expectancy_score'].mean()) if b else 0
    rules=[('allow_spread3_if_quality80_mae3',(df.entry_spread_ticks<=3)&(df.continuation_quality_score>=80)&(df.mae_ticks<=3)),('allow_mae4_if_spread2_quality80',(df.mae_ticks<=4)&(df.entry_spread_ticks<=2)&(df.continuation_quality_score>=80)),('allow_orderly_liquidity_spread3_mae3_quality70',(df.archetype=='ORDERLY_LIQUIDITY_ACCUMULATION')&(df.entry_spread_ticks<=3)&(df.mae_ticks<=3)&(df.continuation_quality_score>=70)),('allow_compression_spread3_quality70',(df.archetype=='COMPRESSION_LED_CONTINUATION')&(df.entry_spread_ticks<=3)&(df.continuation_quality_score>=70)),('reject_volatile_unless_spread2_mae2_quality85',(df.archetype=='VOLATILE_FRAGMENT')&(df.entry_spread_ticks<=2)&(df.mae_ticks<=2)&(df.continuation_quality_score>=85))]
    rows=[]; details=[]; warns=[]
    for name,mask in rules:
        s=df.loc[mask].copy(); n=len(s); sr=n/max(len(df),1); exp=float(s.expectancy_score.mean()) if n else 0; mae=float(s.mae_ticks.mean()) if n else 0; sp=float(s.entry_spread_ticks.median()) if n else 0; q=float(s.continuation_quality_score.mean()) if n else 0
        genuine='GENUINE_SCALE_CANDIDATE' if n>=100 and exp>0 and mae<=4 and sp<=3 else 'LIKELY_NOISE_OR_TOO_SMALL'
        risk='HIGH_SAMPLE_RISK' if n<100 else 'EXPECTANCY_DILUTION_RISK' if exp<be else 'LOW_SCALE_RISK' if sr<0.02 else 'LOW'
        rows.append({'rule_name':name,'rows_retained':int(n),'additional_rows_vs_strict_core':int(max(0,n-b)),'survival_rate':round(sr,6),'expectancy_after_costs':round(exp,4),'expectancy_change_vs_strict_core':round(exp-be,4),'mean_mae_ticks':round(mae,4),'median_spread_ticks':round(sp,4),'mean_continuation_quality':round(q,4),'archetype_mix':mix(s),'overfit_warning':owarn(n),'adds_genuine_scale_or_noise':genuine,'risk_warning':risk})
        if n: ss=s.head(1000).copy(); ss['rule_name']=name; details.append(ss)
        warns.append({'rule_name':name,'risk_warning':risk,'reason':genuine,'rows_retained':int(n),'expectancy_after_costs':round(exp,4)})
    summ=pd.DataFrame(rows).sort_values(['expectancy_after_costs','rows_retained'],ascending=False)
    detail=pd.concat(details,ignore_index=True) if details else pd.DataFrame(columns=list(df.columns)+['rule_name'])
    matrix=summ[['rule_name','rows_retained','additional_rows_vs_strict_core','expectancy_after_costs','mean_mae_ticks','median_spread_ticks','mean_continuation_quality','adds_genuine_scale_or_noise']].copy()
    return summ,detail,matrix,pd.DataFrame(warns)
def recommend(front,cond):
    fs=front.copy(); fs['candidate_source']='scale_frontier'; fs['candidate_name']=fs.gate_name; fs['recommendation_class']=fs.scale_quality_rating.map({'PROMISING_EXTENSION':'PROMISING_EXTENSION','SAFE_CORE_OR_NARROW_EXTENSION':'SAFE_CORE','WATCH_ONLY_EXTENSION':'WATCH_ONLY_EXTENSION','OVERFIT_RISK_TOO_HIGH':'OVERFIT_RISK_TOO_HIGH'}).fillna('REJECT_EXPANSION')
    cs=cond.copy(); cs['candidate_source']='conditional_rule'; cs['candidate_name']=cs.rule_name; cs['recommendation_class']=cs.apply(lambda r:'PROMISING_EXTENSION' if r.adds_genuine_scale_or_noise=='GENUINE_SCALE_CANDIDATE' else 'WATCH_ONLY_EXTENSION',axis=1); cs['deletion_severity']=cs.survival_rate.map(severity); cs['scale_quality_rating']=cs.recommendation_class
    rec=pd.concat([fs,cs],ignore_index=True,sort=False)
    rec['next_research_action']=rec.recommendation_class.map({'SAFE_CORE':'Retain strict research core; forward validate.','PROMISING_EXTENSION':'Run forward paper-shadow validation.','WATCH_ONLY_EXTENSION':'Collect denser telemetry; do not promote yet.','REJECT_EXPANSION':'Exclude from expansion.','OVERFIT_RISK_TOO_HIGH':'Increase sample before trust.'}).fillna('Review manually')
    keep=['candidate_source','candidate_name','recommendation_class','rows_retained','survival_rate','expectancy_after_costs','mean_mae_ticks','median_spread_ticks','mean_continuation_quality','archetype_mix','overfit_warning','deletion_severity','scale_quality_rating','next_research_action']
    for k in keep:
        if k not in rec.columns: rec[k]=''
    rec=rec[keep]
    future=rec[rec.recommendation_class.isin(['SAFE_CORE','PROMISING_EXTENSION','WATCH_ONLY_EXTENSION'])].copy()
    return rec,future if not future.empty else rec.head(1)
def go(recs,front):
    p=recs[recs.recommendation_class.isin(['PROMISING_EXTENSION','SAFE_CORE'])].copy(); best=front.sort_values(['expectancy_after_costs','rows_retained'],ascending=False).head(1); bd=best.iloc[0].to_dict() if not best.empty else {}
    hs=bool((p.rows_retained.fillna(0).astype(float)>=250).any()) if not p.empty else False; hp=bool((p.expectancy_after_costs.fillna(0).astype(float)>0).any()) if not p.empty else False
    if hs and hp: d='RESEARCH_CONTINUE_SCALE_PROMISING'; r='At least one expansion candidate shows positive expectancy with usable scale.'
    elif hp: d='RESEARCH_CONTINUE_NARROW_EDGE'; r='Positive expectancy visible but expansion remains narrow or overfit-prone.'
    else: d='NO_GO_SCALE_EXPANSION'; r='No scale expansion candidate preserved positive expectancy.'
    return {'decision':d,'reason':r,'best_frontier_gate':bd,'promising_recommendation_count':int(len(p)),'research_only':True,'calls_betfair_api':False,'places_orders':False,'modifies_database':False}
def run(output_dir=EXPORT_DIR):
    output_dir.mkdir(parents=True, exist_ok=True); inputs={}; metas={}
    for n,p in INPUT_PATHS.items():
        df,meta=read_csv(p); inputs[n]=df; metas[n]=meta
    df,dmeta=dataset(inputs)
    fs,fd,curve,fail=frontier(df); ac,ns,nf,ap=near_miss(df); ae,at,ai,ax=archetype_exp(df); cs,cd,cm,cw=conditional(df); rec,future=recommend(fs,cs); gd=go(rec,fs)
    exports={'scale_frontier_summary_v19_1.csv':fs,'scale_frontier_detail_v19_1.csv':fd,'scale_quality_tradeoff_curve_v19_1.csv':curve,'gate_relaxation_failure_points_v19_1.csv':fail,'adjacent_state_candidates_v19_1.csv':ac,'near_miss_survivability_summary_v19_1.csv':ns,'near_miss_failure_reason_breakdown_v19_1.csv':nf,'adjacent_state_promotion_recommendations_v19_1.csv':ap,'archetype_scale_expansion_summary_v19_1.csv':ae,'archetype_relaxation_tolerance_v19_1.csv':at,'archetype_inclusion_recommendations_v19_1.csv':ai,'archetype_exclusion_recommendations_v19_1.csv':ax,'conditional_relaxation_simulation_summary_v19_1.csv':cs,'conditional_relaxation_simulation_detail_v19_1.csv':cd,'conditional_rule_performance_matrix_v19_1.csv':cm,'conditional_rule_risk_warnings_v19_1.csv':cw,'scale_aware_entry_recommendations_v19_1.csv':rec,'future_shadow_gate_candidates_v19_1.csv':future}
    for k,v in exports.items(): v.to_csv(output_dir/k,index=False)
    model={'tool':TOOL_NAME,'version':VERSION,'generated_utc':now(),'rows_scored':int(len(df)),'frontier_gate_count':int(len(fs)),'conditional_rule_count':int(len(cs)),'archetype_count':int(df.archetype.nunique()),'best_frontier_gate':gd.get('best_frontier_gate',{}),'go_no_go_decision':gd.get('decision'),'research_only':True}
    status={'tool':TOOL_NAME,'generated_utc':now(),'mode':'RESEARCH_ONLY_NO_LIVE_BETTING','phase':'SURVIVABLE_SCALE_EXPANSION','enabled':True,'rows_scored':int(len(df)),'dataset':dmeta,'inputs':metas,'outputs':{k:str(output_dir/k) for k in exports},'json_outputs':{'status_json':str(output_dir/'survivable_scale_status_v19_1.json'),'model_summary_json':str(output_dir/'survivable_scale_model_summary_v19_1.json'),'go_no_go_json':str(output_dir/'survivable_scale_go_no_go_v19_1.json')},'safety':{'calls_betfair_api':False,'places_orders':False,'opens_paper_trades':False,'modifies_database_schema':False,'modifies_database_rows':False,'research_only':True}}
    (output_dir/'survivable_scale_status_v19_1.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
    (output_dir/'survivable_scale_model_summary_v19_1.json').write_text(json.dumps(model,indent=2),encoding='utf-8')
    (output_dir/'survivable_scale_go_no_go_v19_1.json').write_text(json.dumps(gd,indent=2),encoding='utf-8')
    return status
if __name__=='__main__': print(json.dumps(run(),indent=2))
