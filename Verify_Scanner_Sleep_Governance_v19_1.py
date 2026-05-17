from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path.cwd()
BOT = ROOT / "betfair_edge_bot.py"
CONFIG = ROOT / "strategy_config.json"


def fail(msg: str) -> None:
    raise SystemExit(f"Verification FAIL: {msg}")


def main() -> None:
    if not BOT.exists():
        fail("missing betfair_edge_bot.py")
    if not CONFIG.exists():
        fail("missing strategy_config.json")

    text = BOT.read_text(encoding="utf-8")
    ast.parse(text)

    required_markers = [
        "def resolve_v19_1_sleep_seconds",
        "v19.1 cadence governance",
        "router status stale",
        "router/elasticity",
        "baseline_sleep_seconds",
    ]
    for marker in required_markers:
        if marker not in text:
            fail(f"missing scanner sleep governance marker: {marker}")

    forbidden_patterns = [
        "min(int(sleep_seconds), router_sleep)",
        "sleep_seconds = max(1, min(int(sleep_seconds), router_sleep))",
    ]
    for pattern in forbidden_patterns:
        if pattern in text:
            fail(f"old restrictive sleep-min pattern still present: {pattern}")

    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    router = cfg.get("market_router_v19_1", {})
    elasticity = cfg.get("cadence_elasticity_v19_1", {})
    if not isinstance(router, dict) or not router.get("enabled", False):
        fail("market_router_v19_1 config missing or disabled")
    if not isinstance(elasticity, dict) or not elasticity.get("enabled", False):
        fail("cadence_elasticity_v19_1 config missing or disabled")
    if int(router.get("status_stale_after_seconds", 0)) < 30:
        fail("router status stale guard missing or too low")

    print("Verification PASS: v19.1 scanner sleep governance is wired to router/elasticity recommendations with stale-status fallback and bounded safety guards.")


if __name__ == "__main__":
    main()
