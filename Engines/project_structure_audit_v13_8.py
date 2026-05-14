from pathlib import Path
from datetime import datetime, timezone
import argparse
import csv
import shutil

ROOT = Path(__file__).resolve().parent.parent

AUDIT_OUTPUT = ROOT / "project_structure_audit_v13_8.csv"
MOVE_PLAN_OUTPUT = ROOT / "project_structure_move_plan_v13_8.csv"
LOG_OUTPUT = ROOT / "project_structure_apply_log_v13_8.csv"

IGNORE_DIRS = {
    ".venv",
    "__pycache__",
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".streamlit",
}

RECOGNISED_FOLDERS = {
    "Engines",
    "Dashboards",
    "Exports",
    "Reports",
    "Archive",
    "Backups",
    "research_runs",
    "utils",
    "Launchers",
}

NEVER_MOVE_FILES = {
    "betfair_edge_bot.py",
    "dashboard.py",
    "betfair_trading_lab.db",
    "betfair_trading_lab.db-wal",
    "betfair_trading_lab.db-shm",
    "requirements.txt",
    ".env",
    "schema_safe.py",
    "verify_v13_6.py",
    "verify_v13_8.py",
}

# Useful root launchers remain in root until the user chooses a new launcher workflow.
ROOT_KEEP_LAUNCHERS = {
    "start_platform.bat",
    "start_scanner.bat",
    "start_research_command_centre_8506.bat",
}

SOURCE_ROOT_FILES = {
    "repair_database_schema.py",
    "v12_3_path_runner.py",
    "v12_4_legacy_retirement_check.py",
}

PATCH_EXTENSIONS = {".zip"}
REPORT_EXTENSIONS = {".txt", ".md"}
EXPORT_EXTENSIONS = {".csv", ".json"}

EXPORT_KEYWORDS = {
    "summary", "detail", "recommendation", "recommendations",
    "diagnostic", "diagnostics", "scorecard", "replay", "lifecycle",
    "behaviour", "behavior", "candidate", "quality", "regional",
    "scanner", "session", "adaptive", "dynamic", "temporal",
    "research", "strategy", "validation", "stability", "response",
    "risk", "shock", "false_positive", "opportunities",
}

SAFE_ARCHIVE_FILENAMES = {
    "betfair_v13_8_project_structure_audit_patch.zip",
    "README_v13_8_PROJECT_STRUCTURE_AUDIT.txt",
    "V13_3_SCANNER_INTEGRATION_NOTE.txt",
}

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def is_ignored_path(path: Path):
    try:
        parts = set(path.relative_to(ROOT).parts)
    except ValueError:
        return False
    return bool(parts & IGNORE_DIRS)

def classify_launcher(name_lower):
    if "scanner" in name_lower:
        return "launcher_scanner", "review", "", "Scanner launcher. Keep in root until workflow is deliberately changed."

    if "command_centre" in name_lower or "command_center" in name_lower:
        return "launcher_dashboard_keep", "review", "", "Primary command-centre launcher. Keep in root for easy access."

    if "dashboard" in name_lower:
        return "launcher_dashboard", "review", "", "Dashboard launcher. Review before moving."

    if "session" in name_lower or "paper" in name_lower:
        return "launcher_session", "review", "", "Session/paper launcher. Review before moving."

    if name_lower.startswith("run_") or "research" in name_lower or "analysis" in name_lower:
        return "launcher_research", "review", "", "Research launcher. Review before moving."

    return "launcher_legacy_review", "review", "", "Batch launcher. Review before moving."

def classify_item(path: Path):
    name = path.name
    lower = name.lower()
    suffix = path.suffix.lower()

    if is_ignored_path(path):
        return "ignored_runtime", "keep", "", "Generated/runtime path. Ignore."

    if path.parent != ROOT:
        return "inside_existing_folder", "keep", "", "Already inside a project folder."

    if path.is_dir():
        if name in RECOGNISED_FOLDERS:
            return "root_folder_keep", "keep", "", "Recognised project folder."
        if lower.startswith("betfair_v"):
            return "archive_patch_extract", "move_after_review", "Archive/patch_extracts", "Extracted patch folder."
        return "folder_review", "review", "", "Unknown root folder. Review manually."

    if name in NEVER_MOVE_FILES:
        return "root_keep", "keep", "", "Core root file."

    if name in ROOT_KEEP_LAUNCHERS:
        return "root_launcher_keep", "keep", "", "Useful root launcher retained for workflow compatibility."

    if name in SOURCE_ROOT_FILES:
        return "root_keep_source", "keep", "", "Root source/maintenance file."

    if lower.startswith("verify_") and suffix == ".py":
        return "verifier_review", "review", "", "Historical verifier. Archive only after replacement policy decision."

    if suffix == ".bat":
        return classify_launcher(lower)

    if name in SAFE_ARCHIVE_FILENAMES:
        if suffix == ".zip":
            return "archive_patch_zip", "move_after_review", "Archive/patches", "Known patch zip safe to archive."
        return "archive_readme_note", "move_after_review", "Archive/readmes", "Known install/readme/note safe to archive."

    if suffix in PATCH_EXTENSIONS:
        return "archive_patch_zip_review", "review", "", "Patch zip. Review before archiving."

    if suffix in REPORT_EXTENSIONS:
        if lower.startswith("readme") or "note" in lower or "install" in lower:
            return "readme_note_review", "review", "", "Readme/note. Review before archiving."
        return "report_candidate", "review_first", "Reports", "Human-readable report candidate."

    if suffix in EXPORT_EXTENSIONS:
        if any(k in lower for k in EXPORT_KEYWORDS):
            return "export_candidate", "review_first", "Exports/_review_before_move", "Generated output in root. Review paths before moving."
        return "data_candidate", "review_first", "Exports/_review_before_move", "Data file in root. Review before moving."

    if suffix == ".py":
        return "root_python_review", "review", "", "Python file in root. Review whether it belongs in Engines/utils/root."

    return "unknown", "review", "", "Unclassified item. Review manually."

def write_csv(path, rows):
    if rows:
        fieldnames = list(rows[0].keys())
    else:
        fieldnames = ["generated_utc", "message"]
        rows = [{"generated_utc": utc_now(), "message": "No rows."}]

    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

def scan_project():
    audit_rows = []
    move_rows = []

    for path in sorted(ROOT.iterdir(), key=lambda p: p.name.lower()):
        category, action, target_folder, reason = classify_item(path)

        try:
            size_bytes = path.stat().st_size if path.is_file() else ""
        except Exception:
            size_bytes = ""

        audit_rows.append({
            "generated_utc": utc_now(),
            "relative_path": str(path.relative_to(ROOT)),
            "item_type": "folder" if path.is_dir() else "file",
            "suffix": path.suffix.lower() if path.is_file() else "",
            "size_bytes": size_bytes,
            "category": category,
            "recommended_action": action,
            "target_folder": target_folder,
            "reason": reason,
        })

        if target_folder:
            safe_to_apply = "YES" if category in {
                "archive_patch_zip",
                "archive_readme_note",
                "archive_patch_extract",
            } else "REVIEW_FIRST"

            move_rows.append({
                "generated_utc": utc_now(),
                "source": str(path.relative_to(ROOT)),
                "target_folder": target_folder,
                "target": str(Path(target_folder) / path.name),
                "safe_to_apply": safe_to_apply,
                "category": category,
                "reason": reason,
            })

    return audit_rows, move_rows

def apply_moves(move_rows, include_review_first=False):
    log_rows = []

    for row in move_rows:
        source = ROOT / row["source"]
        target = ROOT / row["target"]

        if not source.exists():
            log_rows.append({
                "generated_utc": utc_now(),
                "source": row["source"],
                "target": row["target"],
                "status": "SKIPPED",
                "detail": "Source missing.",
            })
            continue

        if row["safe_to_apply"] != "YES" and not include_review_first:
            log_rows.append({
                "generated_utc": utc_now(),
                "source": row["source"],
                "target": row["target"],
                "status": "SKIPPED",
                "detail": "Review-first item not moved.",
            })
            continue

        try:
            target.parent.mkdir(parents=True, exist_ok=True)

            if target.exists():
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                target = target.with_name(f"{target.stem}_{stamp}{target.suffix}")

            shutil.move(str(source), str(target))

            log_rows.append({
                "generated_utc": utc_now(),
                "source": row["source"],
                "target": str(target.relative_to(ROOT)),
                "status": "MOVED",
                "detail": "Moved safely.",
            })

        except Exception as e:
            log_rows.append({
                "generated_utc": utc_now(),
                "source": row["source"],
                "target": row["target"],
                "status": "ERROR",
                "detail": str(e),
            })

    write_csv(LOG_OUTPUT, log_rows)
    return log_rows

def main():
    parser = argparse.ArgumentParser(description="v13.8.1 Project Structure Audit + Launcher Classification Fix")
    parser.add_argument("--apply-safe", action="store_true", help="Move only vetted safe archive candidates.")
    parser.add_argument("--include-review-first", action="store_true", help="Also move review-first items. Not recommended.")
    args = parser.parse_args()

    audit_rows, move_rows = scan_project()

    write_csv(AUDIT_OUTPUT, audit_rows)
    write_csv(MOVE_PLAN_OUTPUT, move_rows)

    print("\nV13.8.1 PROJECT STRUCTURE AUDIT COMPLETE\n")
    print(f"Written: {AUDIT_OUTPUT}")
    print(f"Written: {MOVE_PLAN_OUTPUT}")
    print(f"Move candidates: {len(move_rows)}")

    safe_count = sum(1 for row in move_rows if row["safe_to_apply"] == "YES")
    review_count = sum(1 for row in move_rows if row["safe_to_apply"] != "YES")
    print(f"Safe-to-apply candidates: {safe_count}")
    print(f"Review-first candidates: {review_count}")

    if args.apply_safe:
        print("\nAPPLYING SAFE MOVES ONLY\n")
        log_rows = apply_moves(move_rows, include_review_first=args.include_review_first)
        print(f"Moved: {sum(1 for r in log_rows if r['status'] == 'MOVED')}")
        print(f"Skipped: {sum(1 for r in log_rows if r['status'] == 'SKIPPED')}")
        print(f"Errors: {sum(1 for r in log_rows if r['status'] == 'ERROR')}")
        print(f"Written: {LOG_OUTPUT}")
    else:
        print("\nDry-run only. No files were moved.")
        print("Review project_structure_move_plan_v13_8.csv before applying anything.")

if __name__ == "__main__":
    main()
