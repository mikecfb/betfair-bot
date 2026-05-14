from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCANNER = ROOT / "betfair_edge_bot.py"
CONFIG = ROOT / "strategy_config.json"


def backup(path: Path) -> Path:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    dst = path.with_name(f"{path.name}.pre_v14_7_backup_{stamp}")
    shutil.copy2(path, dst)
    return dst


def patch_scanner() -> list[str]:
    if not SCANNER.exists():
        raise FileNotFoundError(f"Cannot find {SCANNER}")
    text = SCANNER.read_text(encoding="utf-8")
    changes: list[str] = []
    backup(SCANNER)

    if "api_compliance_guard_v14_7" not in text:
        marker = "try:\n    from paper_session_runtime import ensure_paper_session_schema, get_active_session_id\nexcept Exception:\n    ensure_paper_session_schema = None\n    get_active_session_id = None\n"
        insert = marker + "\n# v14.7 Betfair API compliance guard\ntry:\n    from api_compliance_guard_v14_7 import build_guard_from_config, scanner_single_instance_lock, ComplianceError\nexcept Exception:\n    build_guard_from_config = None\n    scanner_single_instance_lock = None\n    ComplianceError = RuntimeError\n"
        if marker in text:
            text = text.replace(marker, insert, 1)
            changes.append("Imported v14.7 API compliance guard")
        else:
            raise RuntimeError("Could not find paper_session_runtime import block for safe insertion")

    load_marker = '    active_settings["min_edge_score"] = float(cfg.get("min_edge_score", 65))\n'
    compliance_settings = load_marker + (
        '    # v14.7 API compliance defaults: research/paper mode should not request account order/match projections.\n'
        '    active_settings["api_compliance_mode"] = bool(cfg.get("api_compliance_mode", True))\n'
        '    active_settings["api_min_request_gap_seconds"] = float(cfg.get("api_min_request_gap_seconds", 0.25))\n'
        '    active_settings["api_market_book_max_markets_per_request"] = int(cfg.get("api_market_book_max_markets_per_request", active_settings.get("market_book_chunk_size", 8)))\n'
        '    active_settings["api_remove_order_match_projection"] = bool(cfg.get("api_remove_order_match_projection", True))\n'
        '    active_settings["live_order_safety_lock"] = bool(cfg.get("live_order_safety_lock", True))\n'
        '    active_settings["single_scanner_lock"] = bool(cfg.get("single_scanner_lock", True))\n'
    )
    if "api_remove_order_match_projection" not in text:
        if load_marker in text:
            text = text.replace(load_marker, compliance_settings, 1)
            changes.append("Added v14.7 config defaults")
        else:
            raise RuntimeError("Could not find load_config min_edge_score marker")

    old_func = re.search(r"def list_market_books_chunked\(trading, cfg: Dict\[str, Any\], market_ids: List\[str\]\):\n.*?\n\ndef run_scan", text, flags=re.S)
    if not old_func:
        raise RuntimeError("Could not locate list_market_books_chunked block")
    if "v14.7 compliance" not in old_func.group(0):
        new_func = '''def list_market_books_chunked(trading, cfg: Dict[str, Any], market_ids: List[str]):
    """Fetch market books using v14.7 research-safe API hygiene.

    IMPORTANT:
    For research/paper scanning, we need price ladder data only.
    We do not need OrderProjection or MatchProjection because we are not placing
    real bets. Removing them reduces Betfair rate-limit risk without changing
    the behavioural price/volume data used by the scanner.
    """
    books = []
    configured_chunk = int(cfg.get("market_book_chunk_size", 8))
    compliant_max = int(cfg.get("api_market_book_max_markets_per_request", configured_chunk))
    chunk_size = max(1, min(configured_chunk, compliant_max))
    guard = build_guard_from_config(cfg) if build_guard_from_config else None

    for i in range(0, len(market_ids), chunk_size):
        chunk = market_ids[i:i + chunk_size]
        kwargs = {
            "market_ids": chunk,
            "price_projection": price_projection(
                price_data=["EX_BEST_OFFERS", "EX_TRADED"],
                ex_best_offers_overrides={"bestPricesDepth": 3},
                virtualise=True,
            ),
        }

        order_projection_requested = False
        match_projection_requested = False
        if not bool(cfg.get("api_remove_order_match_projection", True)):
            # Compatibility escape hatch only. Keep disabled for research/paper scanning.
            kwargs["order_projection"] = "EXECUTABLE"
            kwargs["match_projection"] = "ROLLED_UP_BY_AVG_PRICE"
            order_projection_requested = True
            match_projection_requested = True

        start = time.monotonic()
        if guard:
            guard.before_call("listMarketBook", market_ids=chunk)
        try:
            chunk_books = trading.betting.list_market_book(**kwargs)
            if guard:
                guard.log_call(
                    "listMarketBook", market_ids=chunk,
                    elapsed_seconds=time.monotonic() - start,
                    success=True,
                    order_projection_requested=order_projection_requested,
                    match_projection_requested=match_projection_requested,
                    price_projection_requested=True,
                )
        except Exception as exc:
            if guard:
                guard.log_call(
                    "listMarketBook", market_ids=chunk,
                    elapsed_seconds=time.monotonic() - start,
                    success=False,
                    error=str(exc),
                    order_projection_requested=order_projection_requested,
                    match_projection_requested=match_projection_requested,
                    price_projection_requested=True,
                )
            raise
        books.extend(chunk_books)
    return books


def run_scan'''
        text = text[:old_func.start()] + new_func + text[old_func.end():]
        changes.append("Replaced list_market_books_chunked with v14.7 compliant implementation")

    main_match = re.search(r"def main\(\):\n(.*?)\n\nif __name__ == \"__main__\":", text, flags=re.S)
    if not main_match:
        raise RuntimeError("Could not locate main() block")
    if "scanner_single_instance_lock" not in main_match.group(0):
        new_main = '''def main():
    cfg = load_config()
    lock_enabled = bool(cfg.get("single_scanner_lock", True))
    lock_ctx = scanner_single_instance_lock(lock_enabled) if scanner_single_instance_lock else None

    if lock_ctx:
        with lock_ctx:
            _main_loop()
    else:
        _main_loop()


def _main_loop():
    cfg = load_config()
    trading = login_client()
    print("Logged in to Betfair API.")
    print("Paper mode:", cfg["paper_mode"])
    print("Adaptive Edge Score v6 enabled.")
    print("Active strategy:", cfg["strategy_name"])
    print("v14.7 API compliance mode:", cfg.get("api_compliance_mode", True))
    print("v14.7 order/match projection removal:", cfg.get("api_remove_order_match_projection", True))

    while True:
        try:
            run_scan(trading)
        except KeyboardInterrupt:
            print("Stopped by user.")
            break
        except Exception as exc:
            print(f"Error during scan: {exc}")

        cfg = load_config()
        time.sleep(int(cfg["scan_interval_seconds"]))


if __name__ == "__main__":"'''
        text = text[:main_match.start()] + new_main + text[main_match.end():]
        changes.append("Added single-scanner lock wrapper and compliance startup messages")

    SCANNER.write_text(text, encoding="utf-8")
    return changes


def patch_config() -> list[str]:
    changes: list[str] = []
    if not CONFIG.exists():
        return changes
    backup(CONFIG)
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    defaults = {
        "api_compliance_mode": True,
        "api_min_request_gap_seconds": 0.25,
        "api_market_book_max_markets_per_request": 8,
        "api_remove_order_match_projection": True,
        "live_order_safety_lock": True,
        "single_scanner_lock": True,
    }
    for k, v in defaults.items():
        if k not in cfg:
            cfg[k] = v
            changes.append(f"Added strategy_config.json setting: {k}={v}")
    CONFIG.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return changes


def main():
    scanner_changes = patch_scanner()
    config_changes = patch_config()
    all_changes = scanner_changes + config_changes
    print("v14.7 patch applied successfully.")
    for c in all_changes:
        print(" -", c)
    if not all_changes:
        print("No changes required; v14.7 markers already present.")


if __name__ == "__main__":
    main()
