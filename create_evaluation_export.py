import shutil
import zipfile
from pathlib import Path

ROOT = Path(r"C:\Users\mikec\betfair-bot")

DESKTOP = Path.home() / "Desktop"

EXPORT_FOLDER = DESKTOP / "EVALUATION_EXPORT_v19_1"
ZIP_FILE = DESKTOP / "EVALUATION_EXPORT_v19_1.zip"

INCLUDE = [
    "Exports/LiveShadowPaperTrader_v19_1",
    "Exports/SelectivityGovernanceRefinement_v19_1",
    "Exports/AUSRegionComparativeIntelligence_v19_1",
    "Exports/LongitudinalDataGovernance_v19_1",
    "Exports/ObservationControlCentre_v19_1",
    "Exports/ResearchReportRefreshOrchestrator_v19_1",

    "Dashboards/portfolio_intelligence_centre_v19_1_data_safe.py",
    "Dashboards/longitudinal_data_governance_dashboard_v19_1.py",

    "strategy_config.json",
    "platform_port_map.json",
    "project_tree.txt"
]

EXCLUDE_EXTENSIONS = {
    ".db",
    ".sqlite",
    ".log",
    ".tmp",
    ".key",
    ".crt",
}

def should_skip(path: Path):
    return path.suffix.lower() in EXCLUDE_EXTENSIONS

def copy_item(src: Path, dst: Path):

    if src.is_file():

        if should_skip(src):
            return

        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        print(f"[FILE] {src.relative_to(ROOT)}")
        return

    for item in src.rglob("*"):

        if item.is_dir():
            continue

        if should_skip(item):
            continue

        rel = item.relative_to(ROOT)
        target = EXPORT_FOLDER / rel

        target.parent.mkdir(parents=True, exist_ok=True)

        try:
            shutil.copy2(item, target)
            print(f"[COPY] {rel}")
        except Exception as e:
            print(f"[SKIP] {rel} -> {e}")

# Clean previous exports
if EXPORT_FOLDER.exists():
    shutil.rmtree(EXPORT_FOLDER)

if ZIP_FILE.exists():
    ZIP_FILE.unlink()

EXPORT_FOLDER.mkdir(parents=True)

# Copy requested items
for relative in INCLUDE:

    source = ROOT / relative

    if not source.exists():
        print(f"[MISSING] {relative}")
        continue

    destination = EXPORT_FOLDER / relative

    copy_item(source, destination)

# Create zip
with zipfile.ZipFile(ZIP_FILE, "w", zipfile.ZIP_DEFLATED) as zipf:

    for file in EXPORT_FOLDER.rglob("*"):

        if file.is_file():
            zipf.write(file, file.relative_to(EXPORT_FOLDER))

print()
print("===================================")
print("EXPORT COMPLETE")
print(f"Folder: {EXPORT_FOLDER}")
print(f"Zip:    {ZIP_FILE}")
print("===================================")
