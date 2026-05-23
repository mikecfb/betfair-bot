"""
Optional archive mover for Betfair architecture cleanup v19.1.

Default behaviour is dry-run. To move archive candidates, pass --apply.
This script only moves files classified as archive_candidate into Archive/ArchitectureCleanup_v19_1/...
It never deletes. It refuses protected files and refuses DB/config/export/runtime-sensitive paths.
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime
from pathlib import Path

from architecture_cleanup_manifest_v19_1 import build_manifest, write_outputs

PROTECTED_NAMES = {
    ".env",
    "strategy_config.json",
    "betfair_edge_bot.py",
    "paper_trading_session.json",
    "live_component_weights.json",
    "market_region_map.csv",
    "market_region_overrides.csv",
}
PROTECTED_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
PROTECTED_SUFFIX_NAMES = {".db-wal", ".db-shm"}
PROTECTED_TOP_LEVELS = {"Exports", "Data", "Config", ".git", ".venv"}


def is_extra_protected(relative_path: str) -> bool:
    rp = relative_path.replace("\\", "/")
    name = Path(rp).name
    first = rp.split("/", 1)[0]
    low = rp.lower()
    if name in PROTECTED_NAMES:
        return True
    if first in PROTECTED_TOP_LEVELS:
        return True
    if any(low.endswith(s) for s in PROTECTED_SUFFIXES):
        return True
    if any(low.endswith(s) for s in PROTECTED_SUFFIX_NAMES):
        return True
    if "scanner" in low and not low.lower().startswith(("apply_", "verify_", "test_results_", "readme_")):
        return True
    return False


def unique_destination(dest: Path) -> Path:
    if not dest.exists():
        return dest
    stem = dest.stem
    suffix = dest.suffix
    parent = dest.parent
    i = 1
    while True:
        candidate = parent / f"{stem}__archivecopy{i}{suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply archive cleanup. Requires --apply to move files.")
    parser.add_argument("--root", default=".", help="Project root. Default: current directory")
    parser.add_argument("--outdir", default="Exports/ArchitectureCleanup_v19_1", help="Output folder for reports")
    parser.add_argument("--apply", action="store_true", help="Actually move archive candidates. Without this, dry-run only.")
    parser.add_argument("--limit", type=int, default=0, help="Optional max files to move for cautious staged cleanup")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    manifest = build_manifest(root, include_hashes=True)
    write_outputs(manifest, root / args.outdir)
    log_lines = [
        f"Architecture Cleanup Apply Log v19.1",
        f"UTC: {datetime.utcnow().isoformat(timespec='seconds')}Z",
        f"Root: {root}",
        f"Apply mode: {args.apply}",
        "",
    ]
    moved = 0
    skipped = 0
    for r in manifest["records"]:
        if r["category"] != "archive_candidate":
            continue
        rp = r["relative_path"]
        if is_extra_protected(rp):
            skipped += 1
            log_lines.append(f"SKIP PROTECTED: {rp}")
            continue
        src = root / rp
        dest_hint = r.get("destination_hint") or f"Archive/ArchitectureCleanup_v19_1/manual/{rp}"
        dest = unique_destination(root / dest_hint)
        if not src.exists():
            skipped += 1
            log_lines.append(f"SKIP MISSING: {rp}")
            continue
        if args.limit and moved >= args.limit:
            skipped += 1
            log_lines.append(f"SKIP LIMIT: {rp}")
            continue
        if args.apply:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dest))
            moved += 1
            log_lines.append(f"MOVED: {rp} -> {dest.relative_to(root)}")
        else:
            log_lines.append(f"WOULD MOVE: {rp} -> {dest.relative_to(root)}")
    log_lines.append("")
    log_lines.append(f"Moved: {moved}")
    log_lines.append(f"Skipped: {skipped}")
    log_path = root / args.outdir / ("architecture_cleanup_apply_log_v19_1.txt" if args.apply else "architecture_cleanup_apply_DRY_RUN_v19_1.txt")
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    print("APPLY MODE" if args.apply else "DRY RUN ONLY")
    print(f"Moved: {moved}")
    print(f"Skipped: {skipped}")
    print(f"Log: {log_path}")
    if not args.apply:
        print("No files moved. Add --apply only after reviewing reports.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
