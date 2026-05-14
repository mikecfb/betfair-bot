from pathlib import Path

p = Path('Engines/behaviour_stability_validation_engine.py')
text = p.read_text(encoding='utf-8') if p.exists() else ''
print('V12.9.1 install verification')
checks = {
    'engine_exists': p.exists(),
    'market_id_normalised': 'out["market_id"] = out["market_id"].astype(str).str.strip()' in text,
    'regional_market_id_normalised': 'regional["market_id"] = regional["market_id"].astype(str).str.strip()' in text,
    'version_marker': 'v12_9_1_behaviour_stability_validation' in text,
}
for k, v in checks.items():
    print(f'{k}: {v}')
if all(checks.values()):
    print('OK: v12.9.1 schema-safe stability engine is installed.')
else:
    raise SystemExit('Install check failed. The active engine was not replaced correctly.')
