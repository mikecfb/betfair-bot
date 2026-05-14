from pathlib import Path
import importlib.util


ROOT = Path(__file__).resolve().parent

REQUIRED_MODULES = {
    "schema_safe.py": {
        "path": ROOT / "schema_safe.py",
        "helpers": ["safe_read_csv", "ensure_columns", "safe_numeric", "safe_datetime"],
    },
    "Engines\\session_integrity_audit_v13_6.py": {
        "path": ROOT / "Engines" / "session_integrity_audit_v13_6.py",
        "helpers": ["run_audit"],
    },
    "Engines\\behavioural_response_review_v13_6.py": {
        "path": ROOT / "Engines" / "behavioural_response_review_v13_6.py",
        "helpers": ["run_review"],
    },
    "Engines\\research_registry.py": {
        "path": ROOT / "Engines" / "research_registry.py",
        "helpers": ["ENGINE_REGISTRY", "OUTPUT_REGISTRY"],
    },
    "Engines\\research_status_engine.py": {
        "path": ROOT / "Engines" / "research_status_engine.py",
        "helpers": ["run_status_check"],
    },
}

REQUIRED_FILES_ONLY = [
    ROOT / "Engines" / "research_orchestrator.py",
    ROOT / "Dashboards" / "research_command_centre.py",
]


def load_module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not create import spec.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify():
    print("\nVERIFYING V13.6.2 INSTALLATION\n")

    failures = []

    for label, info in REQUIRED_MODULES.items():
        path = info["path"]

        if not path.exists():
            print(f"[MISSING] {label}")
            failures.append(label)
            continue

        try:
            module = load_module(path)
            print(f"[OK] {label}")

            for helper in info["helpers"]:
                if hasattr(module, helper):
                    print(f"    [OK] helper: {helper}")
                else:
                    print(f"    [MISSING HELPER] {helper}")
                    failures.append(f"{label}:{helper}")

        except Exception as e:
            print(f"[IMPORT FAIL] {label}")
            print(f"    {e}")
            failures.append(label)

    for path in REQUIRED_FILES_ONLY:
        label = str(path.relative_to(ROOT))
        if path.exists():
            print(f"[OK] {label}")
        else:
            print(f"[MISSING] {label}")
            failures.append(label)

    if failures:
        print("\nV13.6.2 VERIFICATION FAILED\n")
        for failure in failures:
            print(f" - {failure}")
        raise SystemExit(1)

    print("\nV13.6.2 VERIFIED SUCCESSFULLY\n")


if __name__ == "__main__":
    verify()
