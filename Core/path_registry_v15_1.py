from __future__ import annotations

from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent
CORE = ROOT / 'Core'
DASHBOARDS = ROOT / 'Dashboards'
ENGINES = ROOT / 'Engines'
EXPORTS = ROOT / 'Exports'
REPORTS = ROOT / 'Reports'
DATA = ROOT / 'Data'
LOGS = ROOT / 'Logs'
PATCHES = ROOT / 'Patches'
LAUNCHERS = ROOT / 'Launchers'
DOCS = ROOT / 'Docs'
UTILS = ROOT / 'Utils'
LEGACY_ROOT_OUTPUTS = EXPORTS / 'LegacyRootOutputs'


def ensure_platform_dirs() -> None:
    for path in [CORE, DASHBOARDS, ENGINES, EXPORTS, REPORTS, DATA, LOGS, PATCHES, LAUNCHERS, DOCS, UTILS, LEGACY_ROOT_OUTPUTS]:
        path.mkdir(parents=True, exist_ok=True)


def first_existing(*relative_or_absolute: str | Path) -> Path | None:
    """Return the first path that exists, searching root and the v15.1 legacy output folder.

    This lets new dashboards read clean locations while remaining compatible with older
    root-level output names during migration. Yes, compatibility is ugly. So are fossils.
    """
    for candidate in relative_or_absolute:
        p = Path(candidate)
        if not p.is_absolute():
            p = ROOT / p
        if p.exists():
            return p
        legacy = LEGACY_ROOT_OUTPUTS / Path(candidate).name
        if legacy.exists():
            return legacy
    return None


def output_path(filename: str, category: str = 'exports') -> Path:
    ensure_platform_dirs()
    if category == 'report':
        return REPORTS / filename
    if category == 'data':
        return DATA / filename
    if category == 'log':
        return LOGS / filename
    return EXPORTS / filename
