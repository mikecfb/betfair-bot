"""
Betfair Research Platform - Architecture Cleanup Manifest v19.1
Research-only safety tool.

This script INSPECTS the project and writes reports only.
It does not move, delete, edit, import scanner modules, open Betfair API clients,
write to the DB, or mutate strategy_config.json.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

PHASE = "v19_1_architecture_cleanup"
DEFAULT_ACTIVE_PATTERNS = [
    r"^betfair_edge_bot\.py$",
    r"^strategy_config\.json$",
    r"^requirements\.txt$",
    r"^paper_trading_session\.json$",
    r"^platform_port_map\.json$",
    r"^Launch_Portfolio_Intelligence_Centre_v19_1\.bat$",
    r"^run_portfolio_intelligence_centre_v19_1\.py$",
    r"^Verify_Portfolio_Intelligence_Centre_v19_1\.py$",
    r"^Dashboards[\\/]portfolio_intelligence_centre_v19_1\.py$",
    r"^Docs[\\/]README_PORTFOLIO_INTELLIGENCE_CENTRE_v19_1\.md$",
    r"^Exports[\\/].*",
    r"^Data[\\/].*",
    r"^Config[\\/].*",
    r"^Core[\\/].*",
    r"^Engines[\\/].*v19_1.*\.py$",
    r"^Dashboards[\\/].*v19.*\.py$",
]
UNSAFE_PATTERNS = [
    r"^\.env$",
    r"^.*\.db$",
    r"^.*\.db-wal$",
    r"^.*\.db-shm$",
    r"^.*\.sqlite$",
    r"^.*\.sqlite3$",
    r"^betfair_edge_bot\.py$",
    r"^strategy_config\.json$",
    r"^paper_trading_session\.json$",
    r"^live_component_weights\.json$",
    r"^market_region_map\.csv$",
    r"^market_region_overrides\.csv$",
    r"^Exports[\\/].*",
    r"^Data[\\/].*",
    r"^Config[\\/].*",
    r"^\.git[\\/].*",
    r"^\.venv[\\/].*",
    r"^__pycache__[\\/].*",
]
ARCHIVE_CANDIDATE_PATTERNS = [
    r"^betfair_v\d+.*\.zip$",
    r"^Apply_v\d+.*\.bat$",
    r"^apply_v\d+.*\.py$",
    r"^README_.*v1[45678].*\.(md|txt)$",
    r"^TEST_RESULTS_.*v1[45678].*\.txt$",
    r"^Verify_.*v1[45678].*\.(py|bat)$",
    r"^Run_.*v1[45678].*\.bat$",
    r"^run_.*v1[45678].*\.py$",
    r"^Start_.*v1[45678].*\.bat$",
    r"^Stop_.*v1[45678].*\.bat$",
    r"^dashboard_.*v1[45678].*\.py$",
]
DUPLICATE_HINT_PATTERNS = [
    r".*FULL_PATCH.*",
    r".*Runtime_Fix.*",
    r".*Repair.*",
    r".*Clean_Rebuild.*",
    r".*pre_.*backup.*",
]
EXCLUDE_DIRS = {".git", ".venv", "__pycache__"}

@dataclass
class FileRecord:
    relative_path: str
    size_bytes: int
    modified_utc: str
    category: str
    reason: str
    move_recommendation: str
    destination_hint: str
    sha256: str | None = None


def rel(path: Path, root: Path) -> str:
    return str(path.relative_to(root)).replace("\\", "/")


def match_any(relative_path: str, patterns: Iterable[str]) -> bool:
    normal = relative_path.replace("\\", "/")
    return any(re.match(p.replace("\\\\", "/"), normal, flags=re.IGNORECASE) for p in patterns)


def version_bucket(relative_path: str) -> str:
    m = re.search(r"v(\d+)(?:[_\.](\d+))?(?:[_\.](\d+))?", relative_path, flags=re.IGNORECASE)
    if not m:
        return "unversioned_review"
    parts = [p for p in m.groups() if p]
    return "v" + "_".join(parts)


def sha256_file(path: Path, max_mb: int = 20) -> str | None:
    try:
        if path.stat().st_size > max_mb * 1024 * 1024:
            return None
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def classify(relative_path: str) -> Tuple[str, str, str, str]:
    rp = relative_path.replace("\\", "/")
    lower = rp.lower()
    if lower.startswith("archive/"):
        return "already_archived", "Already inside Archive", "keep", ""
    if match_any(rp, UNSAFE_PATTERNS):
        return "unsafe_to_touch", "Protected runtime/data/config/secret/export path", "never_move", ""
    if match_any(rp, DEFAULT_ACTIVE_PATTERNS):
        return "active_or_current", "Matches current v19.1/runtime/export pattern", "keep", ""
    if match_any(rp, ARCHIVE_CANDIDATE_PATTERNS):
        bucket = version_bucket(rp)
        return "archive_candidate", f"Older version artefact or patch package ({bucket})", "eligible_for_archive_after_review", f"Archive/ArchitectureCleanup_v19_1/{bucket}/{rp}"
    if match_any(rp, DUPLICATE_HINT_PATTERNS):
        return "review_duplicate", "Name suggests repair/full-patch/runtime-fix duplicate", "manual_review", f"Archive/ArchitectureCleanup_v19_1/review_duplicates/{rp}"
    if lower.endswith((".zip", ".bak", ".backup")):
        return "archive_candidate", "Package/backup artefact", "eligible_for_archive_after_review", f"Archive/ArchitectureCleanup_v19_1/packages_and_backups/{rp}"
    if lower.endswith((".py", ".bat", ".md", ".txt", ".json", ".csv")):
        return "manual_review", "Recognised project artefact but not confidently active or legacy", "manual_review", ""
    return "manual_review", "Unknown artefact type", "manual_review", ""


def iter_files(root: Path) -> Iterable[Path]:
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for filename in filenames:
            yield Path(dirpath) / filename


def build_manifest(root: Path, include_hashes: bool = False) -> Dict:
    records: List[FileRecord] = []
    for p in iter_files(root):
        try:
            st = p.stat()
        except OSError:
            continue
        rp = rel(p, root)
        category, reason, move_rec, dest = classify(rp)
        rec = FileRecord(
            relative_path=rp,
            size_bytes=int(st.st_size),
            modified_utc=datetime.utcfromtimestamp(st.st_mtime).isoformat(timespec="seconds") + "Z",
            category=category,
            reason=reason,
            move_recommendation=move_rec,
            destination_hint=dest,
            sha256=sha256_file(p) if include_hashes else None,
        )
        records.append(rec)
    summary: Dict[str, int] = {}
    for r in records:
        summary[r.category] = summary.get(r.category, 0) + 1
    return {
        "phase": PHASE,
        "generated_utc": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "project_root": str(root),
        "safety_position": {
            "research_only": True,
            "deletes_files": False,
            "modifies_scanner": False,
            "modifies_cadence": False,
            "modifies_execution": False,
            "modifies_strategy_config": False,
            "modifies_db": False,
            "moves_files": False,
            "notes": "This manifest script inspects and writes reports only.",
        },
        "summary": summary,
        "records": [asdict(r) for r in records],
    }


def write_outputs(manifest: Dict, outdir: Path) -> None:
    outdir.mkdir(parents=True, exist_ok=True)
    json_path = outdir / "runtime_manifest_v19_1.json"
    csv_path = outdir / "runtime_manifest_v19_1.csv"
    report_path = outdir / "architecture_cleanup_dry_run_report_v19_1.md"
    json_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    rows = manifest["records"]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else ["relative_path"])
        writer.writeheader()
        writer.writerows(rows)
    lines = [
        "# Betfair Architecture Cleanup Dry-Run Report v19.1",
        "",
        f"Generated UTC: {manifest['generated_utc']}",
        f"Project root: `{manifest['project_root']}`",
        "",
        "## Safety Position",
        "- No files moved by this report.",
        "- No files deleted.",
        "- Scanner/cadence/execution/config/DB/export paths are protected.",
        "",
        "## Summary",
    ]
    for k, v in sorted(manifest["summary"].items()):
        lines.append(f"- {k}: {v}")
    lines += ["", "## Archive Candidates", ""]
    candidates = [r for r in rows if r["category"] == "archive_candidate"]
    if not candidates:
        lines.append("No archive candidates identified.")
    else:
        for r in candidates[:500]:
            lines.append(f"- `{r['relative_path']}` -> `{r['destination_hint']}` ({r['reason']})")
        if len(candidates) > 500:
            lines.append(f"- ... {len(candidates)-500} more candidates omitted from markdown report; see CSV.")
    lines += ["", "## Manual Review Items", ""]
    reviews = [r for r in rows if r["category"] in {"manual_review", "review_duplicate"}]
    if not reviews:
        lines.append("No manual review items identified.")
    else:
        for r in reviews[:300]:
            lines.append(f"- `{r['relative_path']}` ({r['category']}: {r['reason']})")
        if len(reviews) > 300:
            lines.append(f"- ... {len(reviews)-300} more review items omitted from markdown report; see CSV.")
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate read-only architecture cleanup manifest.")
    parser.add_argument("--root", default=".", help="Project root. Default: current directory")
    parser.add_argument("--outdir", default="Exports/ArchitectureCleanup_v19_1", help="Output folder for reports")
    parser.add_argument("--hash", action="store_true", help="Hash small files for audit trail")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    manifest = build_manifest(root, include_hashes=args.hash)
    write_outputs(manifest, root / args.outdir)
    print("Architecture cleanup manifest written.")
    print(f"Output: {root / args.outdir}")
    print(json.dumps(manifest["summary"], indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
