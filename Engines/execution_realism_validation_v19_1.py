
from __future__ import annotations
import hashlib, json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, Optional, Tuple
import pandas as pd

VERSION='v19_1'
TOOL_NAME='Execution Realism & Live Degradation Resistance v19.1'
EXPORT_DIR=Path('Exports')/'ExecutionRealismValidation_v19_1'
INPUT_PATHS={
 'family_forward_stability':Path('Exports/ForwardStabilityValidation_v19_1/family_forward_stability_summary_v19_1.csv'),
 'family_by_region':Path('Exports/ForwardStabilityValidation_v19_1/family_by_region_matrix_v19_1.csv'),
 'family_by_regime':Path('Exports/ForwardStabilityValidation_v19_1/family_by_regime_matrix_v19_1.csv'),
 'forward_shadow_log':Path('Exports/ForwardStabilityValidation_v19_1/forward_shadow_candidate_log_v19_1.csv'),
 'sub_archetype_expectancy':Path('Exports/StructuralClassificationExpansion_v19_1/sub_archetype_expectancy_summary_v19_1.csv'),
 'continuation_quality':Path('Exports/ContinuationEntryOptimisation_v19_1/continuation_quality_scores_v19_1.csv'),
 'friction_archetype':Path('Exports/ExecutionFriction_v19_1/archetype_execution_survivability_v19_1.csv'),
 'scale_frontier_detail':Path('Exports/SurvivableScaleExpansion_v19_1/scale_frontier_detail_v19_1.csv'),
 'regional_candidates':Path('regional_research_candidates.csv'),
}
REQUIRED_EXPORTS=[
 'execution_realism_status_v19_1.json','latency_degradation_summary_v19_1.csv','latency_degradation_detail_v19_1.csv','latency_collapse_warning_report_v19_1.csv','latency_survivability_rankings_v19_1.csv','slippage_impact_summary_v19_1.csv','spread_expansion_resilience_v19_1.csv','spread_fragility_report_v19_1.csv','post_slippage_expectancy_rankings_v19_1.csv','queue_position_survivability_v19_1.csv','partial_fill_impact_summary_v19_1.csv','fill_quality_dependence_report_v19_1.csv','execution_completion_matrix_v19_1.csv','execution_stress_matrix_v19_1.csv','structural_breakpoint_report_v19_1.csv','edge_survival_heatmap_v19_1.csv','degradation_failure_zones_v19_1.csv','live_execution_resilience_rankings_v19_1.csv','execution_realism_family_scores_v19_1.csv','post_degradation_expectancy_summary_v19_1.csv','execution_stability_recommendations_v19_1.csv','realistic_shadow_execution_log_v19_1.csv','realistic_shadow_execution_summary_v19_1.csv','realistic_execution_failure_report_v19_1.csv','execution_realism_model_summary_v19_1.json','execution_realism_go_no_go_v19_1.json']
TARGET_FAMILIES=['TIGHT_SPREAD_PERSISTENCE','LOW_MAE_CONTINUATION','QUIET_ACCUMULATION','MFE_DOMINANT_CONTINUATION','LATENT_CALM_PRESSURE']
LATENCY=[('250ms',0.25,0.15),('500ms',0.5,0.3),('1s',1,0.6),('2s',2,1.1),('5s',5,2.4)]
SLIP=[('slippage_0',0),('slippage_1',1),('slippage_2',2),('slippage_3',3),('dynamic_spread_expansion',2),('late_market_spread_instability',3)]
QUEUE=[('full_fill',1.0,0),('partial_fill',0.65,0.35),('late_fill',0.8,0.8),('missed_fill',0,1.5),('queue_deterioration',0.45,1.2)]

def now(): return datetime.now(timezone.utc).isoformat()
def safe_read(path:Path,max_rows:Optional[int]=None)->Tuple[pd.DataFrame,dict]:
 m={'path':str(path),'exists':path.exists(),'rows':0,'loaded':False,'error':None}
 if not path.exists(): return pd.DataFrame(),m
 try:
  df=pd.read_csv(path,low_memory=False)
  if max_rows and len(df)>max_rows: df=df.tail(max_rows).copy(); m['truncated_to_tail_rows']=max_rows
  m['rows']=int(len(df)); m['loaded']=True; return df,m
 except Exception as e: m['error']=repr(e); return pd.DataFrame(),m

def first(df,names):
 lower={str(c).lower():c for c in df.columns}
 for n in names:
  if n in df.columns: return n
  if str(n).lower() in lower: return lower[str(n).lower()]
 return None

def num(df,names,default=0.0):
 c=first(df,names)
 return pd.Series([default]*len(df),index=df.index,dtype='float64') if c is None else pd.to_numeric(df[c],errors='coerce').fillna(default).astype('float64')
def txt(df,names,default=''):
 c=first(df,names)
 return pd.Series([default]*len(df),index=df.index,dtype='object') if c is None else df[c].fillna(default).astype(str)
def family(v):
 t=str(v).strip().upper().replace(' ','_').replace('-','_')
 if 'TIGHT' in t and 'SPREAD' in t: return 'TIGHT_SPREAD_PERSISTENCE'
 if 'LOW' in t and 'MAE' in t: return 'LOW_MAE_CONTINUATION'
 if 'QUIET' in t or 'ACCUM' in t: return 'QUIET_ACCUMULATION'
 if 'MFE' in t: return 'MFE_DOMINANT_CONTINUATION'
 if 'LATENT' in t or 'CALM' in t: return 'LATENT_CALM_PRESSURE'
 return t if t else 'UNKNOWN'
def eid(row,idx): return hashlib.sha1('|'.join([str(row.get('event_id','')),str(row.get('family','')),str(idx),VERSION]).encode()).hexdigest()[:16]

def prepare(inputs):
 source='forward_shadow_log'; df=inputs.get(source,pd.DataFrame()).copy()
 if df.empty:
  for name in ['family_forward_stability','sub_archetype_expectancy','scale_frontier_detail','continuation_quality']:
   if not inputs.get(name,pd.DataFrame()).empty: df=inputs[name].copy(); source=name; break
 if df.empty:
  source='deterministic_fallback'; df=pd.DataFrame([
   {'event_id':'fb1','family':'TIGHT_SPREAD_PERSISTENCE','forward_expectancy':47,'mae_ticks':0.2,'entry_spread_ticks':1,'continuation_quality_score':88,'mfe_mae_ratio':20,'entry_readiness_state':'ENTRY_CANDIDATE_SHADOW'},
   {'event_id':'fb2','family':'LOW_MAE_CONTINUATION','forward_expectancy':34,'mae_ticks':0.0,'entry_spread_ticks':3,'continuation_quality_score':82,'mfe_mae_ratio':12,'entry_readiness_state':'WATCH_ENTRY'},
   {'event_id':'fb3','family':'QUIET_ACCUMULATION','forward_expectancy':18,'mae_ticks':1.2,'entry_spread_ticks':2,'continuation_quality_score':75,'mfe_mae_ratio':5,'entry_readiness_state':'WATCH_ENTRY'},
   {'event_id':'fb4','family':'LATENT_CALM_PRESSURE','forward_expectancy':9,'mae_ticks':2.8,'entry_spread_ticks':3,'continuation_quality_score':65,'mfe_mae_ratio':2,'entry_readiness_state':'FORWARD_NEAR_MISS'}])
 if len(df)>100000: df=df.tail(100000).copy()
 out=pd.DataFrame(index=df.index)
 out['event_id']=txt(df,['event_id'],''); mask=out['event_id'].str.len()==0
 out.loc[mask,'event_id']=[eid(df.iloc[i],i) for i in range(int(mask.sum()))]
 out['source']=source; out['family']=txt(df,['family','provisional_sub_archetype','sub_archetype','archetype'],'UNKNOWN').map(family)
 out['forward_expectancy']=num(df,['forward_expectancy','expectancy_score','expectancy_after_costs','mean_expectancy'],0.0)
 out['mae_ticks']=num(df,['mae_ticks','mean_mae','mean_mae_ticks'],3.0).abs()
 out['entry_spread_ticks']=num(df,['entry_spread_ticks','median_spread','median_spread_ticks','spread_ticks'],4.0)
 out['continuation_quality_score']=num(df,['continuation_quality_score','mean_quality','mean_continuation_quality'],50.0)
 out['mfe_mae_ratio']=num(df,['mfe_mae_ratio','mean_mfe_mae_ratio'],1.0)
 out['entry_readiness_state']=txt(df,['entry_readiness_state','forward_shadow_state','readiness_state'],'NOT_READY')
 target=out[out['family'].isin(TARGET_FAMILIES)].copy()
 if not target.empty: out=target
 return out.reset_index(drop=True), {'selected_source':source,'rows':int(len(out)),'columns':list(out.columns)}

def agg(df,cols):
 if df.empty: return pd.DataFrame(columns=cols+['rows','degraded_expectancy','original_expectancy','positive_rate','mean_mae','median_spread','mean_quality','mean_degradation_rate'])
 g=df.groupby(cols,dropna=False).agg(rows=('event_id','count'),degraded_expectancy=('degraded_expectancy','mean'),original_expectancy=('forward_expectancy','mean'),positive_rate=('degraded_expectancy',lambda s:float((s>0).mean()) if len(s) else 0),mean_mae=('degraded_mae','mean'),median_spread=('degraded_spread','median'),mean_quality=('degraded_quality','mean'),mean_degradation_rate=('degradation_rate','mean')).reset_index()
 for c in g.select_dtypes(include=['float64','float32']).columns: g[c]=g[c].round(4)
 return g

def zone(e,m,s,q):
 if e>0 and m<=3 and s<=3 and q>=70: return 'SAFE_EXECUTION_ZONE'
 if e>0 and m<=4 and s<=4 and q>=60: return 'WATCH_EXECUTION_ZONE'
 if e>0: return 'EDGE_DECAY_ZONE'
 return 'STRUCTURAL_FAILURE_ZONE'

def latency(ds):
 frames=[]
 for name,secs,pen in LATENCY:
  x=ds.copy(); x['latency_scenario']=name; x['latency_seconds']=secs
  x['degraded_expectancy']=x.forward_expectancy-pen-(x.entry_spread_ticks*0.05*secs)
  x['degraded_mae']=x.mae_ticks+pen*0.35; x['degraded_spread']=x.entry_spread_ticks+(1 if secs>=2 else 0); x['degraded_quality']=(x.continuation_quality_score-pen*2).clip(lower=0)
  x['degradation_rate']=(x.forward_expectancy-x.degraded_expectancy)/x.forward_expectancy.abs().replace(0,1)
  frames.append(x)
 detail=pd.concat(frames,ignore_index=True); summ=agg(detail,['family','latency_scenario','latency_seconds'])
 collapse=summ[(summ.degraded_expectancy<=0)|(summ.mean_degradation_rate>0.5)].copy()
 if collapse.empty: collapse=summ.tail(1).copy(); collapse['warning']='NO_LATENCY_COLLAPSE_DETECTED'
 else: collapse['warning']='LATENCY_COLLAPSE_OR_HIGH_DECAY'
 return summ,detail,collapse,summ.sort_values(['degraded_expectancy','positive_rate'],ascending=False)

def slippage(ds):
 frames=[]
 for name,ticks in SLIP:
  x=ds.copy(); expansion=ticks+(1 if 'dynamic' in name else 0)
  x['slippage_scenario']=name; x['slippage_ticks']=ticks; x['spread_expansion_ticks']=expansion
  x['degraded_expectancy']=x.forward_expectancy-ticks-expansion*0.75
  x['degraded_mae']=x.mae_ticks+ticks*0.5; x['degraded_spread']=x.entry_spread_ticks+expansion; x['degraded_quality']=(x.continuation_quality_score-expansion*2.5).clip(lower=0)
  x['degradation_rate']=(x.forward_expectancy-x.degraded_expectancy)/x.forward_expectancy.abs().replace(0,1)
  frames.append(x)
 detail=pd.concat(frames,ignore_index=True); summ=agg(detail,['family','slippage_scenario','slippage_ticks']); res=agg(detail,['family','spread_expansion_ticks'])
 frag=summ[(summ.median_spread>4)|(summ.degraded_expectancy<=0)].copy()
 if frag.empty: frag=summ.tail(1).copy(); frag['warning']='NO_SPREAD_FAILURE_DETECTED'
 else: frag['warning']='SPREAD_OR_SLIPPAGE_FRAGILITY'
 return summ,res,frag,summ.sort_values(['degraded_expectancy','positive_rate'],ascending=False)

def queue(ds):
 frames=[]
 for scen,fill,pen in QUEUE:
  x=ds.copy(); x['queue_scenario']=scen; x['fill_rate']=fill; x['queue_penalty_ticks']=pen
  x['degraded_expectancy']=x.forward_expectancy*fill-pen; x['degraded_mae']=x.mae_ticks+pen*0.5; x['degraded_spread']=x.entry_spread_ticks+(1 if scen in {'late_fill','queue_deterioration'} else 0); x['degraded_quality']=(x.continuation_quality_score-pen*3).clip(lower=0)
  x['degradation_rate']=(x.forward_expectancy-x.degraded_expectancy)/x.forward_expectancy.abs().replace(0,1)
  frames.append(x)
 detail=pd.concat(frames,ignore_index=True); summ=agg(detail,['family','queue_scenario','fill_rate'])
 partial=summ[summ.queue_scenario.isin(['partial_fill','late_fill','missed_fill'])].copy(); filldep=summ[['family','queue_scenario','fill_rate','degraded_expectancy','mean_degradation_rate','positive_rate']].copy()
 matrix=summ.pivot_table(index='family',columns='queue_scenario',values='degraded_expectancy',aggfunc='mean').reset_index()
 return summ,partial,filldep,matrix

def stress(ds):
 frames=[]
 for lname,secs,lpen in LATENCY:
  for sname,stick in [('slip0',0),('slip1',1),('slip2',2),('slip3',3)]:
   for qname,fill,qpen in [('full_fill',1,0),('partial_fill',0.65,0.35),('queue_deterioration',0.45,1.2)]:
    x=ds.copy(); exp=stick+(1 if secs>=2 else 0)
    x['latency_scenario']=lname; x['slippage_scenario']=sname; x['queue_scenario']=qname
    x['degraded_expectancy']=x.forward_expectancy*fill-lpen-stick-exp*0.75-qpen
    x['degraded_mae']=x.mae_ticks+lpen*0.35+stick*0.5+qpen*0.5; x['degraded_spread']=x.entry_spread_ticks+exp; x['degraded_quality']=(x.continuation_quality_score-lpen*2-exp*2-qpen*3).clip(lower=0)
    x['degradation_rate']=(x.forward_expectancy-x.degraded_expectancy)/x.forward_expectancy.abs().replace(0,1)
    x['execution_zone']=[zone(e,m,s,q) for e,m,s,q in zip(x.degraded_expectancy,x.degraded_mae,x.degraded_spread,x.degraded_quality)]
    frames.append(x)
 detail=pd.concat(frames,ignore_index=True); matrix=agg(detail,['family','latency_scenario','slippage_scenario','queue_scenario'])
 heat=detail.groupby(['family','execution_zone'],dropna=False).agg(rows=('event_id','count'),degraded_expectancy=('degraded_expectancy','mean'),mean_degradation_rate=('degradation_rate','mean')).reset_index()
 for c in heat.select_dtypes(include=['float64','float32']).columns: heat[c]=heat[c].round(4)
 br=matrix[(matrix.degraded_expectancy<=0)|(matrix.mean_degradation_rate>0.75)].copy()
 if br.empty: br=matrix.tail(1).copy(); br['breakpoint_warning']='NO_STRUCTURAL_BREAKPOINT_DETECTED'
 else: br['breakpoint_warning']='STRUCTURAL_BREAKPOINT_OR_HIGH_DECAY'
 fail=detail[detail.execution_zone.eq('STRUCTURAL_FAILURE_ZONE')].copy()
 if fail.empty: fail=detail.tail(1).copy(); fail['failure_warning']='NO_FAILURE_ZONE_DETECTED'
 else: fail['failure_warning']='STRUCTURAL_FAILURE_ZONE'
 return matrix,br,heat,fail

def sensitivity(summ):
 if summ.empty: return 'UNKNOWN'
 spread=float(summ.degraded_expectancy.max()-summ.degraded_expectancy.min())
 return 'HIGH' if spread>10 else 'MEDIUM' if spread>3 else 'LOW'

def resilience(ds,lat,slip,que,stressm):
 rows=[]
 for fam in sorted(ds.family.unique()):
  base=ds[ds.family==fam]; base_exp=float(base.forward_expectancy.mean()) if len(base) else 0
  degraded=pd.concat([lat[lat.family==fam][['degraded_expectancy']],slip[slip.family==fam][['degraded_expectancy']],que[que.family==fam][['degraded_expectancy']],stressm[stressm.family==fam][['degraded_expectancy']]],ignore_index=True)
  avg=float(degraded.degraded_expectancy.mean()) if not degraded.empty else 0; rate=(base_exp-avg)/abs(base_exp) if base_exp else 0; score=max(0,min(100,100*(1-max(0,rate))))
  rows.append({'family':fam,'forward_expectancy':round(base_exp,4),'average_degraded_expectancy':round(avg,4),'degradation_rate':round(rate,4),'execution_resilience_score':round(score,2),'latency_sensitivity':sensitivity(lat[lat.family==fam]),'slippage_sensitivity':sensitivity(slip[slip.family==fam]),'fill_quality_dependency':sensitivity(que[que.family==fam]),'spread_fragility':'HIGH' if float(base.entry_spread_ticks.median())>3 else 'LOW','recommended_next_action': 'RETAIN_FOR_SHADOW_EXECUTION_RESEARCH' if avg>0 and score>=75 else 'WATCH_EXECUTION_DEGRADATION' if avg>0 and score>=50 else 'EDGE_DECAY_MONITOR_ONLY' if avg>0 else 'DO_NOT_ADVANCE_EXECUTION_RESEARCH'})
 scores=pd.DataFrame(rows).sort_values(['execution_resilience_score','average_degraded_expectancy'],ascending=False)
 return scores.copy(),scores.copy(),scores[['family','forward_expectancy','average_degraded_expectancy','degradation_rate','execution_resilience_score']].copy(),scores[['family','recommended_next_action','execution_resilience_score','average_degraded_expectancy','latency_sensitivity','slippage_sensitivity','fill_quality_dependency','spread_fragility']].copy()

def shadow(ds,scores):
 m=dict(zip(scores.family,scores.execution_resilience_score)); x=ds.copy(); x['execution_resilience_score']=x.family.map(m).fillna(0)
 def st(r):
  if r.execution_resilience_score>=75 and r.forward_expectancy>0 and r.entry_spread_ticks<=2 and r.mae_ticks<=2: return 'EXECUTABLE_CORE_MATCH'
  if r.execution_resilience_score>=55 and r.forward_expectancy>0: return 'EXECUTABLE_WATCH_MATCH'
  if r.entry_spread_ticks>4: return 'SPREAD_FAILURE'
  if r.mae_ticks>5: return 'QUEUE_FAILURE'
  if r.execution_resilience_score<35: return 'DEGRADATION_REJECT'
  return 'DEGRADATION_REJECT'
 x['realistic_shadow_state']=x.apply(st,axis=1)
 summ=x.groupby(['realistic_shadow_state','family'],dropna=False).agg(rows=('event_id','count'),forward_expectancy=('forward_expectancy','mean'),mean_mae=('mae_ticks','mean'),median_spread=('entry_spread_ticks','median'),mean_quality=('continuation_quality_score','mean'),mean_resilience=('execution_resilience_score','mean')).reset_index()
 for c in summ.select_dtypes(include=['float64','float32']).columns: summ[c]=summ[c].round(4)
 fail=x[x.realistic_shadow_state.isin(['QUEUE_FAILURE','LATENCY_FAILURE','SPREAD_FAILURE','SLIPPAGE_FAILURE','DEGRADATION_REJECT'])].copy()
 if fail.empty: fail=x.tail(1).copy(); fail['failure_reason']='NO_REALISTIC_FAILURE_DETECTED'
 else: fail['failure_reason']=fail.realistic_shadow_state
 return x,summ,fail

def go(scores):
 viable=scores[(scores.average_degraded_expectancy>0)&(scores.execution_resilience_score>=50)].copy()
 decision='RESEARCH_CONTINUE_EXECUTION_REALISM_SURVIVES' if not viable.empty else 'RESEARCH_CONTINUE_EDGE_FRAGILE'
 reason='At least one structural family remains positive after deterministic execution degradation simulation.' if not viable.empty else 'Execution degradation materially weakens or destroys apparent structural edge.'
 best=viable.sort_values(['execution_resilience_score','average_degraded_expectancy'],ascending=False).head(1)
 return {'decision':decision,'reason':reason,'best_execution_resilient_family':best.iloc[0].to_dict() if not best.empty else {},'research_only':True,'calls_betfair_api':False,'places_orders':False,'modifies_database':False}

def run(output_dir:Path=EXPORT_DIR):
 output_dir.mkdir(parents=True,exist_ok=True)
 inputs={}; meta={}
 for name,path in INPUT_PATHS.items(): inputs[name],meta[name]=safe_read(path,100000)
 ds,ds_meta=prepare(inputs)
 lat_sum,lat_det,lat_col,lat_rank=latency(ds); slip_sum,spread_res,spread_frag,slip_rank=slippage(ds); q_sum,partial,filldep,complete=queue(ds); stressm,breaks,heat,failzones=stress(ds); ranks,scores,postdeg,recs=resilience(ds,lat_sum,slip_sum,q_sum,stressm); slog,ssum,sfail=shadow(ds,scores); decision=go(scores)
 exports={'latency_degradation_summary_v19_1.csv':lat_sum,'latency_degradation_detail_v19_1.csv':lat_det,'latency_collapse_warning_report_v19_1.csv':lat_col,'latency_survivability_rankings_v19_1.csv':lat_rank,'slippage_impact_summary_v19_1.csv':slip_sum,'spread_expansion_resilience_v19_1.csv':spread_res,'spread_fragility_report_v19_1.csv':spread_frag,'post_slippage_expectancy_rankings_v19_1.csv':slip_rank,'queue_position_survivability_v19_1.csv':q_sum,'partial_fill_impact_summary_v19_1.csv':partial,'fill_quality_dependence_report_v19_1.csv':filldep,'execution_completion_matrix_v19_1.csv':complete,'execution_stress_matrix_v19_1.csv':stressm,'structural_breakpoint_report_v19_1.csv':breaks,'edge_survival_heatmap_v19_1.csv':heat,'degradation_failure_zones_v19_1.csv':failzones,'live_execution_resilience_rankings_v19_1.csv':ranks,'execution_realism_family_scores_v19_1.csv':scores,'post_degradation_expectancy_summary_v19_1.csv':postdeg,'execution_stability_recommendations_v19_1.csv':recs,'realistic_shadow_execution_log_v19_1.csv':slog,'realistic_shadow_execution_summary_v19_1.csv':ssum,'realistic_execution_failure_report_v19_1.csv':sfail}
 for fn,df in exports.items(): df.to_csv(output_dir/fn,index=False)
 model={'tool':TOOL_NAME,'version':VERSION,'generated_utc':now(),'rows_scored':int(len(ds)),'family_count':int(ds.family.nunique()),'best_family':decision.get('best_execution_resilient_family',{}).get('family'),'go_no_go_decision':decision['decision'],'primary_question':'Does the discovered structural edge survive realistic execution degradation?','research_only':True}
 status={'tool':TOOL_NAME,'generated_utc':now(),'mode':'RESEARCH_ONLY_NO_LIVE_BETTING','phase':'EXECUTION_REALISM_LIVE_DEGRADATION_RESISTANCE','enabled':True,'rows_scored':int(len(ds)),'dataset':ds_meta,'inputs':meta,'outputs':{k:str(output_dir/k) for k in exports},'json_outputs':{'status_json':str(output_dir/'execution_realism_status_v19_1.json'),'model_summary_json':str(output_dir/'execution_realism_model_summary_v19_1.json'),'go_no_go_json':str(output_dir/'execution_realism_go_no_go_v19_1.json')},'safety':{'calls_betfair_api':False,'places_orders':False,'opens_paper_trades':False,'modifies_database_schema':False,'modifies_database_rows':False,'modifies_scanner_router_cadence':False,'modifies_execution_gates':False,'research_only':True}}
 (output_dir/'execution_realism_status_v19_1.json').write_text(json.dumps(status,indent=2),encoding='utf-8'); (output_dir/'execution_realism_model_summary_v19_1.json').write_text(json.dumps(model,indent=2),encoding='utf-8'); (output_dir/'execution_realism_go_no_go_v19_1.json').write_text(json.dumps(decision,indent=2),encoding='utf-8')
 return status
if __name__=='__main__': print(json.dumps(run(),indent=2))
