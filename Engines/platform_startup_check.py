from pathlib import Path
import json
import socket
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent.parent
PORT_MAP = ROOT / "platform_port_map.json"
LOG_FILE = ROOT / "platform_startup_check_v14_0.txt"


def port_is_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", int(port))) == 0


def write_log(lines):
    LOG_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    lines = []
    lines.append("BETFAIR RESEARCH PLATFORM STARTUP CHECK v14.0")
    lines.append(f"Generated UTC: {datetime.now(timezone.utc).isoformat()}")
    lines.append(f"Root: {ROOT}")
    lines.append("")

    failures = []

    if not PORT_MAP.exists():
        failures.append("platform_port_map.json missing")
        lines.append("[FAIL] platform_port_map.json missing")
        write_log(lines)
        print("\n".join(lines))
        raise SystemExit(1)

    with PORT_MAP.open("r", encoding="utf-8") as f:
        config = json.load(f)

    scanner_file = ROOT / config.get("scanner", {}).get("file", "")
    if scanner_file.exists():
        lines.append(f"[OK] Scanner file: {scanner_file.relative_to(ROOT)}")
    else:
        failures.append(f"Scanner file missing: {scanner_file}")
        lines.append(f"[FAIL] Scanner file missing: {scanner_file}")

    db = ROOT / "betfair_trading_lab.db"
    if db.exists():
        size_mb = db.stat().st_size / (1024 * 1024)
        lines.append(f"[OK] Database: betfair_trading_lab.db ({size_mb:.1f} MB)")
    else:
        failures.append("Database missing: betfair_trading_lab.db")
        lines.append("[FAIL] Database missing: betfair_trading_lab.db")

    lines.append("")
    lines.append("DASHBOARD FILES AND PORTS")
    lines.append("-------------------------")

    for name, item in config.get("ports", {}).items():
        file_path = ROOT / item["file"]
        port = int(item["port"])
        file_status = "OK" if file_path.exists() else "MISSING"
        port_status = "IN_USE" if port_is_open(port) else "FREE"

        if not file_path.exists():
            failures.append(f"Dashboard file missing: {item['file']}")

        lines.append(
            f"[{file_status}] {name}: {item['file']} | port {port}: {port_status}"
        )

    lines.append("")
    if failures:
        lines.append("RESULT: FAIL")
        for failure in failures:
            lines.append(f" - {failure}")
        write_log(lines)
        print("\n".join(lines))
        raise SystemExit(1)

    lines.append("RESULT: PASS")
    write_log(lines)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
