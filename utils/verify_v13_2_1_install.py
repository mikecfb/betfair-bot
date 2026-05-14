from pathlib import Path

engine = Path('Engines/scanner_health_monitor_engine.py')
text = engine.read_text(encoding='utf-8') if engine.exists() else ''

print('v13.2.1 verifier')
print('engine_exists:', engine.exists())
print('uses_price_snapshots:', 'price_snapshots' in text)
print('uses_market_snapshots_fallback:', 'market_snapshots' in text)
print('uses_scanner_heartbeat:', 'scanner_heartbeat' in text)

if engine.exists() and 'price_snapshots' in text and 'scanner_heartbeat' in text:
    print('OK: v13.2.1 scanner health monitor installed.')
else:
    print('ERROR: v13.2.1 scanner health monitor not installed correctly.')
