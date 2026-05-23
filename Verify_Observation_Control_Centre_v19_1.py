from pathlib import Path
import py_compile
import sys

ROOT = Path(".")
REQUIRED = [
    "Engines/observation_control_centre_v19_1.py",
    "Dashboards/observation_control_dashboard_v19_1.py",
    "run_observation_control_centre_v19_1.py",
    "Launch_Observation_Control_Centre_v19_1.bat",
    "Docs/README_OBSERVATION_CONTROL_CENTRE_v19_1.md",
]

PY_FILES = [
    "Engines/observation_control_centre_v19_1.py",
    "Dashboards/observation_control_dashboard_v19_1.py",
    "run_observation_control_centre_v19_1.py",
]

SAFETY_MARKERS = [
    "ObservationControlCentre_v19_1",
    "calls_betfair_api",
    "places_orders",
    "modifies_scanner",
    "modifies_cadence",
    "modifies_strategy_config",
    "modifies_db_schema",
]

FORBIDDEN_CODE_MARKERS = [
    "betfairlightweight",
    ".place_orders",
    ".placeorders",
    "placeOrders",
    "marketplace/v1/order",
    "INSERT INTO",
    "ALTER TABLE",
    "DROP TABLE",
    "DELETE FROM",
]


def fail(msg: str) -> None:
    print(f"FAIL {msg}")
    sys.exit(1)


def main() -> None:
    ok = True

    for rel in REQUIRED:
        p = ROOT / rel
        if p.exists():
            print(f"PASS exists: {rel}")
        else:
            print(f"FAIL missing: {rel}")
            ok = False

    for rel in PY_FILES:
        try:
            py_compile.compile(str(ROOT / rel), doraise=True)
            print(f"PASS syntax: {rel}")
        except Exception as exc:
            print(f"FAIL syntax: {rel}: {exc}")
            ok = False

    engine_text = (ROOT / "Engines/observation_control_centre_v19_1.py").read_text(encoding="utf-8")
    for marker in SAFETY_MARKERS:
        if marker in engine_text:
            print(f"PASS safety marker: {marker}")
        else:
            print(f"FAIL missing safety marker: {marker}")
            ok = False

    scanned = [
        ROOT / "Engines/observation_control_centre_v19_1.py",
        ROOT / "Dashboards/observation_control_dashboard_v19_1.py",
        ROOT / "run_observation_control_centre_v19_1.py",
    ]
    for p in scanned:
        text = p.read_text(encoding="utf-8")
        for marker in FORBIDDEN_CODE_MARKERS:
            if marker in text:
                print(f"FAIL forbidden code marker {marker} in {p}")
                ok = False

    if ok:
        print("Verification PASS")
    else:
        print("Verification FAIL")
        sys.exit(1)


if __name__ == "__main__":
    main()
