
from __future__ import annotations
import json, hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple
import pandas as pd

VERSION='v19_1'
TOOL_NAME='Fill Quality & Queue Viability Modelling v19.1'
EXPORT_DIR=Path('Exports')/'FillQualityQueueViability_v19_1'
INPUT_PATHS={
 'execution_family_scores':Path('Exports/ExecutionRealismValidation_v19_1/execution_realism_family_scores_v19_1.csv'),
 'realistic_shadow_execution_log':Path('Exports/ExecutionRealismValidation_v19_1/realistic_shadow_execution_log_v19_1.csv'),
 'realistic_shadow_execution_summary':Path('Exports/ExecutionRealismValidation_v19_1/realistic_shadow_execution_summary_v19_1.csv'),
 'realistic_execution_failure_report':Path('Exports/ExecutionRealismValidation_v19_1/realistic_execution_failure_report_v19_1.csv'),
 'forward_shadow_candidate_log':Path('Exports/ForwardStabilityValidation_v19_1/forward_shadow_candidate_log_v19_1.csv'),
 'family_forward_stability':Path('Exports/ForwardStabilityValidation_v19_1/family_forward_stability_summary_v19_1.csv'),
 'sub_archetype_expectancy':Path('Exports/StructuralClassificationExpansion_v19_1/sub_archetype_expectancy_summary_v19_1.csv'),
 'continuation_quality':Path('Exports/ContinuationEntryOptimisation_v19_1/continuation_quality_scores_v19_1.csv'),
 'regional_candidates':Path('regional_research_candidates.csv'),
}
REQUIRED_EXPORTS=[
 'fill_quality_status_v19_1.json','fill_viability_detail_v19_1.csv','fill_viability_summary_v19_1.csv','fill_viability_by_family_v19_1.csv','fill_viability_reason_breakdown_v19_1.csv','queue_deterioration_risk_detail_v19_1.csv','queue_deterioration_risk_summary_v19_1.csv','queue_risk_by_family_v19_1.csv','queue_failure_trigger_report_v19_1.csv','fill_adjusted_expectancy_summary_v19_1.csv','fill_adjusted_expectancy_detail_v19_1.csv','fill_condition_sensitivity_matrix_v19_1.csv','fill_expectancy_collapse_report_v19_1.csv','queue_aware_shadow_filter_log_v19_1.csv','queue_aware_shadow_filter_summary_v19_1.csv','queue_aware_rejection_report_v19_1.csv','fill_quality_family_rankings_v19_1.csv','family_fill_viability_scores_v19_1.csv','family_queue_risk_scores_v19_1.csv','realistic_executable_share_report_v19_1.csv','fill_viability_recommendations_v19_1.csv','fill_quality_model_summary_v19_1.json','fill_viability_go_no_go_v19_1.json']
TARGET_FAMILIES=['TIGHT_SPREAD_PERSISTENCE','LOW_MAE_CONTINUATION','QUIET_ACCUMULATION','MFE_DOMINANT_CONTINUATION','LATENT_CALM_PRESSURE']
FILL_CONDITIONS=[('full_fill_clean',1.0,0,0),('full_fill_delayed',1.0,.8,.25),('partial_fill_clean',.65,.2,.15),('partial_fill_late',.55,1.2,.35),('queue_deterioration',.45,1.8,.55),('missed_fill',0,2.5,1)]

def _now(): return datetime.now(timezone.utc).isoformat()
def _safe(path:Path,max_rows:Optional[int]=None)->Tuple[pd.DataFrame,Dict[str,object]]:
    meta={'path':str(path),'exists':path.exists(),'rows':0,'loaded':False,'error':None}
    if not path.exists(): return pd.DataFrame(),meta
    try:
        df=pd.read_csv(path,low_memory=False)
        if max_rows and len(df)>max_rows: df=df.tail(max_rows).copy(); meta['truncated_to_tail_rows']=max_rows
        meta.update(rows=int(len(df)),loaded=True); return df,meta
    except Exception as e: meta['error']=repr(e); return pd.DataFrame(),meta

def _col(df,names):
    low={str(c).lower():c for c in df.columns}
    for n in names:
        if n in df.columns: return n
        if str(n).lower() in low: return low[str(n).lower()]
    return None

def _num(df,names,default=0.0):
    c=_col(df,names)
    return pd.Series([default]*len(df),index=df.index,dtype='float64') if c is None else pd.to_numeric(df[c],errors='coerce').fillna(default).astype('float64')

def _str(df,names,default=''):
    c=_col(df,names)
    return pd.Series([default]*len(df),index=df.index,dtype='object') if c is None else df[c].fillna(default).astype(str)

def _fam(v):
    t=str(v).strip().upper().replace(' ','_').replace('-','_')
    if not t or t in {'NAN','NONE','NULL'}: return 'UNKNOWN'
    if 'TIGHT' in t and 'SPREAD' in t: return 'TIGHT_SPREAD_PERSISTENCE'
    if 'LOW' in t and 'MAE' in t: return 'LOW_MAE_CONTINUATION'
    if 'QUIET' in t or 'ACCUM' in t: return 'QUIET_ACCUMULATION'
    if 'MFE' in t: return 'MFE_DOMINANT_CONTINUATION'
    if 'LATENT' in t or 'CALM' in t: return 'LATENT_CALM_PRESSURE'
    return t

def _eid(row,idx):
    return hashlib.sha1('|'.join([str(row.get('event_id','')),str(row.get('family','')),str(idx),VERSION]).encode()).hexdigest()[:16]

def _prepare(inputs):
    source='realistic_shadow_execution_log'; df=inputs.get(source,pd.DataFrame()).copy()
    if df.empty:
        for n in ['forward_shadow_candidate_log','continuation_quality','execution_family_scores','sub_archetype_expectancy']:
            if not inputs.get(n,pd.DataFrame()).empty: df=inputs[n].copy(); source=n; break
    if df.empty:
        source='deterministic_fallback'; df=pd.DataFrame([
          {'event_id':'fb1','family':'TIGHT_SPREAD_PERSISTENCE','forward_expectancy':47.1263,'average_degraded_expectancy':30.8467,'execution_resilience_score':65.46,'latency_sensitivity':'LOW','slippage_sensitivity':'MEDIUM','fill_quality_dependency':'HIGH','spread_fragility':'LOW','entry_spread_ticks':1,'mae_ticks':0.2,'continuation_quality_score':88,'mfe_mae_ratio':20,'entry_readiness_state':'EXECUTABLE_CORE_MATCH'},
          {'event_id':'fb2','family':'LOW_MAE_CONTINUATION','forward_expectancy':34,'average_degraded_expectancy':19,'execution_resilience_score':55,'latency_sensitivity':'LOW','slippage_sensitivity':'MEDIUM','fill_quality_dependency':'MEDIUM','spread_fragility':'MEDIUM','entry_spread_ticks':3,'mae_ticks':0,'continuation_quality_score':82,'mfe_mae_ratio':12,'entry_readiness_state':'EXECUTABLE_WATCH_MATCH'},
          {'event_id':'fb3','family':'LATENT_CALM_PRESSURE','forward_expectancy':9,'average_degraded_expectancy':1,'execution_resilience_score':38,'latency_sensitivity':'MEDIUM','slippage_sensitivity':'HIGH','fill_quality_dependency':'HIGH','spread_fragility':'MEDIUM','entry_spread_ticks':3,'mae_ticks':3,'continuation_quality_score':65,'mfe_mae_ratio':2,'entry_readiness_state':'DEGRADATION_REJECT'}])
    if len(df)>100000: df=df.tail(100000).copy()
    out=pd.DataFrame(index=df.index)
    out['event_id']=_str(df,['event_id'],'')
    missing=out['event_id'].astype(str).str.len()==0
    out.loc[missing,'event_id']=[_eid(df.iloc[i],i) for i in range(int(missing.sum()))]
    out['source']=source
    out['family']=_str(df,['family','provisional_sub_archetype','sub_archetype','archetype'],'UNKNOWN').map(_fam)
    out['forward_expectancy']=_num(df,['forward_expectancy','expectancy_score','expectancy_after_costs'],0)
    out['degraded_expectancy']=_num(df,['average_degraded_expectancy','degraded_expectancy'],0)
    # if event rows have zero degraded, use conservative forward estimate
    out.loc[out['degraded_expectancy'].eq(0) & out['forward_expectancy'].ne(0),'degraded_expectancy']=out['forward_expectancy']*.65
    out['execution_resilience_score']=_num(df,['execution_resilience_score'],50)
    out['mae_ticks']=_num(df,['mae_ticks','mean_mae','mean_mae_ticks','degraded_mae'],3).abs()
    out['entry_spread_ticks']=_num(df,['entry_spread_ticks','median_spread','median_spread_ticks','degraded_spread'],4)
    out['continuation_quality_score']=_num(df,['continuation_quality_score','mean_quality','mean_continuation_quality','degraded_quality'],50)
    out['mfe_mae_ratio']=_num(df,['mfe_mae_ratio','mean_mfe_mae_ratio'],1)
    out['entry_readiness_state']=_str(df,['entry_readiness_state','realistic_shadow_state','forward_shadow_state'],'NOT_READY')
    out['latency_sensitivity']=_str(df,['latency_sensitivity'],'MEDIUM').str.upper()
    out['slippage_sensitivity']=_str(df,['slippage_sensitivity'],'MEDIUM').str.upper()
    out['fill_quality_dependency']=_str(df,['fill_quality_dependency'],'HIGH').str.upper()
    out['spread_fragility']=_str(df,['spread_fragility'],'MEDIUM').str.upper()
    target=out[out['family'].isin(TARGET_FAMILIES)].copy()
    if not target.empty: out=target
    return out.reset_index(drop=True),{'selected_source':source,'rows':int(len(out)),'columns':list(out.columns)}

def _rw(label): return {'LOW':0,'MEDIUM':8,'HIGH':18}.get(str(label).upper(),10)
def _fill_score(r):
    s=100 - max(0,r.entry_spread_ticks-1)*8 - max(0,r.mae_ticks-.5)*8 + min(10,max(0,(r.continuation_quality_score-70)/3)) + min(8,max(0,r.mfe_mae_ratio/5)) + (r.execution_resilience_score-50)*.35 - _rw(r.latency_sensitivity)*.3 - _rw(r.slippage_sensitivity)*.45 - _rw(r.fill_quality_dependency)*.6 - _rw(r.spread_fragility)*.35
    st=str(r.entry_readiness_state).upper()
    if 'CORE' in st: s+=8
    elif 'WATCH' in st: s+=3
    elif 'REJECT' in st or 'FAILURE' in st: s-=15
    return round(max(0,min(100,s)),3)
def _band(s): return 'HIGH' if s>=80 else 'MEDIUM' if s>=60 else 'LOW' if s>=40 else 'VERY_LOW'
def _fill_state(r):
    if r.fill_viability_score>=80 and r.entry_spread_ticks<=2 and r.mae_ticks<=2: return 'REALISTICALLY_FILLABLE'
    if r.fill_viability_score>=60: return 'PARTIAL_FILL_ONLY'
    if r.fill_viability_score>=40: return 'QUEUE_FRAGILE'
    if r.continuation_quality_score<55: return 'FILL_TOO_LATE'
    return 'NOT_FILLABLE'
def _reasons(r):
    a=['TIGHT_SPREAD' if r.entry_spread_ticks<=2 else 'SPREAD_COST','LOW_MAE' if r.mae_ticks<=2 else 'ADVERSE_HEAT','STRONG_CONTINUATION' if r.continuation_quality_score>=75 else 'WEAK_OR_MODERATE_CONTINUATION']
    if str(r.fill_quality_dependency).upper()=='HIGH': a.append('HIGH_FILL_DEPENDENCY')
    a.append('EXECUTION_RESILIENT' if r.execution_resilience_score>=60 else 'EXECUTION_FRAGILE')
    return '|'.join(a)
def _queue_score(r):
    risk=max(0,r.entry_spread_ticks-2)*12 + max(0,r.mae_ticks-2)*10 + max(0,75-r.continuation_quality_score)*.5 + _rw(r.slippage_sensitivity)*.8 + _rw(r.fill_quality_dependency) + max(0,65-r.execution_resilience_score)*.45
    st=str(r.entry_readiness_state).upper()
    if 'NEAR' in st or 'WATCH' in st: risk+=5
    if 'REJECT' in st or 'FAILURE' in st: risk+=20
    return round(max(0,min(100,risk)),3)
def _qrisk(s): return 'LOW_QUEUE_RISK' if s<25 else 'MODERATE_QUEUE_RISK' if s<45 else 'HIGH_QUEUE_RISK' if s<70 else 'QUEUE_FAILURE_LIKELY'
def _triggers(r):
    t=[]
    if r.entry_spread_ticks>3: t.append('WIDENING_SPREAD')
    if r.mae_ticks>3: t.append('RISING_MAE')
    if r.continuation_quality_score<65: t.append('LOWER_CONTINUATION_QUALITY')
    if str(r.slippage_sensitivity).upper() in {'MEDIUM','HIGH'}: t.append('SLIPPAGE_SENSITIVE')
    if str(r.fill_quality_dependency).upper()=='HIGH': t.append('HIGH_FILL_DEPENDENCY')
    if r.execution_resilience_score<55: t.append('LOW_EXECUTION_RESILIENCE')
    return '|'.join(t) if t else 'NO_MAJOR_TRIGGER'
def _agg(df, groups, value='fill_viability_score'):
    if df.empty: return pd.DataFrame(columns=groups+['rows'])
    g=df.groupby(groups,dropna=False).agg(rows=('event_id','count'),forward_expectancy=('forward_expectancy','mean'),degraded_expectancy=('degraded_expectancy','mean'),avg_fill_viability=(value,'mean'),avg_queue_risk=('queue_risk_score','mean') if 'queue_risk_score' in df.columns else ('entry_spread_ticks','mean'),mean_mae=('mae_ticks','mean'),median_spread=('entry_spread_ticks','median'),mean_quality=('continuation_quality_score','mean'),realistic_executable_share=('fill_viability_state',lambda s: float((s=='REALISTICALLY_FILLABLE').mean()) if len(s) else 0)).reset_index()
    for c in g.select_dtypes(include=['float64','float32']).columns: g[c]=g[c].round(4)
    return g

def _fill_failure(row):
    if row.fill_rate==0: return 'MISSED_FILL'
    if row.queue_risk_score>=70: return 'QUEUE_RISK'
    if row.fill_adjusted_expectancy<=0: return 'EXPECTANCY_COLLAPSE'
    if row.fill_viability_score<40: return 'LOW_FILL_VIABILITY'
    return 'SURVIVED_FILL_ADJUSTMENT'
def _shadow_state(r):
    if r.fill_viability_score>=80 and r.queue_risk_score<25 and r.best_fill_adjusted_expectancy>0: return 'SHADOW_EXECUTION_READY'
    if r.fill_viability_score>=60 and r.queue_risk_score<45 and r.best_fill_adjusted_expectancy>0: return 'SHADOW_WAIT_FOR_FILL_QUALITY'
    if r.fill_viability_score>=50 and r.best_fill_adjusted_expectancy>0: return 'SHADOW_PARTIAL_ONLY'
    if r.queue_risk_score>=55: return 'SHADOW_QUEUE_FRAGILE'
    return 'SHADOW_REJECT_FILL_RISK'
def _recommendation(r):
    if r.fill_adjusted_expectancy>0 and r.avg_fill_viability>=70 and r.avg_queue_risk<45: return 'FILL_RESEARCH_PROMISING'
    if r.fill_adjusted_expectancy>0: return 'FILL_RESEARCH_CONTINUE'
    if r.avg_queue_risk>=70: return 'FILL_DEPENDENCY_TOO_HIGH'
    if r.rows<100: return 'NEEDS_MORE_FILL_TELEMETRY'
    return 'STRUCTURAL_EDGE_NOT_EXECUTABLE'
def _next(rec):
    return {'FILL_RESEARCH_PROMISING':'Continue research-only shadow monitoring with emphasis on queue quality preservation.','FILL_RESEARCH_CONTINUE':'Continue telemetry collection; do not alter execution gates.','FILL_DEPENDENCY_TOO_HIGH':'Prioritise queue deterioration telemetry before any execution design.','NEEDS_MORE_FILL_TELEMETRY':'Collect larger fill-quality shadow sample.','STRUCTURAL_EDGE_NOT_EXECUTABLE':'Do not advance to execution design; fill-adjusted expectancy fails.'}.get(rec,'Review manually')

def run(output_dir:Path=EXPORT_DIR):
    output_dir.mkdir(parents=True,exist_ok=True)
    inputs={}; meta={}
    for name,path in INPUT_PATHS.items(): inputs[name],meta[name]=_safe(path,100000)
    dataset,dmeta=_prepare(inputs)
    fill=dataset.copy(); fill['fill_viability_score']=fill.apply(_fill_score,axis=1); fill['fill_viability_band']=fill.fill_viability_score.map(_band); fill['fill_viability_state']=fill.apply(_fill_state,axis=1); fill['fill_viability_reason_codes']=fill.apply(_reasons,axis=1)
    queue=fill.copy(); queue['queue_risk_score']=queue.apply(_queue_score,axis=1); queue['queue_risk_band']=queue.queue_risk_score.map(_qrisk); queue['queue_failure_triggers']=queue.apply(_triggers,axis=1)
    reason_rows=[]
    for _,r in fill.iterrows():
        for reason in str(r.fill_viability_reason_codes).split('|'): reason_rows.append({'family':r.family,'reason_code':reason,'event_id':r.event_id})
    reason_break=pd.DataFrame(reason_rows).groupby(['family','reason_code']).agg(rows=('event_id','count')).reset_index() if reason_rows else pd.DataFrame([{'family':'NONE','reason_code':'NONE','rows':0}])
    trig_rows=[]
    for _,r in queue.iterrows():
        for trig in str(r.queue_failure_triggers).split('|'): trig_rows.append({'family':r.family,'trigger':trig,'event_id':r.event_id})
    trig=pd.DataFrame(trig_rows).groupby(['family','trigger']).agg(rows=('event_id','count')).reset_index() if trig_rows else pd.DataFrame([{'family':'NONE','trigger':'NONE','rows':0}])
    adj_frames=[]
    qmap=dict(zip(queue.event_id,queue.queue_risk_score))
    for cond,rate,penalty,mult in FILL_CONDITIONS:
        x=fill.copy(); x['fill_condition']=cond; x['fill_rate']=rate; x['fill_penalty_ticks']=penalty; x['queue_risk_score']=x.event_id.map(qmap).fillna(50)
        qp=x.queue_risk_score/100*mult*4
        x['fill_adjusted_expectancy']=(x.degraded_expectancy*rate)-penalty-qp
        x['expectancy_retained']=x.fill_adjusted_expectancy/x.forward_expectancy.abs().replace(0,1)
        x['degradation_rate']=(x.forward_expectancy-x.fill_adjusted_expectancy)/x.forward_expectancy.abs().replace(0,1)
        x['positive_after_fill']=x.fill_adjusted_expectancy>0
        x['fill_failure_reason']=x.apply(_fill_failure,axis=1); adj_frames.append(x)
    adj=pd.concat(adj_frames,ignore_index=True)
    adj_summary=adj.groupby(['family','fill_condition'],dropna=False).agg(rows=('event_id','count'),fill_adjusted_expectancy=('fill_adjusted_expectancy','mean'),expectancy_retained=('expectancy_retained','mean'),degradation_rate=('degradation_rate','mean'),positive_after_fill_rate=('positive_after_fill','mean'),mean_mae=('mae_ticks','mean'),median_spread=('entry_spread_ticks','median'),avg_fill_viability=('fill_viability_score','mean'),avg_queue_risk=('queue_risk_score','mean')).reset_index()
    for c in adj_summary.select_dtypes(include=['float64','float32']).columns: adj_summary[c]=adj_summary[c].round(4)
    matrix=adj_summary.pivot_table(index='family',columns='fill_condition',values='fill_adjusted_expectancy',aggfunc='mean').reset_index()
    collapse=adj_summary[(adj_summary.fill_adjusted_expectancy<=0)|(adj_summary.positive_after_fill_rate<.5)].copy()
    if collapse.empty: collapse=adj_summary.tail(1).copy(); collapse['collapse_warning']='NO_FILL_EXPECTANCY_COLLAPSE_DETECTED'
    else: collapse['collapse_warning']='FILL_EXPECTANCY_COLLAPSE_OR_LOW_POSITIVE_RATE'
    clean=adj[adj.fill_condition=='full_fill_clean']; amap=dict(zip(clean.event_id,clean.fill_adjusted_expectancy))
    shadow=queue.copy(); shadow['best_fill_adjusted_expectancy']=shadow.event_id.map(amap).fillna(shadow.degraded_expectancy); shadow['queue_shadow_state']=shadow.apply(_shadow_state,axis=1)
    shsum=shadow.groupby(['queue_shadow_state','family'],dropna=False).agg(rows=('event_id','count'),avg_fill_viability=('fill_viability_score','mean'),avg_queue_risk=('queue_risk_score','mean'),fill_adjusted_expectancy=('best_fill_adjusted_expectancy','mean'),realistic_executable_share=('queue_shadow_state',lambda s: float((s=='SHADOW_EXECUTION_READY').mean()) if len(s) else 0)).reset_index()
    for c in shsum.select_dtypes(include=['float64','float32']).columns: shsum[c]=shsum[c].round(4)
    reject=shadow[shadow.queue_shadow_state.isin(['SHADOW_QUEUE_FRAGILE','SHADOW_REJECT_FILL_RISK'])].copy()
    if reject.empty: reject=shadow.tail(1).copy(); reject['rejection_reason']='NO_QUEUE_AWARE_REJECTION_DETECTED'
    else: reject['rejection_reason']=reject.queue_failure_triggers
    fam=_agg(queue,['family'])
    full=adj_summary[adj_summary.fill_condition=='full_fill_clean'][['family','fill_adjusted_expectancy','expectancy_retained','positive_after_fill_rate']]
    fam=fam.merge(full,on='family',how='left')
    total=shsum.groupby('family',dropna=False).agg(total_rows=('rows','sum')).reset_index(); ready=shsum[shsum.queue_shadow_state=='SHADOW_EXECUTION_READY'].groupby('family').agg(ready_rows=('rows','sum')).reset_index()
    share=total.merge(ready,on='family',how='left'); share.ready_rows=share.ready_rows.fillna(0); share['realistic_executable_share']=(share.ready_rows/share.total_rows.replace(0,1)).round(4)
    fam=fam.drop(columns=['realistic_executable_share'], errors='ignore').merge(share[['family','realistic_executable_share']],on='family',how='left')
    fam['ranking_score']=(fam.avg_fill_viability.fillna(0)*.35+(100-fam.avg_queue_risk.fillna(50))*.25+fam.fill_adjusted_expectancy.fillna(0).clip(lower=0)*.20+fam.realistic_executable_share.fillna(0)*100*.20).round(4)
    rankings=fam.sort_values(['ranking_score','fill_adjusted_expectancy'],ascending=False).copy()
    fill_scores=fam[['family','avg_fill_viability','fill_adjusted_expectancy','realistic_executable_share','ranking_score']].copy()
    queue_scores=fam[['family','avg_queue_risk','mean_mae','median_spread','mean_quality']].copy()
    recs=rankings.copy(); recs['recommendation']=recs.apply(_recommendation,axis=1); recs['main_failure_trigger']=recs.apply(lambda r: 'QUEUE_RISK' if r.avg_queue_risk>=45 else ('LOW_FILL_SHARE' if r.realistic_executable_share<.1 else 'NONE'),axis=1); recs['recommended_next_action']=recs.recommendation.map(_next); recs['confidence_level']=recs.rows.map(lambda n:'HIGH' if n>=500 else ('MEDIUM' if n>=100 else 'LOW'))
    viable=recs[recs.recommendation.isin(['FILL_RESEARCH_PROMISING','FILL_RESEARCH_CONTINUE'])]
    decision='STRUCTURAL_EDGE_NOT_EXECUTABLE'; reason='Fill-quality and queue-risk adjustment removed executable positive expectancy.'
    if not viable.empty and float(viable.iloc[0].fill_adjusted_expectancy)>0:
        decision='FILL_RESEARCH_PROMISING' if viable.iloc[0].recommendation=='FILL_RESEARCH_PROMISING' else 'FILL_RESEARCH_CONTINUE'; reason='At least one structural family remains positive after fill-quality and queue viability adjustment.'
    go={'decision':decision,'reason':reason,'best_fill_viable_family':viable.sort_values(['ranking_score','fill_adjusted_expectancy'],ascending=False).head(1).iloc[0].to_dict() if not viable.empty else {},'research_only':True,'calls_betfair_api':False,'places_orders':False,'modifies_database':False}
    exports={'fill_viability_detail_v19_1.csv':fill,'fill_viability_summary_v19_1.csv':_agg(fill,['fill_viability_band','fill_viability_state']),'fill_viability_by_family_v19_1.csv':_agg(fill,['family','fill_viability_state']),'fill_viability_reason_breakdown_v19_1.csv':reason_break,'queue_deterioration_risk_detail_v19_1.csv':queue,'queue_deterioration_risk_summary_v19_1.csv':_agg(queue,['queue_risk_band']),'queue_risk_by_family_v19_1.csv':_agg(queue,['family','queue_risk_band']),'queue_failure_trigger_report_v19_1.csv':trig,'fill_adjusted_expectancy_summary_v19_1.csv':adj_summary,'fill_adjusted_expectancy_detail_v19_1.csv':adj,'fill_condition_sensitivity_matrix_v19_1.csv':matrix,'fill_expectancy_collapse_report_v19_1.csv':collapse,'queue_aware_shadow_filter_log_v19_1.csv':shadow,'queue_aware_shadow_filter_summary_v19_1.csv':shsum,'queue_aware_rejection_report_v19_1.csv':reject,'fill_quality_family_rankings_v19_1.csv':rankings,'family_fill_viability_scores_v19_1.csv':fill_scores,'family_queue_risk_scores_v19_1.csv':queue_scores,'realistic_executable_share_report_v19_1.csv':share,'fill_viability_recommendations_v19_1.csv':recs}
    for fn,df in exports.items(): df.to_csv(output_dir/fn,index=False)
    model={'tool':TOOL_NAME,'version':VERSION,'generated_utc':_now(),'rows_scored':int(len(dataset)),'family_count':int(dataset.family.nunique()),'best_family':go.get('best_fill_viable_family',{}).get('family'),'go_no_go_decision':go.get('decision'),'primary_question':'Is the structural edge realistically fillable, or does queue/fill dependency make it economically fragile?','research_only':True}
    status={'tool':TOOL_NAME,'generated_utc':_now(),'mode':'RESEARCH_ONLY_NO_LIVE_BETTING','phase':'FILL_QUALITY_QUEUE_VIABILITY_MODELLING','enabled':True,'rows_scored':int(len(dataset)),'dataset':dmeta,'inputs':meta,'outputs':{k:str(output_dir/k) for k in exports},'json_outputs':{'status_json':str(output_dir/'fill_quality_status_v19_1.json'),'model_summary_json':str(output_dir/'fill_quality_model_summary_v19_1.json'),'go_no_go_json':str(output_dir/'fill_viability_go_no_go_v19_1.json')},'safety':{'calls_betfair_api':False,'places_orders':False,'opens_paper_trades':False,'modifies_database_schema':False,'modifies_database_rows':False,'modifies_scanner_router_cadence':False,'modifies_execution_gates':False,'research_only':True}}
    (output_dir/'fill_quality_status_v19_1.json').write_text(json.dumps(status,indent=2),encoding='utf-8')
    (output_dir/'fill_quality_model_summary_v19_1.json').write_text(json.dumps(model,indent=2),encoding='utf-8')
    (output_dir/'fill_viability_go_no_go_v19_1.json').write_text(json.dumps(go,indent=2),encoding='utf-8')
    return status
if __name__=='__main__': print(json.dumps(run(),indent=2))
