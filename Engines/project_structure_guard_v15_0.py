from __future__ import annotations

import argparse
import csv
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
REPORTS = ROOT / "Reports" / "Structure"
PATCHES = ROOT / "Patches"
BACKUPS = ROOT / "Backups"
LOGS = ROOT / "Logs"
DOCS = ROOT / "Docs"
DATA = ROOT / "Data"
UTILS = ROOT / "Utils"

REQUIRED_DIRS = [
    "Core", "Dashboards", "Engines", "Launchers", "Exports", "Reports", "Reports/Structure",
    "Backups", "Archive", "Utils", "Utils/Verification", "Patches", "Logs", "Docs", "Data",
    "Data/Snapshots", "Data/Replays", "Data/Regional", "Data/PaperTrading", "Staging", "Staging/NewFiles",
]

ROOT_ALLOWLIST = {
    ".env", "requirements.txt", "betfair_edge_bot.py", "betfair_trading_lab.db", "paper_trading_session.json",
    "README.md", "ROOT_STRUCTURE_POLICY_v15_0.md", "project_structure_policy_v15_0.json",
}

SAFE_MOVE_RULES = [
    (lambda p: p.suffix.lower() == ".zip", PATCHES, "Patch/archive zip moved to Patches."),
    (lambda p: p.name.endswith(".py.pre_v14_9_1_repair") or ".pre_" in p.name or ".backup" in p.name, BACKUPS, "Backup/pre-repair file moved to Backups."),
]


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_dirs() -> None:
    for d in REQUIRED_DIRS:
        (ROOT / d).mkdir(parents=True, exist_ok=True)
        keep = ROOT / d / ".keep"
        if not keep.exists():
            keep.write_text("kept by v15.0 structure guard\n", encoding="utf-8")


def classify(path: Path) -> Dict[str, str]:
    rel = path.relative_to(ROOT).as_posix()
    if path.is_dir():
        status = "OK_DIRECTORY" if rel in REQUIRED_DIRS or rel.split("/")[0] in {"Archive", "Backups", "Dashboards", "Engines", "Exports", "Reports", "Utils", "Patches", "Logs", "Docs", "Data", "Launchers", "Staging", "Core"} else "REVIEW_DIRECTORY"
        return {"relative_path": rel, "item_type": "directory", "status": status, "recommended_action": "KEEP", "target_folder": "", "reason": "Directory classification."}

    if path.name in ROOT_ALLOWLIST:
        return {"relative_path": rel, "item_type": "file", "status": "OK_ROOT_ALLOWED", "recommended_action": "KEEP", "target_folder": "", "reason": "Allowed operational root file."}

    if path.name.startswith(("Launch_", "Run_", "Apply_", "Verify_", "start_", "launch_", "verify_")) and path.suffix.lower() in {".bat", ".py"}:
        return {"relative_path": rel, "item_type": "file", "status": "ROOT_COMPATIBILITY_FILE", "recommended_action": "KEEP_FOR_NOW", "target_folder": "Launchers or Utils/Verification", "reason": "Launcher/verifier kept at root for backward compatibility."}

    for predicate, target, reason in SAFE_MOVE_RULES:
        if predicate(path):
            return {"relative_path": rel, "item_type": "file", "status": "SAFE_TO_MOVE", "recommended_action": "MOVE", "target_folder": target.relative_to(ROOT).as_posix(), "reason": reason}

    if path.suffix.lower() in {".csv", ".json", ".md", ".txt", ".log"}:
        return {"relative_path": rel, "item_type": "file", "status": "GENERATED_OR_DOC_IN_ROOT", "recommended_action": "REVIEW_BEFORE_MOVE", "target_folder": "Exports/Reports/Data depending on producer", "reason": "May be used by dashboards. Do not move automatically yet."}

    return {"relative_path": rel, "item_type": "file", "status": "UNCLASSIFIED_ROOT_FILE", "recommended_action": "REVIEW", "target_folder": "Staging/NewFiles", "reason": "Unknown root item. Review manually before moving."}


def scan_root() -> List[Dict[str, str]]:
    rows = []
    for p in sorted(ROOT.iterdir(), key=lambda x: x.name.lower()):
        if p.name in {".venv", "__pycache__"}:
            continue
        row = classify(p)
        row["generated_utc"] = now()
        row["size_bytes"] = str(p.stat().st_size if p.is_file() else 0)
        rows.append(row)
    return rows


def write_csv(rows: List[Dict[str, str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["generated_utc", "relative_path", "item_type", "status", "recommended_action", "target_folder", "size_bytes", "reason"]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: r.get(k, "") for k in fields})


def safe_tidy(rows: List[Dict[str, str]]) -> List[Dict[str, str]]:
    moved = []
    for r in rows:
        if r["recommended_action"] != "MOVE":
            continue
        src = ROOT / r["relative_path"]
        dst_dir = ROOT / r["target_folder"]
        if not src.exists() or not src.is_file():
            continue
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / src.name
        if dst.exists():
            stem, suffix = src.stem, src.suffix
            dst = dst_dir / f"{stem}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}{suffix}"
        shutil.move(str(src), str(dst))
        moved.append({"from": str(src), "to": str(dst), "reason": r["reason"]})
    return moved


def write_policy_files() -> None:
    policy = {
        "version": "v15.0",
        "purpose": "Protect Betfair research platform structure without breaking backward compatibility.",
        "root_rule": "Only operational entry points and compatibility launchers should live in root.",
        "new_file_rule": "New engines go to Engines, dashboards to Dashboards, launchers to Launchers/root compatibility, reports to Reports, outputs to Exports/Data, patches to Patches, logs to Logs.",
        "safe_tidy_rule": "Only low-risk patch zip and backup files are moved automatically. CSV/JSON/MD outputs are not moved until producers are path-aware.",
        "required_dirs": REQUIRED_DIRS,
    }
    (ROOT / "project_structure_policy_v15_0.json").write_text(json.dumps(policy, indent=2), encoding="utf-8")
    (ROOT / "ROOT_STRUCTURE_POLICY_v15_0.md").write_text(
        "# Root Structure Policy v15.0\n\n"
        "This project is now protected by a structure guard.\n\n"
        "## Root folder rule\n"
        "Keep root for core entry points and backward-compatible launchers only.\n\n"
        "## Where new files should go\n"
        "- Engines: Python processing/research modules\n"
        "- Dashboards: Streamlit dashboards\n"
        "- Exports/Data: generated CSV/JSON outputs\n"
        "- Reports: markdown/text reports\n"
        "- Patches: downloadable or historical patch zip files\n"
        "- Backups: backups and repair copies\n"
        "- Logs: runtime logs\n"
        "- Utils/Verification: verification and maintenance tools\n\n"
        "## Safety rule\n"
        "Do not manually move operational CSV/JSON outputs yet. Some dashboards still read legacy root paths. The guard creates plans first.\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply-safe-tidy", action="store_true", help="Move only low-risk files such as patch zips and backups.")
    args = parser.parse_args()

    ensure_dirs()
    write_policy_files()
    rows = scan_root()
    audit_path = REPORTS / "project_structure_audit_v15_0.csv"
    write_csv(rows, audit_path)
    moved = safe_tidy(rows) if args.apply_safe_tidy else []
    status = {
        "generated_utc": now(),
        "root": str(ROOT),
        "audit_csv": str(audit_path),
        "safe_tidy_applied": bool(args.apply_safe_tidy),
        "moved_count": len(moved),
        "moved": moved,
        "finding": "Structure guard installed. High-risk files are reported, not moved.",
    }
    status_path = REPORTS / "project_structure_status_v15_0.json"
    status_path.write_text(json.dumps(status, indent=2), encoding="utf-8")
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
