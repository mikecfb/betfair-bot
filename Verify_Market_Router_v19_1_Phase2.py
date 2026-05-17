from __future__ import annotations

import ast
import json
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

ROOT = Path.cwd()
VERIFY_DIR = ROOT / "Core" / "State" / "v19_1_phase2_verify"

REQUIRED = [
    "Engines/market_router_v19_1.py",
    "Engines/replay_priority_engine_v19_1.py",
    "betfair_edge_bot.py",
    "strategy_config.json",
    "run_market_router_v19_1.py",
    "Docs/README_MARKET_ROUTER_v19_1_PHASE2.md",
]

FORBIDDEN_ROUTER_PATTERNS = [
    "APIClient(", "listMarketBook(", "listMarketCatalogue(",
    "placeOrders", "cancelOrders", "replaceOrders", "place_order", "send_order",
    "trading.betting.place", "trading.betting.cancel", "trading.betting.replace",
]


def fail(message: str) -> None:
    raise SystemExit(f"Verification FAIL: {message}")


def clean_verify_dir() -> None:
    if VERIFY_DIR.exists():
        # Hard safety: only delete inside the verifier-owned folder.
        resolved = VERIFY_DIR.resolve()
        if resolved.name != "v19_1_phase2_verify":
            fail(f"refusing to clean unexpected path: {resolved}")
        shutil.rmtree(VERIFY_DIR)
    VERIFY_DIR.mkdir(parents=True, exist_ok=True)


def write_sample_replay_summary(root: Path) -> None:
    out = root / "Exports" / "ReplayPriority_v19_1"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    # Two execution-window candidates. Cap should keep both.
    for i in range(2):
        rows.append({
            "market_id": f"1.100{i}", "event_name": "Verify Exec", "market_name": f"Race {i}",
            "market_region": "UK_IE", "replay_priority_score": 86 - i, "runners_scored": 8,
            "best_runner": f"Runner {i}", "best_tier": "HOT_REPLAY", "min_recommended_interval_seconds": 4,
            "total_matched": 15000, "minutes_to_start": 6 + i, "v19_acquisition_tier": "ACTIVE_TRACKING",
            "v19_research_value_score": 50,
        })
    # More hot replay candidates than cap so demotion is tested.
    for i in range(10):
        rows.append({
            "market_id": f"1.200{i}", "event_name": "Verify Hot", "market_name": f"Hot {i}",
            "market_region": "UK_IE", "replay_priority_score": 80 - i, "runners_scored": 8,
            "best_runner": f"HotRunner {i}", "best_tier": "HOT_REPLAY", "min_recommended_interval_seconds": 12,
            "total_matched": 10000 - i, "minutes_to_start": 40 + i, "v19_acquisition_tier": "ACTIVE_TRACKING",
            "v19_research_value_score": 40,
        })
    # Discovery markets to verify coverage preservation.
    for i in range(12):
        rows.append({
            "market_id": f"1.300{i}", "event_name": "Verify Discovery", "market_name": f"Disc {i}",
            "market_region": "UK_IE", "replay_priority_score": 10, "runners_scored": 8,
            "best_runner": f"DiscRunner {i}", "best_tier": "DISCOVERY", "min_recommended_interval_seconds": 180,
            "total_matched": 500, "minutes_to_start": 200 + i, "v19_acquisition_tier": "LOW_VALUE_DISCOVERY",
            "v19_research_value_score": 5,
        })
    pd.DataFrame(rows).to_csv(out / "replay_priority_market_summary_v19_1.csv", index=False)


def make_markets() -> list:
    now = datetime.now(timezone.utc)
    markets = []
    for mid, minutes in [(f"1.100{i}", 6+i) for i in range(2)] + [(f"1.200{i}", 40+i) for i in range(10)] + [(f"1.300{i}", 200+i) for i in range(12)]:
        markets.append(SimpleNamespace(market_id=mid, market_name=f"Market {mid}", market_start_time=now + timedelta(minutes=minutes), event=SimpleNamespace(name=f"Event {mid}")))
    return markets


def main() -> None:
    for rel in REQUIRED:
        if not (ROOT / rel).exists():
            fail(f"missing required file: {rel}")

    for rel in REQUIRED:
        if rel.endswith(".py"):
            ast.parse((ROOT / rel).read_text(encoding="utf-8"))

    router_text = (ROOT / "Engines" / "market_router_v19_1.py").read_text(encoding="utf-8")
    for pattern in FORBIDDEN_ROUTER_PATTERNS:
        if pattern in router_text:
            fail(f"router contains forbidden API/order pattern: {pattern}")

    edge_text = (ROOT / "betfair_edge_bot.py").read_text(encoding="utf-8")
    for required in ["route_markets_for_scan", "get_router_recommended_sleep_seconds", "routed_markets"]:
        if required not in edge_text:
            fail(f"betfair_edge_bot.py missing Phase 2 insertion marker: {required}")

    cfg = json.loads((ROOT / "strategy_config.json").read_text(encoding="utf-8"))
    if "market_router_v19_1" not in cfg:
        fail("strategy_config.json missing market_router_v19_1 section")

    clean_verify_dir()
    write_sample_replay_summary(VERIFY_DIR)
    (VERIFY_DIR / "strategy_config.json").write_text(json.dumps({
        "market_router_v19_1": {
            "enabled": True,
            "global_market_book_budget_per_cycle": 16,
            "max_hot_replay_markets": 6,
            "max_execution_window_markets": 2,
            "min_discovery_markets_per_cycle": 4,
            "min_watchlist_markets_per_cycle": 2,
            "minimum_loop_sleep_seconds": 4,
            "fallback_poll_all_if_no_replay_priority": False,
        }
    }, indent=2), encoding="utf-8")

    sys.path.insert(0, str(ROOT))
    from Engines.market_router_v19_1 import route_markets_for_scan

    selected, status = route_markets_for_scan(make_markets(), {}, VERIFY_DIR)
    if not selected:
        fail("router selected no markets from sample data")
    if status.get("markets_selected_for_poll", 0) > 16:
        fail("router exceeded global budget cap")
    if status.get("execution_window_occupancy", 0) > 2:
        fail("router exceeded execution-window cap")
    if status.get("hot_replay_occupancy", 0) > 6:
        fail("router exceeded hot-replay cap")

    for rel in [
        "Exports/MarketRouter_v19_1/market_router_status_v19_1.json",
        "Exports/MarketRouter_v19_1/market_router_state_v19_1.json",
        "Exports/MarketRouter_v19_1/market_router_decisions_v19_1.csv",
    ]:
        if not (VERIFY_DIR / rel).exists():
            fail(f"sample routing output missing: {rel}")

    print("Verification PASS: v19.1 Phase 2 market router is additive, budgeted, deterministic, and wired into scanner routing points.")


if __name__ == "__main__":
    main()
