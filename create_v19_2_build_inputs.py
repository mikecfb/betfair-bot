import shutil
import zipfile
from pathlib import Path

ROOT = Path(r"C:\Users\mikec\betfair-bot")
DESKTOP = Path.home() / "Desktop"

EXPORT_FOLDER = DESKTOP / "V19_2_BUILD_INPUTS"
ZIP_FILE = DESKTOP / "V19_2_BUILD_INPUTS.zip"

INCLUDE = [
    "Exports/LiveShadowPaperTrader_v19_1",
    "Exports/SelectivityGovernanceRefinement_v19_1",
    "Exports/AUSRegionComparativeIntelligence_v19_1",
    "Exports/LongitudinalDataGovernance_v19_1",
    "Exports/ObservationControlCentre_v19_1",
    "Exports/ResearchReportRefreshOrchestrator_v19_1",
    "Exports/CandidateSurvivability_v19_1",
    "Exports/PortfolioIntelligenceCentre_v19_1",

    "Engines",
    "Dashboards",

    "run_live_shadow_paper_trader_v19_1.py",
    "run_selectivity_governance_refinement_v19_1.py",
    "run_aus_region_comparative_intelligence_v19_1.py",
    "run_observation_control_centre_v19_1.py",
    "run_longitudinal_data_governance_v19_1.py",

    "strategy_config.json",
    "platform_port_map.json",
    "FULL_PROJECT_TREE.txt",
    "FULL_PROJECT_FILE_INVENTORY.csv",
    "project_tree.txt"
]

EXCLUDE_DIRS = {".venv", ".git", "__pycache__", "node_modules", ".pytest_cache"}
EXCLUDE_EXTENSIONS = {".db", ".sqlite", ".log", ".tmp", ".key", ".crt", ".pem"}

def should_skip(path: Path):
    return path.suffix.lower() in EXCLUDE_EXTENSIONS or any(part in EXCLUDE_DIRS for part in path.parts)

def copy_item(src: Path):
    if not src.exists():
        print(f"[MISSING] {src.relative_to(ROOT)}")
        return

    if src.is_file():
        if should_skip(src):
            return
        dst = EXPORT_FOLDER / src.relative_to(ROOT)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        print(f"[FILE] {src.relative_to(ROOT)}")
        return

    for item in src.rglob("*"):
        if item.is_file() and not should_skip(item):
            dst = EXPORT_FOLDER / item.relative_to(ROOT)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, dst)
            print(f"[COPY] {item.relative_to(ROOT)}")

if EXPORT_FOLDER.exists():
    shutil.rmtree(EXPORT_FOLDER)
if ZIP_FILE.exists():
    ZIP_FILE.unlink()

EXPORT_FOLDER.mkdir(parents=True)

for rel in INCLUDE:
    copy_item(ROOT / rel)

with zipfile.ZipFile(ZIP_FILE, "w", zipfile.ZIP_DEFLATED) as zipf:
    for file in EXPORT_FOLDER.rglob("*"):
        if file.is_file():
            zipf.write(file, file.relative_to(EXPORT_FOLDER))

print()
print("===================================")
print("V19.2 BUILD INPUT EXPORT COMPLETE")
print(f"Folder: {EXPORT_FOLDER}")
print(f"Zip:    {ZIP_FILE}")
print("===================================")
