from __future__ import annotations

from functools import lru_cache
from typing import Optional

# Official Betfair odds ladder.
# Centralised so the scanner, validators, backtesters and dashboards all agree.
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
TICKS = sorted(set(x for x in TICKS if 1.01 <= x <= 1000.0))
TICK_LOOKUP = {price: idx for idx, price in enumerate(TICKS)}


@lru_cache(maxsize=4096)
def nearest_tick(price: float) -> float:
    """Return the closest valid Betfair tick for a price."""
    return min(TICKS, key=lambda t: abs(t - float(price)))


@lru_cache(maxsize=4096)
def tick_index(price: float) -> int:
    """Return the Betfair tick ladder index for a price."""
    return TICK_LOOKUP[nearest_tick(float(price))]


def ticks_between(a: float, b: float) -> int:
    """Absolute tick distance between two odds prices."""
    return abs(tick_index(float(a)) - tick_index(float(b)))


def ticks_moved(entry: float, later: float) -> int:
    """
    Signed favourable movement from entry to later price.
    Positive = shortened, negative = drifted.
    """
    return tick_index(float(entry)) - tick_index(float(later))


def move_ticks(price: float, ticks: int, direction: str) -> Optional[float]:
    """
    Move a price up/down the Betfair tick ladder.
    direction='down' means shorter odds. direction='up' means drifting odds.
    """
    idx = tick_index(float(price))
    new_idx = idx - int(ticks) if direction == "down" else idx + int(ticks)
    if 0 <= new_idx < len(TICKS):
        return TICKS[new_idx]
    return None
