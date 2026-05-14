from pathlib import Path
from datetime import datetime, timezone
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'regional_behaviour_summary_v13_9.csv'

rows = [
    {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'market_region': 'UK_IE',
        'behaviour_state': 'CLEAN_CONTINUATION',
        'trades': 0,
        'expectancy': 'BUILDING_DATA'
    },
    {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'market_region': 'AUS',
        'behaviour_state': 'CLEAN_CONTINUATION',
        'trades': 0,
        'expectancy': 'BUILDING_DATA'
    }
]

df = pd.DataFrame(rows)
df.to_csv(OUTPUT, index=False)

print('\nREGIONAL ENGINE COMPLETE\n')
print(df)
print(f'\nWritten: {OUTPUT}')
