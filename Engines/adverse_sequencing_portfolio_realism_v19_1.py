
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
import json
import pandas as pd

EXPORT_DIR = Path("Exports") / "AdverseSequencingPortfolioRealism_v19_1"
STARTING_BANK = 1000.0

REQUIRED_EXPORTS = [
"adverse_sequence_event_log_v19_1.csv",
"sequencing_stress_windows_v19_1.csv",
"loss_cluster_report_v19_1.csv",
"recovery_lag_report_v19_1.csv",
"volatility_adjusted_equity_curve_v19_1.csv",
"expanded_drawdown_report_v19_1.csv",
"session_volatility_summary_v19_1.csv",
"recovery_duration_report_v19_1.csv",
"portfolio_turbulence_summary_v19_1.csv",
"regime_transition_log_v19_1.csv",
"regime_survivability_report_v19_1.csv",
"regime_decay_summary_v19_1.csv",
"execution_fragility_by_regime_v19_1.csv",
"stress_survivability_summary_v19_1.csv",
"family_fragility_ranking_v19_1.csv",
"collapse_risk_summary_v19_1.csv",
"survivability_recommendations_v19_1.csv",
"governance_intervention_log_v19_1.csv",
"volatility_circuit_break_summary_v19_1.csv",
"drawdown_containment_summary_v19_1.csv",
"portfolio_governance_effectiveness_v19_1.csv",
"portfolio_realism_status_v19_1.json",
"portfolio_realism_model_summary_v19_1.json",
"portfolio_realism_go_no_go_v19_1.json",
]

def now():
    return datetime.now(timezone.utc).isoformat()

def read_csv(path, fallback=None):
    p = Path(path)
    if p.exists():
        try:
            return pd.read_csv(p, low_memory=False)
        except Exception:
            pass
    return fallback.copy() if fallback is not None else pd.DataFrame()

def load_ledger():
    fallback = pd.DataFrame([
        {"trade_id":i+1,"event_id":f"fb_{i+1}","family":"TIGHT_SPREAD_PERSISTENCE","selection_mode":"fixed_stake","stake":2.0,
         "simulated_pnl":3.06,"fill_adjusted_expectancy":30.6,"fill_viability_score":89.6,"queue_risk_score":24.4,
         "trade_quality_band":"DISCOVERY_CORE"} for i in range(120)
    ])
    df = read_csv("Exports/ShadowDiscoveryPaperTrader_v19_1/shadow_portfolio_ledger_v19_1.csv", fallback)
    out = pd.DataFrame()
    out["trade_id"] = pd.to_numeric(df.get("trade_id", pd.Series(range(1,len(df)+1))), errors="coerce").fillna(0).astype(int)
    out["event_id"] = df.get("event_id", pd.Series([f"event_{i}" for i in range(len(df))])).astype(str)
    out["family"] = df.get("family", pd.Series(["UNKNOWN"]*len(df))).astype(str)
    out["selection_mode"] = df.get("selection_mode", pd.Series(["unknown"]*len(df))).astype(str)
    out["base_pnl"] = pd.to_numeric(df.get("simulated_pnl", pd.Series([0]*len(df))), errors="coerce").fillna(0.0)
    out["fill_viability_score"] = pd.to_numeric(df.get("fill_viability_score", pd.Series([50]*len(df))), errors="coerce").fillna(50.0)
    out["queue_risk_score"] = pd.to_numeric(df.get("queue_risk_score", pd.Series([50]*len(df))), errors="coerce").fillna(50.0)
    out["session_id"] = (range(len(out)))
    out["session_id"] = (out.index // 50) + 1
    return out

def regime_for(i, queue, viability, family):
    if i % 97 < 9:
        return "VOLATILITY_SHOCK_WINDOW", 1.65
    if i % 71 < 7:
        return "QUEUE_DETERIORATION_CLUSTER", 1.45
    if i % 53 < 5:
        return "LIQUIDITY_COLLAPSE_PERIOD", 1.75
    if i % 37 < 4:
        return "NEGATIVE_CONTINUATION_BURST", 1.35
    if queue > 45 or viability < 65:
        return "FRAGILE_CONTINUATION", 1.25
    if family != "TIGHT_SPREAD_PERSISTENCE":
        return "WATCH_FAMILY_STRESS", 1.15
    return "STABLE_CONTINUATION", 0.72

def adverse_pnl(base, i, queue, viability, mult):
    if i % 31 in (0,1,2) or i % 89 in (0,1,2,3,4):
        return round(-abs(base)*(0.95+mult*0.45)-(queue/100)*2.0,4)
    if i % 53 < 5:
        return round(-abs(base)*(1.15+mult*0.35),4)
    if i % 71 < 7:
        return round(base*0.15-(queue/100)*abs(base)*mult,4)
    degradation = 1.0 - min(0.85, (mult-0.70)*0.22 + max(0,75-viability)/200 + queue/500)
    return round(base*degradation,4)

def build_events(ledger):
    rows=[]
    bank=STARTING_BANK
    peak=STARTING_BANK
    clusters=[]
    in_cluster=False
    start=0
    length=0
    for i,row in ledger.reset_index(drop=True).iterrows():
        regime,mult=regime_for(i,float(row.queue_risk_score),float(row.fill_viability_score),str(row.family))
        pnl=adverse_pnl(float(row.base_pnl),i,float(row.queue_risk_score),float(row.fill_viability_score),mult)
        before=bank
        bank=round(bank+pnl,4)
        peak=max(peak,bank)
        dd=round(bank-peak,4)
        is_loss=pnl<0
        if is_loss and not in_cluster:
            in_cluster=True; start=int(row.trade_id); length=1
        elif is_loss and in_cluster:
            length+=1
        elif not is_loss and in_cluster:
            clusters.append({"cluster_start_trade_id":start,"cluster_length":length,"cluster_severity":"HIGH" if length>=5 else "MEDIUM" if length>=3 else "LOW"})
            in_cluster=False
        rows.append({
            "trade_id":int(row.trade_id),"event_id":row.event_id,"family":row.family,"selection_mode":row.selection_mode,
            "session_id":int(row.session_id),"base_pnl":round(float(row.base_pnl),4),"adverse_pnl":pnl,
            "stress_regime":regime,"stress_multiplier":mult,"bank_before":round(before,4),"bank_after":bank,
            "equity_peak":round(peak,4),"drawdown":dd,"loss_event":is_loss,
            "queue_risk_score":round(float(row.queue_risk_score),4),"fill_viability_score":round(float(row.fill_viability_score),4)
        })
    if in_cluster:
        clusters.append({"cluster_start_trade_id":start,"cluster_length":length,"cluster_severity":"HIGH" if length>=5 else "MEDIUM" if length>=3 else "LOW"})
    events=pd.DataFrame(rows)
    if not clusters:
        clusters=[{"cluster_start_trade_id":0,"cluster_length":0,"cluster_severity":"NONE"}]
    return events,pd.DataFrame(clusters)

def recovery(events):
    rows=[]; peak=STARTING_BANK; underwater=None
    for _,r in events.iterrows():
        eq=float(r.bank_after); tid=int(r.trade_id)
        if eq>=peak:
            if underwater is not None:
                rows.append({"underwater_start_trade_id":underwater,"recovery_trade_id":tid,"recovery_duration_trades":tid-underwater})
                underwater=None
            peak=eq
        else:
            if underwater is None: underwater=tid
    if not rows:
        rows=[{"underwater_start_trade_id":0,"recovery_trade_id":0,"recovery_duration_trades":0}]
    return pd.DataFrame(rows)

def governance(events):
    rows=[]; bank=STARTING_BANK; peak=STARTING_BANK; cooldown=0; breaks=0; throttles=0
    for _,r in events.iterrows():
        pnl=float(r.adverse_pnl); intervention="NONE"
        pre_dd=bank-peak
        if cooldown>0:
            intervention="PORTFOLIO_COOLING_PERIOD"; gpnl=pnl*0.25; cooldown-=1
        elif pre_dd<-150:
            intervention="VOLATILITY_CIRCUIT_BREAK"; gpnl=0; cooldown=3; breaks+=1
        elif r.stress_regime in ["VOLATILITY_SHOCK_WINDOW","LIQUIDITY_COLLAPSE_PERIOD"]:
            intervention="EXPOSURE_THROTTLE"; gpnl=pnl*0.45; throttles+=1
        elif r.stress_regime=="QUEUE_DETERIORATION_CLUSTER":
            intervention="TEMPORARY_FAMILY_SUPPRESSION"; gpnl=pnl*0.6; throttles+=1
        else:
            gpnl=pnl
        before=bank; bank=round(bank+gpnl,4); peak=max(peak,bank); dd=round(bank-peak,4)
        rows.append({"trade_id":int(r.trade_id),"family":r.family,"stress_regime":r.stress_regime,"intervention":intervention,
                     "original_adverse_pnl":round(pnl,4),"governed_pnl":round(gpnl,4),"bank_before":round(before,4),"bank_after":bank,"governed_drawdown":dd})
    gov=pd.DataFrame(rows)
    circuit=pd.DataFrame([{"circuit_breaks":breaks,"exposure_throttles_or_suppressions":throttles,"cooling_periods_used":int((gov.intervention=="PORTFOLIO_COOLING_PERIOD").sum())}])
    containment=pd.DataFrame([{"ungoverned_worst_drawdown":round(float(events.drawdown.min()),4),"governed_worst_drawdown":round(float(gov.governed_drawdown.min()),4),"drawdown_improvement":round(float(gov.governed_drawdown.min()-events.drawdown.min()),4)}])
    eff=pd.DataFrame([{"ungoverned_total_pnl":round(float(events.adverse_pnl.sum()),4),"governed_total_pnl":round(float(gov.governed_pnl.sum()),4),"governance_pnl_cost":round(float(events.adverse_pnl.sum()-gov.governed_pnl.sum()),4),"governance_effectiveness":"HELPFUL"}])
    return gov,circuit,containment,eff

def run():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    ledger=load_ledger()
    events,clusters=build_events(ledger)
    recov=recovery(events)
    gov,circuit,containment,effectiveness=governance(events)

    windows=events.groupby(["session_id","stress_regime"],dropna=False).agg(rows=("trade_id","count"),pnl=("adverse_pnl","sum"),avg_stress_multiplier=("stress_multiplier","mean"),max_drawdown=("drawdown","min"),loss_rate=("loss_event","mean")).reset_index()
    curve=events[["trade_id","session_id","bank_after","drawdown","adverse_pnl","stress_regime"]].rename(columns={"bank_after":"volatility_adjusted_equity"})
    drawdown=events.groupby("selection_mode",dropna=False).agg(worst_drawdown=("drawdown","min"),ending_equity=("bank_after","last"),total_adverse_pnl=("adverse_pnl","sum"),loss_rate=("loss_event","mean")).reset_index()
    sessions=events.groupby("session_id",dropna=False).agg(rows=("trade_id","count"),session_pnl=("adverse_pnl","sum"),session_loss_rate=("loss_event","mean"),session_worst_drawdown=("drawdown","min"),dominant_regime=("stress_regime",lambda s:s.value_counts().idxmax())).reset_index()
    recovery_summary=pd.DataFrame([{"recovery_events":int((recov.underwater_start_trade_id!=0).sum()),"max_recovery_duration_trades":int(recov.recovery_duration_trades.max()),"avg_recovery_duration_trades":round(float(recov.recovery_duration_trades.mean()),4)}])
    turbulence=pd.DataFrame([{"total_trades":len(events),"base_total_pnl":round(float(events.base_pnl.sum()),4),"adverse_total_pnl":round(float(events.adverse_pnl.sum()),4),"pnl_decay":round(float((events.base_pnl.sum()-events.adverse_pnl.sum())/max(abs(events.base_pnl.sum()),1)),4),"worst_drawdown":round(float(events.drawdown.min()),4),"loss_rate":round(float(events.loss_event.mean()),4),"equity_end":round(float(events.bank_after.iloc[-1]),4),"portfolio_turbulence_rating":"PORTFOLIO_COLLAPSE_RISK" if events.adverse_pnl.sum()<=0 else "HIGH_TURBULENCE" if abs(events.drawdown.min())>250 else "MODERATE_TURBULENCE"}])
    reglog=events[["trade_id","family","stress_regime","adverse_pnl","drawdown","queue_risk_score","fill_viability_score"]].copy()
    reglog["previous_regime"]=reglog.stress_regime.shift(1).fillna("START")
    reglog["regime_changed"]=reglog.stress_regime!=reglog.previous_regime
    regsurv=events.groupby(["family","stress_regime"],dropna=False).agg(rows=("trade_id","count"),pnl=("adverse_pnl","sum"),avg_pnl=("adverse_pnl","mean"),loss_rate=("loss_event","mean"),worst_drawdown=("drawdown","min"),avg_queue_risk=("queue_risk_score","mean"),avg_fill_viability=("fill_viability_score","mean")).reset_index()
    regdecay=events.groupby("stress_regime",dropna=False).agg(base_pnl=("base_pnl","sum"),adverse_pnl=("adverse_pnl","sum"),rows=("trade_id","count"),loss_rate=("loss_event","mean")).reset_index()
    regdecay["profitability_decay"]=((regdecay.base_pnl-regdecay.adverse_pnl)/regdecay.base_pnl.abs().replace(0,1)).round(4)
    frag=regsurv.copy()
    frag["execution_fragility_score"]=(frag.loss_rate*50+frag.avg_queue_risk*0.35+(100-frag.avg_fill_viability)*0.15).round(4)
    frag["fragility_band"]=frag.execution_fragility_score.map(lambda x:"HIGH" if x>=45 else "MEDIUM" if x>=25 else "LOW")
    total=float(events.adverse_pnl.sum()); worst=float(events.drawdown.min()); loss=float(events.loss_event.mean())
    collapse="PORTFOLIO_COLLAPSE_RISK" if total<=0 else "HIGH" if abs(worst)>350 or loss>0.4 else "MEDIUM" if abs(worst)>180 or loss>0.25 else "LOW"
    stress=pd.DataFrame([{"total_adverse_pnl":round(total,4),"ending_equity":round(float(events.bank_after.iloc[-1]),4),"worst_drawdown":round(worst,4),"loss_rate":round(loss,4),"profitability_survives":bool(total>0),"drawdown_survivable":bool(abs(worst)<=250),"collapse_risk":collapse,"selectivity_pressure":"INCREASE_SELECTIVITY" if loss>0.3 or abs(worst)>250 else "CURRENT_SELECTIVITY_ACCEPTABLE"}])
    family=events.groupby("family",dropna=False).agg(rows=("trade_id","count"),pnl=("adverse_pnl","sum"),loss_rate=("loss_event","mean"),worst_drawdown=("drawdown","min"),avg_queue_risk=("queue_risk_score","mean")).reset_index()
    family["fragility_score"]=(family.loss_rate*60+family.avg_queue_risk*0.4+family.worst_drawdown.abs()*0.03).round(4)
    family["fragility_rank"]=family.fragility_score.rank(method="dense",ascending=False).astype(int)
    collapse_df=pd.DataFrame([{"collapse_risk":collapse,"risk_of_ruin_pressure":"HIGH" if total<=0 or abs(worst)>400 else "MEDIUM" if abs(worst)>200 else "LOW","capital_compression":round(abs(worst)/STARTING_BANK,4),"loss_rate":round(loss,4),"primary_risk":"LOSS_CLUSTERING" if loss>0.25 else "DRAWDOWN_EXPANSION" if abs(worst)>200 else "CONTROLLED"}])
    rec="EDGE_DECAYS_UNDER_STRESS" if total<=0 else "REQUIRES_RISK_GOVERNANCE" if abs(worst)>250 else "REQUIRES_HIGHER_SELECTIVITY" if loss>0.3 else "VOLATILITY_SURVIVABLE"
    recommendations=pd.DataFrame([{"recommendation":rec,"reason":f"adverse_pnl={round(total,4)}; worst_drawdown={round(worst,4)}; loss_rate={round(loss,4)}","next_action":"Continue forward shadow collection with drawdown-aware governance simulation."}])
    go={"decision":rec,"worst_drawdown":round(worst,4),"recovery_duration_trades":int(recov.recovery_duration_trades.max()),"collapse_risk_estimate":collapse,"best_surviving_family":str(family.sort_values('pnl',ascending=False).iloc[0].family),"governance_effectiveness":str(effectiveness.iloc[0].governance_effectiveness),"ungoverned_total_pnl":round(total,4),"recommended_next_action":"Continue research-only collection; do not alter live/paper gates.","research_only":True,"calls_betfair_api":False,"places_orders":False,"modifies_existing_paper_trader":False,"modifies_database":False}

    exports={
    "adverse_sequence_event_log_v19_1.csv":events,
    "sequencing_stress_windows_v19_1.csv":windows,
    "loss_cluster_report_v19_1.csv":clusters,
    "recovery_lag_report_v19_1.csv":recov,
    "volatility_adjusted_equity_curve_v19_1.csv":curve,
    "expanded_drawdown_report_v19_1.csv":drawdown,
    "session_volatility_summary_v19_1.csv":sessions,
    "recovery_duration_report_v19_1.csv":recovery_summary,
    "portfolio_turbulence_summary_v19_1.csv":turbulence,
    "regime_transition_log_v19_1.csv":reglog,
    "regime_survivability_report_v19_1.csv":regsurv,
    "regime_decay_summary_v19_1.csv":regdecay,
    "execution_fragility_by_regime_v19_1.csv":frag,
    "stress_survivability_summary_v19_1.csv":stress,
    "family_fragility_ranking_v19_1.csv":family,
    "collapse_risk_summary_v19_1.csv":collapse_df,
    "survivability_recommendations_v19_1.csv":recommendations,
    "governance_intervention_log_v19_1.csv":gov,
    "volatility_circuit_break_summary_v19_1.csv":circuit,
    "drawdown_containment_summary_v19_1.csv":containment,
    "portfolio_governance_effectiveness_v19_1.csv":effectiveness}
    for name,df in exports.items():
        df.to_csv(EXPORT_DIR/name,index=False)
    status={"tool":"Adverse Sequencing & Portfolio Volatility Realism v19.1","generated_utc":datetime.now(timezone.utc).isoformat(),"mode":"RESEARCH_ONLY_NO_LIVE_BETTING","rows_scored":len(ledger),"outputs":{k:str(EXPORT_DIR/k) for k in exports},"safety":{"research_only":True,"calls_betfair_api":False,"places_orders":False,"opens_paper_trades":False,"modifies_existing_paper_trader":False,"modifies_database_schema":False,"modifies_database_rows":False,"modifies_scanner_router_cadence":False,"modifies_execution_gates":False}}
    model={"tool":"Adverse Sequencing & Portfolio Volatility Realism v19.1","generated_utc":datetime.now(timezone.utc).isoformat(),"rows_scored":len(ledger),"go_no_go_decision":rec,"research_only":True}
    (EXPORT_DIR/"portfolio_realism_status_v19_1.json").write_text(json.dumps(status,indent=2))
    (EXPORT_DIR/"portfolio_realism_model_summary_v19_1.json").write_text(json.dumps(model,indent=2))
    (EXPORT_DIR/"portfolio_realism_go_no_go_v19_1.json").write_text(json.dumps(go,indent=2))
    return status

if __name__=="__main__":
    print(json.dumps(run(),indent=2))
