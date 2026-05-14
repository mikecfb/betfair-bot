from pathlib import Path
import json
import importlib.util

ROOT = Path(__file__).resolve().parent

REQUIRED_FILES = [
    "platform_port_map.json",
    "Engines/platform_startup_check.py",
    "Launchers/platform/start_betfair_research_platform.bat",
    "Launchers/platform/stop_betfair_research_platform.bat",
]

print("\nVERIFYING V14.0 PLATFORM LAUNCHER INSTALLATION\n")

failures = []

for rel in REQUIRED_FILES:
    path = ROOT / rel
    if path.exists():
        print(f"[OK] {rel}")
    else:
        print(f"[MISSING] {rel}")
        failures.append(rel)

port_map = ROOT / "platform_port_map.json"
if port_map.exists():
    try:
        data = json.loads(port_map.read_text(encoding="utf-8"))
        print("[OK] platform_port_map.json valid JSON")
        for key, item in data.get("ports", {}).items():
            if "port" in item and "file" in item:
                print(f"    [OK] {key}: {item['file']} -> {item['port']}")
            else:
                print(f"    [BAD] {key} missing file/port")
                failures.append(f"port_map:{key}")
    except Exception as e:
        print(f"[BAD JSON] platform_port_map.json: {e}")
        failures.append("platform_port_map.json")

startup = ROOT / "Engines" / "platform_startup_check.py"
if startup.exists():
    try:
        spec = importlib.util.spec_from_file_location("platform_startup_check", startup)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if hasattr(mod, "main") and hasattr(mod, "port_is_open"):
            print("[OK] platform_startup_check helpers")
        else:
            print("[MISSING HELPER] platform_startup_check")
            failures.append("platform_startup_check helpers")
    except Exception as e:
        print(f"[IMPORT FAIL] platform_startup_check.py: {e}")
        failures.append("platform_startup_check.py")

if failures:
    print("\nV14.0 VERIFICATION FAILED\n")
    for failure in failures:
        print(f" - {failure}")
    raise SystemExit(1)

print("\nV14.0 VERIFIED SUCCESSFULLY\n")
