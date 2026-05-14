from pathlib import Path
import importlib.util

ROOT = Path(__file__).resolve().parent

REQUIRED = {
    "Engines/project_structure_audit_v13_8.py": [
        "scan_project",
        "classify_item",
        "classify_launcher",
        "main",
    ],
}

def load_module(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not create import spec.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def verify():
    print("\nVERIFYING V13.8.1 PROJECT STRUCTURE AUDIT INSTALLATION\n")

    failures = []

    for rel, helpers in REQUIRED.items():
        path = ROOT / rel

        if not path.exists():
            print(f"[MISSING] {rel}")
            failures.append(rel)
            continue

        try:
            module = load_module(path)
            print(f"[OK] {rel}")

            for helper in helpers:
                if hasattr(module, helper):
                    print(f"    [OK] helper: {helper}")
                else:
                    print(f"    [MISSING HELPER] {helper}")
                    failures.append(f"{rel}:{helper}")

        except Exception as e:
            print(f"[IMPORT FAIL] {rel}")
            print(f"    {e}")
            failures.append(rel)

    launchers = [
        ROOT / "Launchers" / "maintenance" / "run_project_structure_audit_v13_8.bat",
        ROOT / "Launchers" / "maintenance" / "apply_safe_structure_moves_v13_8.bat",
    ]

    for launcher in launchers:
        rel = str(launcher.relative_to(ROOT))
        if launcher.exists():
            print(f"[OK] {rel}")
        else:
            print(f"[MISSING] {rel}")
            failures.append(rel)

    if failures:
        print("\nV13.8.1 VERIFICATION FAILED\n")
        for failure in failures:
            print(f" - {failure}")
        raise SystemExit(1)

    print("\nV13.8.1 VERIFIED SUCCESSFULLY\n")

if __name__ == "__main__":
    verify()
