
from __future__ import annotations

import os
import time
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
from dotenv import load_dotenv

import betfairlightweight
from betfairlightweight.filters import market_filter, price_projection

# v13.3.2 session-aware paper trading support
PROJECT_ROOT = Path(__file__).resolve().parent
ENGINES_DIR = PROJECT_ROOT / "Engines"
if ENGINES_DIR.exists() and str(ENGINES_DIR) not in sys.path:
    sys.path.insert(0, str(ENGINES_DIR))
try:
    from paper_session_runtime import ensure_paper_session_schema, get_active_session_id
except Exception:
    ensure_paper_session_schema = None
    get_active_session_id = None

# v14.7 Betfair API compliance guard
try:
    from api_compliance_guard_v14_7 import build_guard_from_config, scanner_single_instance_lock, ComplianceError
except Exception:
    build_guard_from_config = None
    scanner_single_instance_lock = None
    ComplianceError = RuntimeError

# v16.3 Hotlist Scanner Intelligence support
try:
    from hotlist_scanner_intelligence_v16_3 import update_hotlist_from_scan, get_adaptive_sleep_seconds
except Exception:
    update_hotlist_from_scan = None
    get_adaptive_sleep_seconds = None

# v19.1 Phase 2 Market Router support.
# Additive safety layer: the router decides which discovered markets are due
# for book polling. It does not call Betfair directly and does not place orders.
try:
    from Engines.market_router_v19_1 import route_markets_for_scan, get_router_recommended_sleep_seconds
except Exception:
    route_markets_for_scan = None
    get_router_recommended_sleep_seconds = None


# v19.1 Phase 4 Candidate Survivability support.
# Research-only shadow/progressive confidence layer: records emerging states without
# changing paper-trading gates or placing orders.
try:
    from Engines.candidate_survivability_v19_1 import run_candidate_survivability
except Exception:
    run_candidate_survivability = None

# v19.1 Phase 5 Signal Maturation Intelligence support.
# Research-only transition modelling; does not call Betfair, loosen execution
# gates, open paper trades, or place orders.
try:
    from Engines.signal_maturation_v19_1 import run_signal_maturation
except Exception:
    run_signal_maturation = None

# v14.2 Regional Collection Mode support
try:
    from regional_collection_mode_v14_2 import build_regional_collection_outputs
except Exception:
    build_regional_collection_outputs = None


DB_FILENAME = "betfair_trading_lab.db"
OPPORTUNITIES_CSV = "betfair_opportunities.csv"
REJECTION_FILE = "rejection_stats.json"
CONFIG_FILE = "strategy_config.json"
RECOMMENDATION_FILE = "strategy_recommendation.json"

COUNTRIES = ["GB", "IE", "AU"]
MARKET_TYPES = ["WIN"]
EVENT_TYPE_IDS = [7]

COUNTRY_TO_MARKET_REGION = {
    "GB": "UK_IE",
    "IE": "UK_IE",
    "AU": "AUS",
}

# v14.1.3 safety: AUS data is collected for research only.
# Paper trades remain UK/IE only until regional expectancy is separately validated.
PAPER_TRADE_ENABLED_REGIONS = {"UK_IE"}

DUPLICATE_TRADE_COOLDOWN_MINUTES = 20

TICKS = [
    *[round(x * 0.01, 2) for x in range(101, 200)],
    *[round(x * 0.02, 2) for x in range(100, 150)],
    *[round(x * 0.05, 2) for x in range(60, 100)],
    *[round(x * 0.1, 2) for x in range(40, 60)],
    *[round(x * 0.2, 2) for x in range(30, 40)],
    *[round(x * 0.5, 2) for x in range(12, 20)],
    *[round(float(x), 2) for x in range(10, 20)],
    *[round(float(x), 2) for x in range(20, 30, 2)],
    *[round(float(x), 2) for x in range(30, 50, 5)],
    *[round(float(x), 2) for x in range(50, 100, 10)],
    100.0,
    1000.0,
]
TICKS = sorted(set([x for x in TICKS if 1.01 <= x <= 1000.0]))


def load_config() -> Dict[str, Any]:
    if not Path(CONFIG_FILE).exists():
        raise SystemExit(f"Missing {CONFIG_FILE}")

    cfg = json.loads(Path(CONFIG_FILE).read_text(encoding="utf-8"))
    active = cfg.get("active_strategy", "balanced")
    strategies = cfg.get("strategies", {})
    if active not in strategies:
        raise SystemExit(f"Active strategy '{active}' not found in strategy_config.json")

    active_settings = strategies[active].copy()
    active_settings["strategy_name"] = active
    active_settings["paper_mode"] = bool(cfg.get("paper_mode", True))
    active_settings["scan_interval_seconds"] = int(cfg.get("scan_interval_seconds", 60))
    active_settings["lookahead_minutes"] = int(cfg.get("lookahead_minutes", 900))
    active_settings["max_markets"] = int(cfg.get("max_markets", 40))
    active_settings["market_book_chunk_size"] = int(cfg.get("market_book_chunk_size", 8))
    active_settings["adaptive_edge_enabled"] = bool(cfg.get("adaptive_edge_enabled", True))
    active_settings["min_edge_score"] = float(cfg.get("min_edge_score", 65))
    # v14.7 API compliance defaults: research/paper mode should not request account order/match projections.
    active_settings["api_compliance_mode"] = bool(cfg.get("api_compliance_mode", True))
    active_settings["api_min_request_gap_seconds"] = float(cfg.get("api_min_request_gap_seconds", 0.25))
    active_settings["api_market_book_max_markets_per_request"] = int(cfg.get("api_market_book_max_markets_per_request", active_settings.get("market_book_chunk_size", 8)))
    active_settings["api_remove_order_match_projection"] = bool(cfg.get("api_remove_order_match_projection", True))
    active_settings["live_order_safety_lock"] = bool(cfg.get("live_order_safety_lock", True))
    active_settings["single_scanner_lock"] = bool(cfg.get("single_scanner_lock", True))
    return active_settings


def load_recommendation() -> Dict[str, Any]:
    if not Path(RECOMMENDATION_FILE).exists():
        return {}
    try:
        return json.loads(Path(RECOMMENDATION_FILE).read_text(encoding="utf-8"))
    except Exception:
        return {}


def infer_market_country(market: Any) -> str:
    """Best-effort market country extraction from Betfair catalogue objects."""
    event = getattr(market, "event", None)
    for obj in (market, event):
        if obj is None:
            continue
        for attr in ("country_code", "market_country", "countryCode", "country"):
            value = getattr(obj, attr, None)
            if value:
                return str(value).upper()
    return "UNKNOWN"


def market_region_from_country(country: str) -> str:
    return COUNTRY_TO_MARKET_REGION.get(str(country or "").upper(), "UNKNOWN")


def paper_trading_allowed_for_region(region: str) -> bool:
    return str(region or "UNKNOWN").upper() in PAPER_TRADE_ENABLED_REGIONS


def parse_time_window(name: str):
    # e.g. "15_to_10" means 10 <= minutes <= 15
    try:
        high, _, low = name.split("_")
        return float(low), float(high)
    except Exception:
        return None


def parse_odds_band(name: str):
    # e.g. "3_to_6"
    try:
        low, _, high = name.split("_")
        return float(low), float(high)
    except Exception:
        return None


def nearest_tick(price: float) -> float:
    return min(TICKS, key=lambda t: abs(t - price))


def tick_index(price: float) -> int:
    return TICKS.index(nearest_tick(price))


def ticks_between(a: float, b: float) -> int:
    return abs(tick_index(a) - tick_index(b))


def move_ticks(price: float, ticks: int, direction: str) -> Optional[float]:
    idx = tick_index(price)
    new_idx = idx - ticks if direction == "down" else idx + ticks
    if 0 <= new_idx < len(TICKS):
        return TICKS[new_idx]
    return None


def compute_news_sentiment(runner_name: str, event_name: str) -> float:
    return 0.0


def compute_ml_score(features: Dict[str, Any]) -> float:
    return 0.0


def db_connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILENAME, timeout=20, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=20000")
    try:
        conn.execute("PRAGMA foreign_keys=ON")
    except Exception:
        pass
    return conn


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


def ensure_column(conn: sqlite3.Connection, table: str, column: str, col_type: str) -> None:
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def init_db() -> None:
    conn = db_connect()
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS price_snapshots (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scan_time_utc TEXT NOT NULL,
        market_id TEXT NOT NULL,
        market_country TEXT,
        market_region TEXT,
        event_name TEXT,
        market_name TEXT,
        start_time_utc TEXT,
        minutes_to_start REAL,
        selection_id INTEGER NOT NULL,
        runner_name TEXT,
        best_back REAL,
        best_lay REAL,
        spread_ticks INTEGER,
        back_size REAL,
        lay_size REAL,
        total_matched REAL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS candidates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scan_time_utc TEXT NOT NULL,
        strategy_name TEXT,
        adaptive_window TEXT,
        adaptive_odds_band TEXT,
        edge_score REAL,
        market_id TEXT NOT NULL,
        market_country TEXT,
        market_region TEXT,
        event_name TEXT,
        market_name TEXT,
        start_time_utc TEXT,
        minutes_to_start REAL,
        selection_id INTEGER NOT NULL,
        runner_name TEXT,
        best_back REAL,
        best_lay REAL,
        spread_ticks INTEGER,
        previous_best_back REAL,
        price_direction TEXT,
        momentum_ticks REAL,
        spread_percent REAL,
        back_size REAL,
        lay_size REAL,
        total_matched REAL,
        projected_exit_price REAL,
        stop_loss_price REAL,
        stake REAL,
        hedge_lay_stake REAL,
        net_if_hedged REAL,
        fill_score REAL,
        news_sentiment REAL,
        ml_score REAL,
        status TEXT,
        notes TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS paper_trades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        opened_time_utc TEXT NOT NULL,
        closed_time_utc TEXT,
        strategy_name TEXT,
        edge_score REAL,
        market_id TEXT NOT NULL,
        market_country TEXT,
        market_region TEXT,
        event_name TEXT,
        market_name TEXT,
        start_time_utc TEXT,
        selection_id INTEGER NOT NULL,
        runner_name TEXT,
        entry_price REAL,
        target_exit_price REAL,
        stop_loss_price REAL,
        stake REAL,
        hedge_lay_stake REAL,
        expected_net_profit REAL,
        actual_result TEXT DEFAULT 'OPEN',
        exit_price REAL,
        actual_net_profit REAL,
        notes TEXT
    )
    """)

    # v13.3.2: session tracking table. Database remains the source of truth.
    cur.execute("""
    CREATE TABLE IF NOT EXISTS paper_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_name TEXT NOT NULL UNIQUE,
        created_utc TEXT NOT NULL,
        starting_bank REAL NOT NULL DEFAULT 100.0,
        active INTEGER NOT NULL DEFAULT 0,
        notes TEXT,
        activated_utc TEXT,
        closed_utc TEXT,
        close_reason TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS scan_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        scan_time_utc TEXT NOT NULL,
        strategy_name TEXT,
        adaptive_window TEXT,
        adaptive_odds_band TEXT,
        min_edge_score REAL,
        markets_found INTEGER,
        markets_booked INTEGER,
        regions_found_json TEXT,
        runners_seen INTEGER,
        snapshots_saved INTEGER,
        candidates_found INTEGER,
        paper_trades_opened INTEGER,
        rejection_json TEXT,
        active_config_json TEXT
    )
    """)

    for table, columns in {
        "price_snapshots": [
            ("market_country", "TEXT"),
            ("market_region", "TEXT"),
        ],
        "candidates": [
            ("strategy_name", "TEXT"),
            ("adaptive_window", "TEXT"),
            ("adaptive_odds_band", "TEXT"),
            ("edge_score", "REAL"),
            ("spread_percent", "REAL"),
            ("market_country", "TEXT"),
            ("market_region", "TEXT"),
        ],
        "paper_trades": [
            ("strategy_name", "TEXT"),
            ("edge_score", "REAL"),
            ("session_id", "INTEGER"),
            ("market_country", "TEXT"),
            ("market_region", "TEXT"),
        ],
        "paper_sessions": [
            ("activated_utc", "TEXT"),
            ("closed_utc", "TEXT"),
            ("close_reason", "TEXT"),
        ],
        "scan_runs": [
            ("strategy_name", "TEXT"),
            ("adaptive_window", "TEXT"),
            ("adaptive_odds_band", "TEXT"),
            ("min_edge_score", "REAL"),
            ("regions_found_json", "TEXT"),
            ("active_config_json", "TEXT"),
        ],
    }.items():
        if table_exists(conn, table):
            for column, col_type in columns:
                ensure_column(conn, table, column, col_type)

    try:
        cur.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS ux_paper_sessions_one_active
        ON paper_sessions(active)
        WHERE active = 1
        """)
        cur.execute("CREATE INDEX IF NOT EXISTS idx_paper_trades_session_id ON paper_trades(session_id)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_paper_trades_session_result ON paper_trades(session_id, actual_result)")
        if ensure_paper_session_schema is not None:
            ensure_paper_session_schema(conn)
    except Exception as exc:
        print(f"Paper session schema warning: {exc}")

    conn.commit()
    conn.close()


def latest_runner_price(conn: sqlite3.Connection, market_id: str, selection_id: int) -> Optional[float]:
    row = conn.execute(
        """
        SELECT best_back
        FROM price_snapshots
        WHERE market_id = ? AND selection_id = ? AND best_back IS NOT NULL
        ORDER BY scan_time_utc DESC
        LIMIT 1
        """,
        (market_id, selection_id),
    ).fetchone()
    return float(row[0]) if row and row[0] is not None else None


def runner_price_history(conn: sqlite3.Connection, market_id: str, selection_id: int, limit: int = 5) -> List[float]:
    rows = conn.execute(
        """
        SELECT best_back
        FROM price_snapshots
        WHERE market_id = ? AND selection_id = ? AND best_back IS NOT NULL
        ORDER BY scan_time_utc DESC
        LIMIT ?
        """,
        (market_id, selection_id, limit),
    ).fetchall()
    return [float(r[0]) for r in rows if r[0] is not None]


def classify_direction(previous: Optional[float], current: float) -> str:
    if previous is None:
        return "new"
    if current < previous:
        return "shortening"
    if current > previous:
        return "drifting"
    return "flat"


def momentum_ticks(history: List[float], current: float, window: int) -> float:
    if len(history) < window:
        return 0.0
    older = history[window - 1]
    return float(tick_index(older) - tick_index(current))


def estimate_fill_score(
    cfg: Dict[str, Any],
    spread_ticks: int,
    back_size: float,
    lay_size: float,
    total_matched: float,
    minutes_to_start: float,
    direction: str,
    momentum: float,
    best_back: float,
    news_sentiment: float,
    ml_score: float,
) -> float:
    score = 0.0
    score += 20 if spread_ticks == 1 else 8 if spread_ticks == 2 else 0
    score += min(back_size / 25.0, 15)
    score += min(lay_size / 25.0, 15)
    score += min(total_matched / 1000.0, 20)
    score += {"shortening": 20, "flat": 8, "new": 3, "drifting": -20}.get(direction, 0)
    score += min(max(momentum, -3), 3) * 5
    score += 15 if cfg["min_minutes_to_start"] <= minutes_to_start <= cfg["max_minutes_to_start"] else -12
    score += 8 if 3.0 <= best_back <= 10.0 else 3 if best_back <= 15.0 else 0
    score += max(min(news_sentiment * 5, 5), -5)
    score += max(min(ml_score * 10, 10), -10)
    return round(max(0, min(100, score)), 1)


def compute_edge_score(
    cfg: Dict[str, Any],
    recommendation: Dict[str, Any],
    minutes_to_start: float,
    best_back: float,
    spread_ticks: int,
    spread_percent: float,
    total_matched: float,
    momentum: float,
    fill_score: float,
    net_profit: float,
) -> Tuple[float, List[str]]:
    score = 0.0
    reasons = []

    best_window = recommendation.get("best_window")
    best_odds_band = recommendation.get("best_odds_band")

    if best_window:
        parsed = parse_time_window(best_window)
        if parsed:
            low, high = parsed
            if low <= minutes_to_start <= high:
                score += 25
                reasons.append(f"matches adaptive window {best_window}")
            elif (low - 5) <= minutes_to_start <= (high + 5):
                score += 10
                reasons.append(f"near adaptive window {best_window}")

    if best_odds_band:
        parsed = parse_odds_band(best_odds_band)
        if parsed:
            low, high = parsed
            if low <= best_back <= high:
                score += 25
                reasons.append(f"matches adaptive odds band {best_odds_band}")

    if spread_ticks == 1:
        score += 15
        reasons.append("one-tick spread")
    elif spread_ticks == 2:
        score += 5
        reasons.append("two-tick spread")

    if spread_percent <= 2.0:
        score += 8
        reasons.append("low spread percent")

    if total_matched >= 10000:
        score += 12
        reasons.append("strong liquidity")
    elif total_matched >= 5000:
        score += 8
        reasons.append("decent liquidity")

    if momentum >= 2:
        score += 15
        reasons.append("strong momentum")
    elif momentum >= 1:
        score += 8
        reasons.append("positive momentum")

    if fill_score >= 75:
        score += 10
        reasons.append("high fill score")
    elif fill_score >= 65:
        score += 5
        reasons.append("decent fill score")

    if net_profit >= 0.50:
        score += 8
        reasons.append("better projected profit")
    elif net_profit >= 0.20:
        score += 4
        reasons.append("acceptable projected profit")

    return round(max(0, min(100, score)), 1), reasons


def open_paper_trade_count(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) FROM paper_trades WHERE actual_result = 'OPEN'").fetchone()
    return int(row[0] or 0)


def duplicate_trade_exists(conn: sqlite3.Connection, market_id: str, selection_id: int) -> bool:
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=DUPLICATE_TRADE_COOLDOWN_MINUTES)).isoformat()
    row = conn.execute(
        """
        SELECT id FROM paper_trades
        WHERE market_id = ? AND selection_id = ?
        AND (actual_result = 'OPEN' OR opened_time_utc >= ?)
        LIMIT 1
        """,
        (market_id, selection_id, cutoff),
    ).fetchone()
    return row is not None


def active_paper_session_id(conn: sqlite3.Connection) -> Optional[int]:
    """Return the active paper session id, if v13.3.2 session tracking is installed."""
    try:
        if get_active_session_id is None:
            return None
        return get_active_session_id(conn)
    except Exception as exc:
        print(f"Session tagging warning: {exc}")
        return None


def create_paper_trade(conn: sqlite3.Connection, cfg: Dict[str, Any], c: Dict[str, Any]) -> bool:
    if open_paper_trade_count(conn) >= int(cfg["max_open_paper_trades"]):
        return False
    if duplicate_trade_exists(conn, c["market_id"], c["selection_id"]):
        return False

    session_id = active_paper_session_id(conn)

    conn.execute(
        """
        INSERT INTO paper_trades (
            opened_time_utc, strategy_name, edge_score, market_id,
            market_country, market_region, event_name, market_name,
            start_time_utc, selection_id, runner_name, entry_price,
            target_exit_price, stop_loss_price, stake, hedge_lay_stake,
            expected_net_profit, notes, session_id
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            c["scan_time_utc"], cfg["strategy_name"], c["edge_score"],
            c["market_id"], c.get("market_country", "UNKNOWN"), c.get("market_region", "UNKNOWN"),
            c["event_name"], c["market_name"], c["start_time_utc"],
            c["selection_id"], c["runner_name"], c["best_back"],
            c["projected_exit_price"], c["stop_loss_price"], c["stake"],
            c["hedge_lay_stake"], c["net_if_hedged"], c["notes"], session_id,
        ),
    )
    return True


def update_open_paper_trades(conn: sqlite3.Connection, latest_prices: Dict[Tuple[str, int], float]) -> None:
    rows = conn.execute(
        """
        SELECT id, market_id, selection_id, target_exit_price, stop_loss_price,
               stake, entry_price, expected_net_profit
        FROM paper_trades
        WHERE actual_result = 'OPEN'
        """
    ).fetchall()

    now = datetime.now(timezone.utc).isoformat()

    for trade_id, market_id, selection_id, target, stop, stake, entry, expected in rows:
        current = latest_prices.get((market_id, int(selection_id)))
        if current is None:
            continue

        if current <= float(target):
            conn.execute(
                """
                UPDATE paper_trades
                SET closed_time_utc = ?, actual_result = 'TARGET_HIT',
                    exit_price = ?, actual_net_profit = ?
                WHERE id = ?
                """,
                (now, current, expected, trade_id),
            )
        elif current >= float(stop):
            lay_stake = round((float(stake) * float(entry)) / float(stop), 2)
            loss = round(lay_stake - float(stake), 2)
            conn.execute(
                """
                UPDATE paper_trades
                SET closed_time_utc = ?, actual_result = 'STOP_HIT',
                    exit_price = ?, actual_net_profit = ?
                WHERE id = ?
                """,
                (now, current, loss, trade_id),
            )


def login_client():
    load_dotenv()

    username = os.getenv("BETFAIR_USERNAME")
    password = os.getenv("BETFAIR_PASSWORD")
    app_key = os.getenv("BETFAIR_APP_KEY")
    certs_dir = os.getenv("BETFAIR_CERTS_DIR", "C:/betfair_certs")

    missing = [
        name for name, value in {
            "BETFAIR_USERNAME": username,
            "BETFAIR_PASSWORD": password,
            "BETFAIR_APP_KEY": app_key,
        }.items() if not value
    ]
    if missing:
        raise SystemExit(f"Missing env vars: {', '.join(missing)}")

    trading = betfairlightweight.APIClient(
        username=username,
        password=password,
        app_key=app_key,
        certs=certs_dir,
    )

    try:
        trading.login()
    except Exception:
        trading.login_interactive()

    return trading


def find_upcoming_markets(trading, cfg: Dict[str, Any]):
    now = datetime.now(timezone.utc)
    to_time = now + timedelta(minutes=int(cfg["lookahead_minutes"]))

    mfilter = market_filter(
        event_type_ids=EVENT_TYPE_IDS,
        market_countries=COUNTRIES,
        market_type_codes=MARKET_TYPES,
        market_start_time={"from": now.isoformat(), "to": to_time.isoformat()},
        in_play_only=False,
        turn_in_play_enabled=True,
    )

    return trading.betting.list_market_catalogue(
        filter=mfilter,
        market_projection=["EVENT", "RUNNER_DESCRIPTION", "MARKET_START_TIME"],
        sort="FIRST_TO_START",
        max_results=str(int(cfg["max_markets"])),
    )


def list_market_books_chunked(trading, cfg: Dict[str, Any], market_ids: List[str]):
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


def run_scan(trading) -> pd.DataFrame:
    cfg = load_config()
    recommendation = load_recommendation()

    init_db()
    conn = db_connect()
    scan_time = datetime.now(timezone.utc)
    scan_time_str = scan_time.isoformat()

    adaptive_window = recommendation.get("best_window")
    adaptive_odds_band = recommendation.get("best_odds_band")

    rejections: Dict[str, int] = {}
    counters = {
        "markets_found": 0,
        "markets_booked": 0,
        "runners_seen": 0,
        "snapshots_saved": 0,
        "candidates_found": 0,
        "paper_trades_opened": 0,
        "regions_found": {},
    }

    def reject(reason: str):
        rejections[reason] = rejections.get(reason, 0) + 1

    try:
        markets = find_upcoming_markets(trading, cfg)
        counters["markets_found"] = len(markets)

        # v19.1 Phase 2: market-level routing between discovery and book acquisition.
        # This preserves the global scanner loop while making each market prove it is
        # due for this cycle's telemetry budget before we request market books.
        routed_markets = markets
        router_status: Dict[str, Any] = {}
        if route_markets_for_scan is not None:
            try:
                routed_markets, router_status = route_markets_for_scan(markets, cfg, PROJECT_ROOT)
                print(
                    "Market router v19.1: "
                    f"selected {router_status.get('markets_selected_for_poll', len(routed_markets))}/"
                    f"{router_status.get('markets_seen', len(markets))} markets; "
                    f"tiers={router_status.get('selected_tier_counts', {})}; "
                    f"utilisation={router_status.get('cadence_utilisation_percent', 'n/a')}%"
                )
            except Exception as exc:
                # Safe fallback: if routing fails, keep the previous scanner behaviour.
                print(f"Market router v19.1 warning: {exc}; falling back to polling discovered markets")
                routed_markets = markets

        books = list_market_books_chunked(trading, cfg, [m.market_id for m in routed_markets]) if routed_markets else []
        counters["markets_booked"] = len(books)
        book_map = {b.market_id: b for b in books}


        latest_prices: Dict[Tuple[str, int], float] = {}
        candidates: List[Dict[str, Any]] = []

        for market in routed_markets:
            book = book_map.get(market.market_id)
            if not book:
                continue

            total_matched = float(getattr(book, "total_matched", 0.0) or 0.0)
            start = market.market_start_time
            if not start:
                continue

            minutes_to_start = round((start - scan_time).total_seconds() / 60.0, 1)
            market_country = infer_market_country(market)
            market_region = market_region_from_country(market_country)
            counters["regions_found"][market_region] = counters["regions_found"].get(market_region, 0) + 1
            runner_names = {r.selection_id: r.runner_name for r in market.runners}

            for runner in book.runners:
                counters["runners_seen"] += 1
                selection_id = int(runner.selection_id)
                runner_name = runner_names.get(selection_id, str(selection_id))
                ex = getattr(runner, "ex", None)

                if ex is None:
                    reject("no_exchange_data")
                    continue

                backs = getattr(ex, "available_to_back", []) or []
                lays = getattr(ex, "available_to_lay", []) or []

                if not backs or not lays:
                    reject("missing_back_or_lay")
                    continue

                best_back = float(backs[0].price)
                best_lay = float(lays[0].price)
                back_size = float(backs[0].size or 0)
                lay_size = float(lays[0].size or 0)
                spread = ticks_between(best_back, best_lay)
                spread_percent = round(((best_lay - best_back) / best_back) * 100, 2) if best_back else 999

                latest_prices[(market.market_id, selection_id)] = best_back

                conn.execute(
                    """
                    INSERT INTO price_snapshots (
                        scan_time_utc, market_id, market_country, market_region,
                        event_name, market_name, start_time_utc, minutes_to_start,
                        selection_id, runner_name, best_back, best_lay, spread_ticks,
                        back_size, lay_size, total_matched
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        scan_time_str, market.market_id, market_country, market_region,
                        market.event.name if market.event else market.market_name,
                        market.market_name, start.isoformat(), minutes_to_start,
                        selection_id, runner_name, best_back, best_lay, spread,
                        back_size, lay_size, total_matched,
                    ),
                )
                counters["snapshots_saved"] += 1

                previous = latest_runner_price(conn, market.market_id, selection_id)
                history = runner_price_history(conn, market.market_id, selection_id)
                direction = classify_direction(previous, best_back)
                mom_ticks = momentum_ticks(history, best_back, int(cfg["momentum_window"]))

                if not (float(cfg["min_back_odds"]) <= best_back <= float(cfg["max_back_odds"])):
                    reject("odds_outside_band")
                    continue
                if total_matched < float(cfg["min_total_matched"]):
                    reject("low_market_liquidity")
                    continue
                if back_size < float(cfg["min_back_size"]) or lay_size < float(cfg["min_lay_size"]):
                    reject("low_price_liquidity")
                    continue
                if spread > int(cfg["max_spread_ticks"]):
                    reject("spread_too_wide")
                    continue
                if minutes_to_start < float(cfg["min_minutes_to_start"]):
                    reject("too_close_to_off")
                    continue
                if minutes_to_start > float(cfg["max_minutes_to_start"]):
                    reject("too_early_for_trade")
                    continue
                if direction != "shortening":
                    reject("not_shortening")
                    continue
                if mom_ticks < float(cfg["momentum_required_ticks"]):
                    reject("weak_momentum")
                    continue

                news_sentiment = compute_news_sentiment(runner_name, market.event.name if market.event else "")
                features = {
                    "best_back": best_back,
                    "best_lay": best_lay,
                    "back_size": back_size,
                    "lay_size": lay_size,
                    "total_matched": total_matched,
                    "minutes_to_start": minutes_to_start,
                    "direction": direction,
                    "momentum_ticks": mom_ticks,
                    "news_sentiment": news_sentiment,
                    "strategy_name": cfg["strategy_name"],
                }
                ml_score = compute_ml_score(features)

                fill = estimate_fill_score(
                    cfg, spread, back_size, lay_size, total_matched,
                    minutes_to_start, direction, mom_ticks, best_back,
                    news_sentiment, ml_score,
                )
                if fill < float(cfg["min_fill_score"]):
                    reject("fill_score_too_low")
                    continue

                target = move_ticks(best_back, int(cfg["target_exit_ticks"]), "down")
                stop = move_ticks(best_back, int(cfg["stop_loss_ticks"]), "up")
                if not target or not stop:
                    reject("invalid_target_or_stop")
                    continue

                stake = float(cfg["default_stake"])
                hedge_lay_stake = round((stake * best_back) / target, 2)
                gross = round(hedge_lay_stake - stake, 2)
                net = round(gross - max(gross, 0) * float(cfg["commission_rate"]), 2)

                if net < float(cfg["min_net_profit"]):
                    reject("profit_too_small")
                    continue

                edge_score, edge_reasons = compute_edge_score(
                    cfg, recommendation, minutes_to_start, best_back, spread,
                    spread_percent, total_matched, mom_ticks, fill, net
                )

                if cfg.get("adaptive_edge_enabled", True) and edge_score < float(cfg["min_edge_score"]):
                    reject("edge_score_too_low")
                    continue

                status = "ADAPTIVE_STRONG" if edge_score >= 75 else "ADAPTIVE_PAPER"
                notes = (
                    f"strategy={cfg['strategy_name']}; edge={edge_score}; "
                    f"adaptive_window={adaptive_window}; adaptive_odds={adaptive_odds_band}; "
                    + "; ".join(edge_reasons)
                )

                candidate = {
                    "scan_time_utc": scan_time_str,
                    "strategy_name": cfg["strategy_name"],
                    "adaptive_window": adaptive_window,
                    "adaptive_odds_band": adaptive_odds_band,
                    "edge_score": edge_score,
                    "market_id": market.market_id,
                    "market_country": market_country,
                    "market_region": market_region,
                    "event_name": market.event.name if market.event else market.market_name,
                    "market_name": market.market_name,
                    "start_time_utc": start.isoformat(),
                    "minutes_to_start": minutes_to_start,
                    "selection_id": selection_id,
                    "runner_name": runner_name,
                    "best_back": best_back,
                    "best_lay": best_lay,
                    "spread_ticks": spread,
                    "previous_best_back": previous,
                    "price_direction": direction,
                    "momentum_ticks": mom_ticks,
                    "spread_percent": spread_percent,
                    "back_size": back_size,
                    "lay_size": lay_size,
                    "total_matched": total_matched,
                    "projected_exit_price": target,
                    "stop_loss_price": stop,
                    "stake": stake,
                    "hedge_lay_stake": hedge_lay_stake,
                    "net_if_hedged": net,
                    "fill_score": fill,
                    "news_sentiment": news_sentiment,
                    "ml_score": ml_score,
                    "status": status,
                    "notes": notes,
                }

                conn.execute(
                    """
                    INSERT INTO candidates (
                        scan_time_utc, strategy_name, adaptive_window, adaptive_odds_band,
                        edge_score, market_id, market_country, market_region,
                        event_name, market_name, start_time_utc, minutes_to_start, selection_id,
                        runner_name, best_back, best_lay, spread_ticks,
                        previous_best_back, price_direction, momentum_ticks,
                        spread_percent, back_size, lay_size, total_matched,
                        projected_exit_price, stop_loss_price, stake,
                        hedge_lay_stake, net_if_hedged, fill_score,
                        news_sentiment, ml_score, status, notes
                    ) VALUES (
                        :scan_time_utc, :strategy_name, :adaptive_window, :adaptive_odds_band,
                        :edge_score, :market_id, :market_country, :market_region,
                        :event_name, :market_name, :start_time_utc, :minutes_to_start, :selection_id,
                        :runner_name, :best_back, :best_lay, :spread_ticks,
                        :previous_best_back, :price_direction, :momentum_ticks,
                        :spread_percent, :back_size, :lay_size, :total_matched,
                        :projected_exit_price, :stop_loss_price, :stake,
                        :hedge_lay_stake, :net_if_hedged, :fill_score,
                        :news_sentiment, :ml_score, :status, :notes
                    )
                    """,
                    candidate,
                )

                counters["candidates_found"] += 1
                candidates.append(candidate)

                if cfg["paper_mode"] and paper_trading_allowed_for_region(candidate.get("market_region", "UNKNOWN")):
                    if create_paper_trade(conn, cfg, candidate):
                        counters["paper_trades_opened"] += 1
                elif cfg["paper_mode"] and not paper_trading_allowed_for_region(candidate.get("market_region", "UNKNOWN")):
                    reject(f"paper_trading_disabled_for_region_{candidate.get('market_region', 'UNKNOWN')}")

        update_open_paper_trades(conn, latest_prices)

        conn.execute(
            """
            INSERT INTO scan_runs (
                scan_time_utc, strategy_name, adaptive_window, adaptive_odds_band,
                min_edge_score, markets_found, markets_booked, regions_found_json, runners_seen,
                snapshots_saved, candidates_found, paper_trades_opened,
                rejection_json, active_config_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                scan_time_str, cfg["strategy_name"], adaptive_window, adaptive_odds_band,
                cfg.get("min_edge_score", 0), counters["markets_found"],
                counters["markets_booked"], json.dumps(counters.get("regions_found", {})), counters["runners_seen"],
                counters["snapshots_saved"], counters["candidates_found"],
                counters["paper_trades_opened"], json.dumps(rejections),
                json.dumps(cfg),
            ),
        )

        conn.commit()

        # v14.2: build separate regional collection outputs from saved snapshots.
        # This deliberately does NOT loosen UK/IE paper-trading gates and does NOT enable AUS paper trading.
        if build_regional_collection_outputs is not None:
            try:
                regional_summary = build_regional_collection_outputs(db_path=DB_FILENAME, scan_time_utc=scan_time_str)
                if regional_summary:
                    print(f"Regional collection mode v14.2: {regional_summary}")
            except Exception as exc:
                print(f"Regional collection mode warning: {exc}")

        with open(REJECTION_FILE, "w", encoding="utf-8") as f:
            json.dump(rejections, f, indent=2)

        # v16.3: adaptive hotlist/cadence outputs.
        # Research/paper only: observes candidate development and recommends scanner cadence.
        # It does not place orders and does not request order/match projections.
        if update_hotlist_from_scan is not None:
            try:
                hotlist_status = update_hotlist_from_scan(db_path=DB_FILENAME, scan_time_utc=scan_time_str)
                print(f"Hotlist scanner intelligence v16.3: {hotlist_status.get('hotlist_count', 0)} hotlist runners; next interval {hotlist_status.get('recommended_sleep_seconds')}s")
            except Exception as exc:
                print(f"Hotlist scanner intelligence warning: {exc}")


        # v19.1 Phase 4: progressive survivability/confidence shadow states.
        # This deliberately does not loosen candidate gates or open paper trades; it
        # preserves behavioural telemetry that would otherwise vanish after binary
        # rejection filters.
        if run_candidate_survivability is not None:
            try:
                surv_status = run_candidate_survivability(root=PROJECT_ROOT, db_path=DB_FILENAME, scan_time_utc=scan_time_str)
                print(
                    "Candidate survivability v19.1: "
                    f"{surv_status.get('survivability_candidates', 0)} progressive states; "
                    f"blocked={surv_status.get('quality_blocked', 0)}; "
                    f"rows={surv_status.get('rows_scored', 0)}"
                )
            except Exception as exc:
                print(f"Candidate survivability warning: {exc}")

        # v19.1 Phase 5: signal maturation transition modelling.
        # This is deliberately research-only. It observes whether retained
        # behavioural pressure is maturing into cleaner execution structure, but
        # it does not change paper-trade gates or execution eligibility.
        if run_signal_maturation is not None:
            try:
                mat_status = run_signal_maturation(root=PROJECT_ROOT, scan_time_utc=scan_time_str)
                print(
                    "Signal maturation v19.1: "
                    f"rows={mat_status.get('rows_scored', 0)}; "
                    f"stages={mat_status.get('maturation_stage_counts', {})}; "
                    f"exec_ready={mat_status.get('execution_readiness_candidates', 0)}; "
                    f"false_maturation={mat_status.get('false_maturation_warnings', 0)}"
                )
            except Exception as exc:
                print(f"Signal maturation warning: {exc}")

        df = pd.DataFrame(candidates)
        if not df.empty:
            df = df.sort_values(["edge_score", "fill_score"], ascending=False)
        df.to_csv(OPPORTUNITIES_CSV, index=False)

        print("\n" + "=" * 80)
        print(f"Scan time UTC: {scan_time_str}")
        print(f"Active strategy: {cfg['strategy_name']}")
        print(f"Adaptive recommendation: window={adaptive_window}, odds={adaptive_odds_band}")
        print(f"Minimum edge score: {cfg.get('min_edge_score')}")
        print(f"Markets found: {counters['markets_found']}")
        print(f"Regions found: {counters.get('regions_found', {})}")
        print(f"Runners seen: {counters['runners_seen']}")
        print(f"Candidates found: {counters['candidates_found']}")
        print(f"Paper trades opened: {counters['paper_trades_opened']}")
        print(f"Rejections: {rejections}")

        if not df.empty:
            print(df.head(12).to_string(index=False))
        else:
            print("No adaptive candidates survived filters this scan.")

        return df

    finally:
        conn.close()



def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return int(default)


def _load_json_file(path: Path) -> Dict[str, Any]:
    try:
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _status_age_seconds(status: Dict[str, Any]) -> Optional[float]:
    raw = status.get("generated_utc") if isinstance(status, dict) else None
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())
    except Exception:
        return None


def resolve_v19_1_sleep_seconds(cfg: Dict[str, Any], baseline_sleep_seconds: int) -> int:
    """Resolve scanner loop sleep using v19.1 router/elasticity governance.

    v16.3 hotlist cadence remains the fallback baseline. v19.1 router/elasticity
    becomes authoritative only when its status is fresh, enabled, and not in safe
    mode. This prevents stale routing telemetry from slowing or accelerating the
    live scanner incorrectly.
    """
    baseline = max(1, _safe_int(baseline_sleep_seconds, _safe_int(cfg.get("scan_interval_seconds", 60), 60)))

    router_cfg = cfg.get("market_router_v19_1", {}) if isinstance(cfg.get("market_router_v19_1", {}), dict) else {}
    elasticity_cfg = cfg.get("cadence_elasticity_v19_1", {}) if isinstance(cfg.get("cadence_elasticity_v19_1", {}), dict) else {}

    min_sleep = max(
        1,
        _safe_int(router_cfg.get("minimum_loop_sleep_seconds", elasticity_cfg.get("min_interval_seconds", 4)), 4),
    )
    max_sleep = max(
        min_sleep,
        _safe_int(elasticity_cfg.get("max_interval_seconds", router_cfg.get("base_loop_sleep_seconds", 300)), 300),
    )
    stale_after_seconds = max(30, _safe_int(router_cfg.get("status_stale_after_seconds", 300), 300))

    if get_router_recommended_sleep_seconds is None:
        return max(min_sleep, min(max_sleep, baseline))

    status_path = PROJECT_ROOT / "Exports" / "MarketRouter_v19_1" / "market_router_status_v19_1.json"
    status = _load_json_file(status_path)
    age = _status_age_seconds(status)

    if not status:
        return max(min_sleep, min(max_sleep, baseline))
    if age is not None and age > stale_after_seconds:
        print(f"v19.1 cadence governance fallback: router status stale ({int(age)}s old); using baseline {baseline}s")
        return max(min_sleep, min(max_sleep, baseline))
    if bool(status.get("safe_mode", False)):
        print(f"v19.1 cadence governance fallback: router safe_mode=true; using baseline {baseline}s")
        return max(min_sleep, min(max_sleep, baseline))
    if not bool(status.get("enabled", True)):
        return max(min_sleep, min(max_sleep, baseline))

    try:
        governed = _safe_int(get_router_recommended_sleep_seconds(PROJECT_ROOT, baseline), baseline)
    except Exception as exc:
        print(f"v19.1 cadence governance warning: {exc}; using baseline {baseline}s")
        return max(min_sleep, min(max_sleep, baseline))

    governed = max(min_sleep, min(max_sleep, governed))
    if governed != baseline:
        print(f"v19.1 cadence governance: baseline={baseline}s, router/elasticity={governed}s, final={governed}s")
    return governed


def main():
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
        baseline_sleep_seconds = int(cfg["scan_interval_seconds"])
        if get_adaptive_sleep_seconds is not None:
            try:
                baseline_sleep_seconds = int(get_adaptive_sleep_seconds(CONFIG_FILE))
            except Exception as exc:
                print(f"Adaptive cadence warning: {exc}")

        # v19.1 Phase 3 integration: the router/elasticity layer governs the
        # final scanner sleep when fresh and healthy. v16.3 remains fallback.
        sleep_seconds = resolve_v19_1_sleep_seconds(cfg, baseline_sleep_seconds)

        print(f"Next scan in {sleep_seconds}s")
        time.sleep(max(1, sleep_seconds))


if __name__ == "__main__":
    main()
