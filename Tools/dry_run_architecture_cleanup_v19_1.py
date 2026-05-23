"""
Dry-run architecture cleanup v19.1.
Generates manifest and prints the files that would be eligible for archive.
Moves nothing. Deletes nothing. Because chaos already has enough funding.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from architecture_cleanup_manifest_v19_1 import build_manifest, write_outputs


def main() -> int:
    parser = argparse.ArgumentParser(description="Dry-run architecture cleanup. No file moves.")
    parser.add_argument("--root", default=".", help="Project root. Default: current directory")
    parser.add_argument("--outdir", default="Exports/ArchitectureCleanup_v19_1", help="Output folder for reports")
    parser.add_argument("--hash", action="store_true", help="Hash small files for audit trail")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    manifest = build_manifest(root, include_hashes=args.hash)
    write_outputs(manifest, root / args.outdir)
    candidates = [r for r in manifest["records"] if r["category"] == "archive_candidate"]
    protected = [r for r in manifest["records"] if r["category"] == "unsafe_to_touch"]
    print("DRY RUN ONLY - no files moved, no files deleted.")
    print(f"Project root: {root}")
    print(f"Reports written to: {root / args.outdir}")
    print(json.dumps(manifest["summary"], indent=2))
    print(f"Archive candidates: {len(candidates)}")
    print(f"Protected/unsafe-to-touch files: {len(protected)}")
    print("Run apply_architecture_cleanup_v19_1.py --apply only after reviewing the CSV/markdown report.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
