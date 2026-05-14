from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
SCANNER = ROOT / "betfair_edge_bot.py"
ENGINE = ROOT / "Engines" / "api_compliance_impact_analysis_v14_7.py"
VERIFY = ROOT / "Verify_v14_7.py"


def backup(path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    dst = path.with_name(f"{path.name}.pre_v14_7_1_repair_{stamp}")
    shutil.copy2(path, dst)
    return dst


def repair_scanner() -> bool:
    if not SCANNER.exists():
        print(f"WARN: {SCANNER.name} not found in this folder.")
        return False
    text = SCANNER.read_text(encoding="utf-8")
    original = text
    backup(SCANNER)

    # v14.7 original patch accidentally left a trailing quote after the __main__ guard.
    text = text.replace('if __name__ == "__main__":\"', 'if __name__ == "__main__":')
    text = text.replace("if __name__ == '__main__':\"", "if __name__ == '__main__':")
    text = text.replace('if __name__ == "__main__":"', 'if __name__ == "__main__":')

    # If the marker was duplicated by a previous partial patch, collapse adjacent duplicates safely.
    text = re.sub(r'(if __name__ == ["\']__main__["\']:\s*\n\s*main\(\)\s*\n\s*){2,}', 'if __name__ == "__main__":\n    main()\n', text)

    SCANNER.write_text(text, encoding="utf-8")
    if text != original:
        print("OK repaired betfair_edge_bot.py v14.7 __main__ syntax issue.")
        return True
    print("OK scanner did not need the v14.7.1 syntax repair.")
    return False


def patch_impact_engine() -> bool:
    if not ENGINE.exists():
        print(f"WARN: {ENGINE} not found.")
        return False
    text = ENGINE.read_text(encoding="utf-8")
    original = text
    backup(ENGINE)

    helper = '''\n\ndef _plain_table(df):\n    """Dependency-free table formatter for verifier reports.\n\n    Avoid pandas.to_markdown(), which requires optional 'tabulate'.\n    Verification scripts should not fail because of a cosmetic report formatter.\n    """\n    if df is None or df.empty:\n        return "No summary rows produced."\n    cols = list(df.columns)\n    rows = [cols] + df.astype(str).values.tolist()\n    widths = [max(len(str(row[i])) for row in rows) for i in range(len(cols))]\n    lines = []\n    lines.append(" | ".join(str(cols[i]).ljust(widths[i]) for i in range(len(cols))))\n    lines.append("-+-".join("-" * widths[i] for i in range(len(cols))))\n    for row in rows[1:]:\n        lines.append(" | ".join(str(row[i]).ljust(widths[i]) for i in range(len(cols))))\n    return "\\n".join(lines)\n'''

    if "def _plain_table" not in text:
        # Insert before run_analysis if present, otherwise after imports is still safe.
        marker = "def run_analysis"
        if marker in text:
            text = text.replace(marker, helper + "\n" + marker, 1)
        else:
            text += helper

    text = text.replace('summary.to_markdown(index=False) if not summary.empty else "No summary rows produced."', '_plain_table(summary)')

    ENGINE.write_text(text, encoding="utf-8")
    if text != original:
        print("OK removed optional tabulate dependency from compliance impact report.")
        return True
    print("OK impact engine did not need formatter repair.")
    return False


def patch_verify() -> bool:
    if not VERIFY.exists():
        print(f"WARN: {VERIFY.name} not found.")
        return False
    text = VERIFY.read_text(encoding="utf-8")
    original = text
    backup(VERIFY)

    # Make the verifier explicitly check scanner syntax after repair so this issue is caught early.
    old = '    scanner = ROOT / "betfair_edge_bot.py"\n    if scanner.exists():\n        scanner_has_compliant_call(scanner)\n'
    new = '    scanner = ROOT / "betfair_edge_bot.py"\n    if scanner.exists():\n        check_file(scanner)\n        scanner_has_compliant_call(scanner)\n'
    if old in text and 'check_file(scanner)' not in text:
        text = text.replace(old, new, 1)

    VERIFY.write_text(text, encoding="utf-8")
    if text != original:
        print("OK strengthened Verify_v14_7.py scanner syntax check.")
        return True
    print("OK verifier did not need repair.")
    return False


def main() -> None:
    print("Applying v14.7.1 repair patch...")
    repair_scanner()
    patch_impact_engine()
    patch_verify()
    print("v14.7.1 repair complete. Now run Verify_v14_7.bat again.")


if __name__ == "__main__":
    main()
