from pathlib import Path
p = Path('Engines/behaviour_candidate_diagnostics_engine.py')
if not p.exists():
    raise SystemExit('Missing Engines/behaviour_candidate_diagnostics_engine.py')
s = p.read_text(encoding='utf-8', errors='replace')
checks = {
    'schema_safe_marker': 'v12.5.2 defensive schema support' in s or 'v12.5.1 defensive schema support' in s,
    'ensure_acceleration_ticks': '"acceleration_ticks": 0.0' in s,
    'ensure_columns_call': 'df = ensure_columns(df' in s,
}
print('V12.5.2 install verification')
for k, v in checks.items():
    print(f'{k}: {v}')
if not all(checks.values()):
    raise SystemExit('Install check failed: active engine file is still old or incomplete.')
print('OK: schema-safe diagnostics engine is installed.')
