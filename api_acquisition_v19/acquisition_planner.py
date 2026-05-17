from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
from typing import Any, Dict, List
import csv, json, math, statistics

def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()

def fnum(value: Any, default: float = 0.0) -> float:
    try:
        s = str(value).strip()
        if s == "" or s.lower() in {"nan", "none", "null"}: return default
        return float(s)
    except Exception: return default

def inum(value: Any, default: int = 0) -> int:
    try: return int(float(str(value).strip()))
    except Exception: return default

def read_csv(path: Path) -> List[Dict[str, str]]:
    if not path.exists(): return []
    with path.open('r', encoding='utf-8-sig', newline='') as fp: return list(csv.DictReader(fp))

def read_json(path: Path) -> Dict[str, Any]:
    if not path.exists(): return {}
    try: return json.loads(path.read_text(encoding='utf-8'))
    except Exception: return {}

def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = sorted({k for r in rows for k in r.keys()}) if rows else ['empty']
    with path.open('w', encoding='utf-8', newline='') as fp:
        writer = csv.DictWriter(fp, fieldnames=fields); writer.writeheader()
        for row in rows: writer.writerow({k: row.get(k, '') for k in fields})

def write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str), encoding='utf-8')

class AcquisitionPlannerV19:
    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path.cwd(); self.exports = self.root/'Exports'; self.out = self.exports/'Acquisition_v19'; self.out.mkdir(parents=True, exist_ok=True)

    def run(self) -> Dict[str, Any]:
        regional_rows = read_csv(self.root/'regional_research_candidates.csv')
        regional_quality = read_csv(self.root/'regional_market_quality_summary.csv')
        execution_state = read_json(self.exports/'uk_ire_execution_state_recommendations_v16_13.json')
        queue_recs = read_json(self.exports/'uk_ire_queue_execution_recommendations_v16_12.json')
        delayed_replay = read_csv(self.exports/'uk_ire_delayed_entry_replay_v16_10.csv')
        lifecycle = read_csv(self.exports/'trade_lifecycle_detail.csv')
        scanner_status = read_json(self.exports/'scanner_telemetry_status_v16_2_1.json')
        supervisor_state = read_json(self.root/'Core'/'State'/'scanner_supervisor_state_v16_2.json')
        market_rows = self.market_acquisition_rows(regional_rows)
        acquisition_plan = self.acquisition_plan(market_rows)
        continuity = self.replay_continuity(delayed_replay, lifecycle)
        api_efficiency = self.api_efficiency(regional_rows, regional_quality, acquisition_plan)
        session_health = self.session_health(scanner_status, supervisor_state)
        streaming_analysis = self.streaming_feasibility()
        dashboard = self.dashboard_summary(api_efficiency, continuity, session_health, streaming_analysis)
        report = {
            'tool': 'API-Efficient Acquisition & Replay Integrity Framework v19',
            'generated_utc': now_utc(), 'mode': 'RESEARCH_ONLY_NO_LIVE_BETTING',
            'inputs': {'regional_rows': len(regional_rows), 'regional_quality_rows': len(regional_quality), 'delayed_replay_rows': len(delayed_replay), 'lifecycle_rows': len(lifecycle), 'execution_state_available': bool(execution_state), 'queue_recommendations_available': bool(queue_recs), 'scanner_status_available': bool(scanner_status)},
            'api_efficiency': api_efficiency, 'replay_continuity': continuity, 'session_health': session_health, 'streaming_feasibility': streaming_analysis, 'dashboard_summary': dashboard,
            'honest_assessment': self.honest_assessment(api_efficiency, continuity),
            'safety': {'calls_betfair_api': False, 'places_orders': False, 'modifies_database': False, 'multi_account_circumvention': False, 'research_only': True},
        }
        write_json(self.out/'api_acquisition_report_v19.json', report)
        write_csv(self.out/'adaptive_market_acquisition_plan_v19.csv', acquisition_plan)
        write_csv(self.out/'market_research_value_v19.csv', market_rows)
        write_json(self.out/'replay_integrity_report_v19.json', continuity)
        write_json(self.out/'session_recovery_design_v19.json', self.session_recovery_design())
        write_json(self.out/'streaming_vs_polling_assessment_v19.json', streaming_analysis)
        write_csv(self.out/'dashboard_acquisition_summary_v19.csv', [dashboard])
        return report

    def market_acquisition_rows(self, rows):
        grouped={}
        for r in rows:
            mid = r.get('market_id') or r.get('Market ID') or ''
            if not mid: continue
            g=grouped.setdefault(mid, {'market_id': mid,'event_name':r.get('event_name',''),'market_name':r.get('market_name',''),'market_region':r.get('market_region',r.get('region','')),'market_country':r.get('market_country',''),'rows':0,'strict_pass':0,'relaxed_pass':0,'watch_rows':0,'total_matched_values':[],'spread_values':[],'near_miss_values':[],'minutes_values':[],'runner_keys':set()})
            g['rows']+=1; g['strict_pass']+=inum(r.get('strict_pass',0)); g['relaxed_pass']+=inum(r.get('relaxed_pass',0))
            q=str(r.get('quality_band',''))
            if 'WATCH' in q or 'PRIORITY' in q: g['watch_rows']+=1
            g['total_matched_values'].append(fnum(r.get('total_matched'),0)); g['spread_values'].append(fnum(r.get('spread_ticks'),999)); g['near_miss_values'].append(fnum(r.get('near_miss_score'),0)); g['minutes_values'].append(fnum(r.get('minutes_to_start'),999))
            g['runner_keys'].add(r.get('runner_key') or f"{mid}:{r.get('selection_id','')}")
        out=[]
        for g in grouped.values():
            avg_matched=statistics.mean(g['total_matched_values']) if g['total_matched_values'] else 0
            avg_spread=statistics.mean(g['spread_values']) if g['spread_values'] else 999
            avg_near=statistics.mean(g['near_miss_values']) if g['near_miss_values'] else 0
            min_minutes=min(g['minutes_values']) if g['minutes_values'] else 999
            strict_rate=100*g['strict_pass']/max(1,g['rows']); relaxed_rate=100*g['relaxed_pass']/max(1,g['rows'])
            score=self.research_value_score(avg_matched,avg_spread,avg_near,strict_rate,relaxed_rate,min_minutes,g['watch_rows'],g['rows'])
            out.append({'market_id':g['market_id'],'event_name':g['event_name'],'market_name':g['market_name'],'market_region':g['market_region'],'market_country':g['market_country'],'rows':g['rows'],'unique_runners':len(g['runner_keys']),'avg_total_matched':round(avg_matched,2),'avg_spread_ticks':round(avg_spread,2),'avg_near_miss_score':round(avg_near,2),'min_minutes_to_start':round(min_minutes,2),'strict_pass_rate':round(strict_rate,2),'relaxed_pass_rate':round(relaxed_rate,2),'watch_rows':g['watch_rows'],'research_value_score':round(score,2),'acquisition_tier':self.acquisition_tier(score,min_minutes,avg_spread),'snapshot_usefulness':self.snapshot_usefulness(score,avg_spread,min_minutes)})
        out.sort(key=lambda x:x['research_value_score'], reverse=True); return out

    @staticmethod
    def research_value_score(avg_matched, avg_spread, avg_near, strict_rate, relaxed_rate, min_minutes, watch_rows, rows):
        liquidity=min(25.0, math.log10(max(1.0,avg_matched))*5); spread_quality=max(0.0,25.0-min(25.0,avg_spread*2.5)); nearness=min(20.0, avg_near/3); survival=min(20.0, strict_rate*.25+relaxed_rate*.05); watch_density=min(10.0,10.0*watch_rows/max(1,rows)); time_boost=10.0 if 2<=min_minutes<=30 else 5.0 if 30<min_minutes<=90 else 0.0
        return liquidity+spread_quality+nearness+survival+watch_density+time_boost
    @staticmethod
    def acquisition_tier(score, min_minutes, avg_spread):
        if score>=65 and 2<=min_minutes<=30 and avg_spread<=4: return 'HOT_REPLAY_CAPTURE'
        if score>=50 and min_minutes<=90 and avg_spread<=6: return 'ACTIVE_TRACKING'
        if score>=35 and min_minutes<=180: return 'WATCHLIST'
        return 'LOW_VALUE_DISCOVERY'
    @staticmethod
    def snapshot_usefulness(score, avg_spread, min_minutes):
        if score>=65: return 'HIGH'
        if score>=45: return 'MEDIUM'
        if avg_spread>=12: return 'LOW_SPREAD_TOO_WIDE'
        if min_minutes>180: return 'LOW_TOO_EARLY'
        return 'LOW'
    def acquisition_plan(self, market_rows):
        plan=[]
        for m in market_rows:
            tier=m['acquisition_tier']
            if tier=='HOT_REPLAY_CAPTURE': interval,depth,budget=5,'best_prices_plus_market_def','HIGH'
            elif tier=='ACTIVE_TRACKING': interval,depth,budget=15,'best_prices','MEDIUM'
            elif tier=='WATCHLIST': interval,depth,budget=45,'best_prices_light','LOW'
            else: interval,depth,budget=120,'catalogue_only_or_sparse_book','MINIMAL'
            plan.append({'market_id':m['market_id'],'event_name':m['event_name'],'market_name':m['market_name'],'market_region':m['market_region'],'market_country':m['market_country'],'tier':tier,'recommended_interval_seconds':interval,'recommended_data_depth':depth,'api_budget_level':budget,'research_value_score':m['research_value_score'],'snapshot_usefulness':m['snapshot_usefulness'],'reason':self.tier_reason(tier)})
        return plan
    @staticmethod
    def tier_reason(tier):
        return {'HOT_REPLAY_CAPTURE':'High research value inside execution-relevant window; prioritise replay continuity.','ACTIVE_TRACKING':'Promising enough for regular tracking but not maximum cadence.','WATCHLIST':'Monitor for improvement; do not spend heavy request budget yet.','LOW_VALUE_DISCOVERY':'Sparse scanning only; avoid wasting API budget.'}.get(tier,'')
    def replay_continuity(self, delayed, lifecycle):
        paths={}
        for r in delayed:
            key=r.get('trade_id') or r.get('runner_key') or r.get('market_id','')
            if key: paths.setdefault(key,[]).append(r)
        scores=[]; low=0
        for key, rs in paths.items():
            count=len(rs); cont=min(100.0,count*12.5); scores.append(cont)
            if count<4: low+=1
        avg=statistics.mean(scores) if scores else 0.0; coverage=len(delayed)/max(1,len(lifecycle))
        health='GOOD' if avg>=70 and coverage>=.3 else 'PARTIAL' if avg>=40 else 'WEAK'
        return {'replay_rows':len(delayed),'lifecycle_rows':len(lifecycle),'unique_paths':len(paths),'avg_path_continuity_score':round(avg,2),'low_continuity_paths':low,'lifecycle_coverage_ratio':round(coverage,4),'replay_integrity_health':health,'missed_transition_risk':'HIGH' if health=='WEAK' else 'MEDIUM' if health=='PARTIAL' else 'LOW','recommendation':'Improve hot replay capture cadence near execution windows.' if health!='GOOD' else 'Replay continuity is usable; continue collecting unseen days.'}
    def api_efficiency(self, regional_rows, quality_rows, plan):
        total_markets=len({r.get('market_id') for r in regional_rows if r.get('market_id')}); total_rows=len(regional_rows)
        hot=sum(1 for p in plan if p['tier']=='HOT_REPLAY_CAPTURE'); active=sum(1 for p in plan if p['tier']=='ACTIVE_TRACKING'); watch=sum(1 for p in plan if p['tier']=='WATCHLIST'); low=sum(1 for p in plan if p['tier']=='LOW_VALUE_DISCOVERY')
        budget=hot*12+active*4+watch*1.5+low*.5; useful=hot+active; eff=100*useful/max(1,total_markets); waste=100*low/max(1,total_markets)
        return {'total_rows':total_rows,'markets_detected':total_markets,'hot_replay_capture_markets':hot,'active_tracking_markets':active,'watchlist_markets':watch,'low_value_discovery_markets':low,'estimated_relative_request_budget':round(budget,2),'useful_market_ratio_percent':round(eff,2),'low_value_budget_waste_risk_percent':round(waste,2),'api_efficiency_status':'GOOD' if eff>=20 and waste<70 else 'NEEDS_PRIORITISATION','recommendation':'Use tiered cadence: sparse discovery, regular active tracking, high cadence only for hot replay capture.'}
    def session_health(self, scanner_status, supervisor_state):
        age=fnum(scanner_status.get('last_scan_age_seconds'),999999); running=bool(scanner_status.get('scanner_running',False)); err=scanner_status.get('last_error','') or supervisor_state.get('last_error','')
        status='GOOD'
        if 'INVALID_SESSION_INFORMATION' in str(err): status='SESSION_EXPIRED'
        elif age>300: status='STALE'
        elif not running and scanner_status: status='NOT_RUNNING'
        return {'scanner_running':running,'scanner_status':scanner_status.get('scanner_status', supervisor_state.get('status','UNKNOWN')),'last_scan_age_seconds':age if age!=999999 else '','last_error':err,'session_health':status,'requires_session_recovery':status=='SESSION_EXPIRED','recommended_backoff_seconds':60 if status=='SESSION_EXPIRED' else 15}
    @staticmethod
    def session_recovery_design():
        return {'purpose':'Compliance-safe recovery from INVALID_SESSION_INFORMATION without hammering API.','states':['AUTH_OK','SESSION_EXPIRED','RELOGIN_ATTEMPTING','RELOGIN_FAILED_BACKOFF','AUTH_RECOVERED'],'algorithm':['Detect INVALID_SESSION_INFORMATION or ANGX-0003.','Stop normal scan loop immediately.','Wait minimum backoff before retry.','Attempt one controlled login refresh.','Resume only if login succeeds.','Increase backoff on repeated failure.','Expose session status to dashboard telemetry.'],'compliance_safety':['No retry storm.','No multi-account workaround.','No market polling while unauthenticated.','Backoff increases on repeated failures.'],'suggested_patch_point':'betfair_edge_bot.py _main_loop exception handler around run_scan(trading).'}
    @staticmethod
    def streaming_feasibility():
        return {'assessment':'HYBRID_RECOMMENDED_LATER','polling_strengths':['Simple and already implemented.','Adequate for broad discovery and low-value markets.'],'polling_weaknesses':['Can miss micro-transitions.','Replay continuity weak near fast execution windows.','Queue state remains inferred rather than observed.'],'streaming_strengths':['Better state-continuity potential.','Lower redundant polling when markets are quiet.','Better for replay-grade execution research.'],'streaming_risks':['More implementation complexity.','Needs careful reconnection and subscription management.','Can produce more data than research pipeline can use unless filtered.'],'recommended_architecture':'Hybrid: polling for broad discovery, streaming or high-cadence polling only for hot replay-capture markets if compliant access is available.'}
    def dashboard_summary(self, api_eff, continuity, session, streaming):
        health='GOOD'; warnings=[]
        if continuity['replay_integrity_health']!='GOOD': health='DEGRADED'; warnings.append('Replay continuity is not yet strong enough for high-confidence execution modelling.')
        if api_eff['api_efficiency_status']!='GOOD': health='NEEDS_PRIORITISATION'; warnings.append('Too much request budget may be spent on low-value markets.')
        if session['session_health'] not in {'GOOD','UNKNOWN'}: health='SESSION_RISK'; warnings.append('Session health needs controlled recovery/backoff.')
        return {'overall_acquisition_health':health,'hot_replay_capture_markets':api_eff['hot_replay_capture_markets'],'active_tracking_markets':api_eff['active_tracking_markets'],'replay_integrity_health':continuity['replay_integrity_health'],'api_efficiency_status':api_eff['api_efficiency_status'],'session_health':session['session_health'],'streaming_assessment':streaming['assessment'],'warnings':' | '.join(warnings) if warnings else 'No major acquisition warning from available exports.','recommended_action':'Prioritise adaptive acquisition and fresh unseen-day replay continuity before adding new prediction logic.'}
    @staticmethod
    def honest_assessment(api_eff, continuity):
        if continuity['replay_integrity_health']=='WEAK': return 'Telemetry quality is likely limiting research reliability; improve replay continuity before trusting narrow edge pockets.'
        if api_eff['api_efficiency_status']!='GOOD': return 'The data pipeline can be made more efficient by reducing low-value scanning and escalating promising markets only.'
        return 'Acquisition quality is usable, but edge still needs unseen-day validation and execution calibration.'

def run(): return AcquisitionPlannerV19().run()
if __name__=='__main__':
    result=run(); out=Path.cwd()/'Exports'/'Acquisition_v19'
    print('API-Efficient Acquisition & Replay Integrity Framework v19 complete. Outputs:')
    for name in ['api_acquisition_report_v19.json','adaptive_market_acquisition_plan_v19.csv','market_research_value_v19.csv','replay_integrity_report_v19.json','session_recovery_design_v19.json','streaming_vs_polling_assessment_v19.json','dashboard_acquisition_summary_v19.csv']:
        print(f'  {name}: {out/name}')
    print('Status:', result.get('dashboard_summary',{}).get('overall_acquisition_health'))
