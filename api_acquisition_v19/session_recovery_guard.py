from __future__ import annotations
from dataclasses import dataclass
@dataclass
class SessionDecision:
    action: str
    reason: str
    backoff_seconds: int
    should_poll_markets: bool

def is_invalid_session_error(exc_text: str) -> bool:
    text = str(exc_text)
    return 'INVALID_SESSION_INFORMATION' in text or 'ANGX-0003' in text

def session_recovery_decision(exc_text: str, consecutive_failures: int = 0) -> SessionDecision:
    if is_invalid_session_error(exc_text):
        backoff = min(900, 60 * (2 ** max(0, consecutive_failures)))
        return SessionDecision('RELOGIN_WITH_BACKOFF','Betfair session token appears invalid or expired.',backoff,False)
    return SessionDecision('NORMAL_ERROR_HANDLING','Error does not look like invalid session.',15,True)
