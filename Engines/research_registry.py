from pathlib import Path
from typing import Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent

ENGINE_REGISTRY: List[Dict[str, object]] = [
    {"engine_id": "session_integrity_v13_6", "name": "Session integrity audit v13.6", "script": "session_integrity_audit_v13_6.py", "category": "session_health", "required": True, "outputs": ["session_integrity_summary_v13_6.csv", "session_trade_distribution_v13_6.csv"]},
    {"engine_id": "behavioural_response_review_v13_6", "name": "Behavioural response review v13.6", "script": "behavioural_response_review_v13_6.py", "category": "behavioural_state_research", "required": True, "outputs": ["behavioural_response_review_v13_6.csv", "behavioural_response_by_session_v13_6.csv"]},
    {"engine_id": "research_status_v13_6_1", "name": "Unified research status engine v13.6.1", "script": "research_status_engine.py", "category": "platform_health", "required": True, "outputs": ["research_status_summary.csv", "research_status_alerts.csv"]},
]

OUTPUT_REGISTRY: List[Dict[str, object]] = [
    {"file": "session_integrity_summary_v13_6.csv", "category": "session_health", "max_age_minutes": 1440, "required": True},
    {"file": "session_trade_distribution_v13_6.csv", "category": "session_health", "max_age_minutes": 1440, "required": False},
    {"file": "behavioural_response_review_v13_6.csv", "category": "behavioural_state_research", "max_age_minutes": 1440, "required": True},
    {"file": "behavioural_response_by_session_v13_6.csv", "category": "behavioural_state_research", "max_age_minutes": 1440, "required": False},
    {"file": "scanner_health_summary.csv", "category": "scanner_health", "max_age_minutes": 60, "required": False},
    {"file": "scanner_health_events.csv", "category": "scanner_health", "max_age_minutes": 60, "required": False},
    {"file": "paper_session_summary.csv", "category": "paper_sessions", "max_age_minutes": 1440, "required": False},
    {"file": "trade_lifecycle_summary.csv", "category": "research", "max_age_minutes": 1440, "required": False},
    {"file": "trade_replay_summary.csv", "category": "research", "max_age_minutes": 1440, "required": False},
    {"file": "composite_behaviour_summary.csv", "category": "research", "max_age_minutes": 1440, "required": False},
    {"file": "behaviour_stability_summary.csv", "category": "research", "max_age_minutes": 1440, "required": False},
    {"file": "early_behaviour_monitor_summary.csv", "category": "research", "max_age_minutes": 1440, "required": False},
    {"file": "adaptive_survival_management_summary.csv", "category": "research", "max_age_minutes": 1440, "required": False},
    {"file": "v12_latest_research_scorecard.csv", "category": "orchestrator", "max_age_minutes": 1440, "required": False},
    {"file": "v12_latest_research_summary.json", "category": "orchestrator", "max_age_minutes": 1440, "required": False},
]


def registry_output_names() -> List[str]:
    names = set()
    for engine in ENGINE_REGISTRY:
        for output in engine.get("outputs", []):
            names.add(str(output))
    for output in OUTPUT_REGISTRY:
        names.add(str(output["file"]))
    return sorted(names)
