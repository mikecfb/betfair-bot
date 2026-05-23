from __future__ import annotations

import py_compile
import re
from pathlib import Path

REQUIRED = [
    "Engines/prospective_governed_shadow_validation_v19_2.py",
    "Dashboards/prospective_governed_shadow_dashboard_v19_2.py",
    "Dashboards/settlement_intelligence_dashboard_v19_2.py",
    "Dashboards/region_hostility_dashboard_v19_2.py",
    "run_prospective_governed_shadow_validation_v19_2.py",
    "Launch_Prospective_Governed_Shadow_Validation_v19_2.bat",
    "Launch_Prospective_Governed_Shadow_Dashboard_v19_2.bat",
    "Launch_Settlement_Intelligence_Dashboard_v19_2.bat",
    "Launch_Region_Hostility_Dashboard_v19_2.bat",
    "Docs/README_PROSPECTIVE_GOVERNED_SHADOW_VALIDATION_v19_2.md",
]

FORBIDDEN_PATTERNS = [
    r"place_orders\s*\(",
    r"placeOrder",
    r"replace_orders\s*\(",
    r"cancel_orders\s*\(",
    r"list_current_orders\s*\(",
    r"strategy_config\.json.*open\(.+w",
    r"betfair_edge_bot\.py.*open\(.+w",
]

REQUIRED_MARKERS = [
    "ProspectiveGovernedShadowValidation_v19_2",
    "SettlementIntelligence_v19_2",
    "RegionHostilityResearch_v19_2",
    "INITIAL_BOOTSTRAP_NOT_FORWARD_PROOF",
    "UNRESOLVED_CONSERVATIVE",
    "TIGHT_SPREAD_PERSISTENCE",
    "UK_IE",
]


def fail(msg: str) -> None:
    print(f"FAIL {msg}")
    raise SystemExit(1)


def main() -> None:
    for rel in REQUIRED:
        p = Path(rel)
        if not p.exists():
            fail(f"missing: {rel}")
        print(f"PASS exists: {rel}")

    for rel in [x for x in REQUIRED if x.endswith(".py")]:
        py_compile.compile(rel, doraise=True)
        print(f"PASS syntax: {rel}")

    text = "\n".join(Path(rel).read_text(encoding="utf-8", errors="ignore") for rel in REQUIRED if Path(rel).is_file())
    for pat in FORBIDDEN_PATTERNS:
        if re.search(pat, text, flags=re.IGNORECASE | re.DOTALL):
            fail(f"forbidden live/API execution pattern found: {pat}")
        print(f"PASS forbidden absent: {pat}")

    engine_text = Path("Engines/prospective_governed_shadow_validation_v19_2.py").read_text(encoding="utf-8")
    for marker in REQUIRED_MARKERS:
        if marker not in engine_text:
            fail(f"missing governance marker: {marker}")
        print(f"PASS marker: {marker}")

    if "Exports/ProspectiveGovernedShadowValidation_v19_2" not in engine_text:
        fail("prospective output isolation marker missing")
    if "Exports/SettlementIntelligence_v19_2" not in engine_text:
        fail("settlement output isolation marker missing")
    if "Exports/RegionHostilityResearch_v19_2" not in engine_text:
        fail("region output isolation marker missing")

    print("Verification PASS")


if __name__ == "__main__":
    main()
