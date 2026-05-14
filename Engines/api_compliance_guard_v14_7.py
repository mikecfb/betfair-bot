from __future__ import annotations

import csv
import json
import os
import socket
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPORTS_DIR = PROJECT_ROOT / "Exports"
EXPORTS_DIR.mkdir(exist_ok=True)

API_CALL_LOG = EXPORTS_DIR / "api_compliance_call_log_v14_7.csv"
COMPLIANCE_STATUS_JSON = EXPORTS_DIR / "api_compliance_status_v14_7.json"
SCANNER_LOCK_FILE = PROJECT_ROOT / ".betfair_scanner_v14_7.lock"


class ComplianceError(RuntimeError):
    pass


class ApiComplianceGuardV147:
    """
    Lightweight local guard for Betfair Exchange API hygiene.

    This does not replace Betfair's rules. It enforces conservative behaviour
    around research-only scanning:
      - optional single scanner lock
      - minimum gap between API calls
      - local API call audit log
      - hard live-order safety lock helper
      - listMarketBook metadata for compliance reports
    """

    def __init__(
        self,
        enabled: bool = True,
        min_gap_seconds: float = 0.25,
        live_order_safety_lock: bool = True,
        single_scanner_lock: bool = True,
    ) -> None:
        self.enabled = bool(enabled)
        self.min_gap_seconds = max(0.0, float(min_gap_seconds or 0.0))
        self.live_order_safety_lock = bool(live_order_safety_lock)
        self.single_scanner_lock = bool(single_scanner_lock)
        self._last_call_ts = 0.0
        self._ensure_log_header()

    def _ensure_log_header(self) -> None:
        if API_CALL_LOG.exists():
            return
        with API_CALL_LOG.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=[
                    "timestamp_utc", "operation", "markets_requested", "elapsed_seconds",
                    "success", "error", "order_projection_requested", "match_projection_requested",
                    "price_projection_requested", "hostname", "pid",
                ],
            )
            writer.writeheader()

    def before_call(self, operation: str, market_ids: Optional[Iterable[str]] = None) -> None:
        if not self.enabled:
            return
        now = time.monotonic()
        elapsed = now - self._last_call_ts
        if self._last_call_ts and elapsed < self.min_gap_seconds:
            time.sleep(self.min_gap_seconds - elapsed)
        self._last_call_ts = time.monotonic()

    def log_call(
        self,
        operation: str,
        market_ids: Optional[Iterable[str]] = None,
        elapsed_seconds: float = 0.0,
        success: bool = True,
        error: str = "",
        order_projection_requested: bool = False,
        match_projection_requested: bool = False,
        price_projection_requested: bool = True,
    ) -> None:
        ids = list(market_ids or [])
        row = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "operation": operation,
            "markets_requested": len(ids),
            "elapsed_seconds": round(float(elapsed_seconds or 0.0), 4),
            "success": bool(success),
            "error": str(error or "")[:250],
            "order_projection_requested": bool(order_projection_requested),
            "match_projection_requested": bool(match_projection_requested),
            "price_projection_requested": bool(price_projection_requested),
            "hostname": socket.gethostname(),
            "pid": os.getpid(),
        }
        with API_CALL_LOG.open("a", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(row.keys()))
            writer.writerow(row)
        self.write_status()

    def assert_no_live_order(self, operation: str) -> None:
        dangerous = {"placeOrders", "place_orders", "cancelOrders", "cancel_orders", "replaceOrders", "replace_orders"}
        if self.live_order_safety_lock and operation in dangerous:
            raise ComplianceError(
                f"Blocked {operation}: v14.7 live-order safety lock is enabled. "
                "This platform is research/paper only."
            )

    def write_status(self) -> None:
        recent_rows = []
        if API_CALL_LOG.exists():
            try:
                with API_CALL_LOG.open("r", newline="", encoding="utf-8") as f:
                    recent_rows = list(csv.DictReader(f))[-200:]
            except Exception:
                recent_rows = []

        list_market_book_calls = [r for r in recent_rows if r.get("operation") == "listMarketBook"]
        risky_projection_calls = [
            r for r in list_market_book_calls
            if str(r.get("order_projection_requested", "")).lower() == "true"
            or str(r.get("match_projection_requested", "")).lower() == "true"
        ]
        status = {
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "enabled": self.enabled,
            "min_gap_seconds": self.min_gap_seconds,
            "live_order_safety_lock": self.live_order_safety_lock,
            "single_scanner_lock": self.single_scanner_lock,
            "recent_logged_calls": len(recent_rows),
            "recent_list_market_book_calls": len(list_market_book_calls),
            "recent_risky_projection_calls": len(risky_projection_calls),
            "compliance_status": "OK" if not risky_projection_calls else "CHECK_PROJECTIONS",
            "notes": [
                "Research/paper-only safety mode active." if self.live_order_safety_lock else "Live-order safety lock disabled.",
                "OrderProjection/MatchProjection should remain absent from research listMarketBook calls.",
            ],
        }
        COMPLIANCE_STATUS_JSON.write_text(json.dumps(status, indent=2), encoding="utf-8")


@contextmanager
def scanner_single_instance_lock(enabled: bool = True, stale_after_seconds: int = 21600):
    if not enabled:
        yield
        return

    now = time.time()
    if SCANNER_LOCK_FILE.exists():
        try:
            data = json.loads(SCANNER_LOCK_FILE.read_text(encoding="utf-8"))
            age = now - float(data.get("created_epoch", 0))
            if age < stale_after_seconds:
                raise ComplianceError(
                    "Another scanner instance appears to be running. "
                    f"Lock file: {SCANNER_LOCK_FILE}. Delete it only if you are sure the scanner is stopped."
                )
        except json.JSONDecodeError:
            raise ComplianceError(
                f"Scanner lock file exists and could not be parsed: {SCANNER_LOCK_FILE}. "
                "Delete it only if you are sure the scanner is stopped."
            )

    lock_payload = {
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "created_epoch": now,
        "pid": os.getpid(),
        "hostname": socket.gethostname(),
    }
    SCANNER_LOCK_FILE.write_text(json.dumps(lock_payload, indent=2), encoding="utf-8")
    try:
        yield
    finally:
        try:
            SCANNER_LOCK_FILE.unlink(missing_ok=True)
        except Exception:
            pass


def build_guard_from_config(cfg: Dict[str, Any]) -> ApiComplianceGuardV147:
    return ApiComplianceGuardV147(
        enabled=bool(cfg.get("api_compliance_mode", True)),
        min_gap_seconds=float(cfg.get("api_min_request_gap_seconds", 0.25)),
        live_order_safety_lock=bool(cfg.get("live_order_safety_lock", True)),
        single_scanner_lock=bool(cfg.get("single_scanner_lock", True)),
    )
