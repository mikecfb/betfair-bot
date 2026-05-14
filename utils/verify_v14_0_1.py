from pathlib import Path

ROOT = Path(__file__).resolve().parent

checks = [
    ROOT / "Launchers" / "platform" / "start_betfair_research_platform.bat",
    ROOT / "Launchers" / "platform" / "stop_betfair_research_platform.bat",
    ROOT / "start_betfair_research_platform.bat",
    ROOT / "stop_betfair_research_platform.bat",
]

print("\nVERIFYING V14.0.1 LAUNCHER DUPLICATE-TAB FIX\n")

failures = []

for path in checks:
    rel = path.relative_to(ROOT)
    if path.exists():
        print(f"[OK] {rel}")
    else:
        print(f"[MISSING] {rel}")
        failures.append(str(rel))

start_file = ROOT / "Launchers" / "platform" / "start_betfair_research_platform.bat"
text = start_file.read_text(encoding="utf-8", errors="ignore") if start_file.exists() else ""

for port in ["8501", "8507", "8519"]:
    marker = f"--server.port {port} --server.headless true"
    if marker in text:
        print(f"[OK] headless Streamlit port {port}")
    else:
        print(f"[MISSING] headless Streamlit port {port}")
        failures.append(marker)

if failures:
    print("\nV14.0.1 VERIFICATION FAILED\n")
    raise SystemExit(1)

print("\nV14.0.1 VERIFIED SUCCESSFULLY\n")
