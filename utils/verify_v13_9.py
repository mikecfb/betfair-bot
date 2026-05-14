from pathlib import Path
ROOT = Path(__file__).resolve().parent
required = [
    'Engines/regional_behaviour_engine_v13_9.py',
    'Dashboards/research_command_centre_v13_9.py',
]
print('\nVERIFYING V13.9 INSTALLATION\n')
missing = []
for rel in required:
    p = ROOT / rel
    if p.exists():
        print(f'[OK] {rel}')
    else:
        print(f'[MISSING] {rel}')
        missing.append(rel)
if missing:
    raise SystemExit(1)
print('\nV13.9 VERIFIED SUCCESSFULLY\n')
