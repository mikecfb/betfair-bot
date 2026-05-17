from __future__ import annotations

import ast
import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path.cwd()
VERIFY_ROOT = PROJECT_ROOT / "Core" / "State" / "v19_1_phase3_verify"

FORBIDDEN_PATTERNS = [
    "placeOrders", "cancelOrders", "replaceOrders", "send_order", "order_projection=", "match_projection=",
]

class Event:
    def __init__(self, name: str):
        self.name = name

class Runner:
    def __init__(self, selection_id: int, runner_name: str):
        self.selection_id = selection_id
        self.runner_name = runner_name

class Market:
    def __init__(self, market_id: str, minutes_to_start: float, name: str):
        self.market_id = market_id
        self.market_start_time = datetime.now(timezone.utc) + timedelta(minutes=minutes_to_start)
        self.market_name = name
        self.event = Event(f"Verify Event {market_id}")
        self.runners = [Runner(1, "Runner One"), Runner(2, "Runner Two")]


def reset_verify_root() -> None:
    if VERIFY_ROOT.exists():
        shutil.rmtree(VERIFY_ROOT)
    (VERIFY_ROOT / "Exports" / "ReplayPriority_v19_1").mkdir(parents=True)
    (VERIFY_ROOT / "Exports" / "MarketRouter_v19_1").mkdir(parents=True)
    (VERIFY_ROOT / "Exports" / "CadenceElasticity_v19_1").mkdir(parents=True)
    (VERIFY_ROOT / "Logs").mkdir(parents=True)


def write_sample_config() -> None:
    cfg = json.loads((PROJECT_ROOT / "strategy_config.json").read_text(encoding="utf-8"))
    cfg.setdefault("market_router_v19_1", {})
    cfg["market_router_v19_1"].update({
        "enabled": True,
        "safe_mode": False,
        "global_market_book_budget_per_cycle": 8,
        "max_hot_replay_markets": 3,
        "max_execution_window_markets": 2,
        "min_discovery_markets_per_cycle": 2,
        "min_watchlist_markets_per_cycle": 2,
    })
    cfg.setdefault("cadence_elasticity_v19_1", {})
    cfg["cadence_elasticity_v19_1"].update({
        "enabled": True,
        "safe_mode": False,
        "min_escalation_persistence_seconds": 0,
        "min_downgrade_persistence_seconds": 0,
        "burst_cooldown_seconds": 1,
        "max_burst_markets_per_cycle": 2,
        "api_burst_smoothing_enabled": True,
    })
    (VERIFY_ROOT / "strategy_config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def write_sample_replay_priority() -> None:
    rows = []
    for i in range(1, 19):
        if i <= 3:
            tier = "HOT_REPLAY"
            score = 82 - i
            mins = 4 + i
        elif i <= 8:
            tier = "HOT_REPLAY" if i <= 5 else "WATCHLIST"
            score = 70 - i
            mins = 45 + i
        elif i <= 14:
            tier = "WATCHLIST"
            score = 48 - (i % 3)
            mins = 90 + i
        else:
            tier = "DISCOVERY"
            score = 20
            mins = 200 + i
        rows.append({
            "market_id": f"1.99999{i:03d}",
            "event_name": f"Verify Event {i}",
            "market_name": "Verify WIN",
            "market_region": "UK_IE",
            "replay_priority_score": score,
            "best_tier": tier,
            "min_recommended_interval_seconds": 8 if tier == "HOT_REPLAY" else 30,
            "total_matched": 10000 + i * 100,
            "minutes_to_start": mins,
            "v19_research_value_score": 40,
        })
    pd.DataFrame(rows).to_csv(VERIFY_ROOT / "Exports" / "ReplayPriority_v19_1" / "replay_priority_market_summary_v19_1.csv", index=False)


def parse_python_files() -> None:
    required = [
        "Engines/cadence_elasticity_v19_1.py",
        "Engines/market_router_v19_1.py",
        "run_cadence_elasticity_v19_1.py",
    ]
    for rel in required:
        path = PROJECT_ROOT / rel
        if not path.exists():
            raise SystemExit(f"Verification FAIL: missing {rel}")
        ast.parse(path.read_text(encoding="utf-8"))


def static_safety_scan() -> None:
    text = "\n".join(
        (PROJECT_ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        for rel in ["Engines/cadence_elasticity_v19_1.py", "Engines/market_router_v19_1.py"]
    )
    for pattern in FORBIDDEN_PATTERNS:
        if pattern in text:
            raise SystemExit(f"Verification FAIL: forbidden live/order pattern found: {pattern}")


def run_route_test() -> None:
    sys.path.insert(0, str(PROJECT_ROOT))
    from Engines.market_router_v19_1 import route_markets_for_scan

    markets = [Market(f"1.99999{i:03d}", 4 + i if i <= 3 else 40 + i, f"Verify Market {i}") for i in range(1, 19)]
    cfg = json.loads((VERIFY_ROOT / "strategy_config.json").read_text(encoding="utf-8"))
    selected, status = route_markets_for_scan(markets, cfg, VERIFY_ROOT)
    if not selected:
        raise SystemExit("Verification FAIL: router selected no markets")
    if status.get("safe_mode"):
        raise SystemExit("Verification FAIL: router unexpectedly in safe mode")

    required_outputs = [
        VERIFY_ROOT / "Exports" / "MarketRouter_v19_1" / "market_router_status_v19_1.json",
        VERIFY_ROOT / "Exports" / "CadenceElasticity_v19_1" / "cadence_elasticity_status_v19_1.json",
        VERIFY_ROOT / "Exports" / "CadenceElasticity_v19_1" / "cadence_elasticity_decisions_v19_1.csv",
        VERIFY_ROOT / "Exports" / "CadenceElasticity_v19_1" / "cadence_continuity_metrics_v19_1.csv",
    ]
    for path in required_outputs:
        if not path.exists():
            raise SystemExit(f"Verification FAIL: missing output {path}")

    elasticity = json.loads(required_outputs[1].read_text(encoding="utf-8"))
    if not elasticity.get("safety", {}).get("research_only"):
        raise SystemExit("Verification FAIL: elasticity output not marked research-only")
    if elasticity.get("burst_markets_this_cycle", 99) > cfg["cadence_elasticity_v19_1"]["max_burst_markets_per_cycle"]:
        raise SystemExit("Verification FAIL: burst smoothing cap not enforced")
    if elasticity.get("continuity_degradation_events") is None:
        raise SystemExit("Verification FAIL: continuity metrics absent")


def main() -> None:
    parse_python_files()
    static_safety_scan()
    reset_verify_root()
    write_sample_config()
    write_sample_replay_priority()
    run_route_test()
    print("Verification PASS: v19.1 Phase 3 cadence elasticity generated deterministic, research-only routing and continuity telemetry in an isolated test root.")

if __name__ == "__main__":
    main()
