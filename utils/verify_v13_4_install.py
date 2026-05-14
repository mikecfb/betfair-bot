from pathlib import Path
checks={'engine':Path('Engines/behavioural_state_engine.py').exists(),'dashboard':Path('Dashboards/behavioural_state_dashboard.py').exists(),'run_bat':Path('run_v13_4_behavioural_state_engine.bat').exists(),'dash_bat':Path('start_behavioural_state_dashboard.bat').exists()}
print('v13.4 install verification')
[print(f'{k}: {v}') for k,v in checks.items()]
print('OK: v13.4 behavioural state engine installed.' if all(checks.values()) else 'ERROR: v13.4 install incomplete.')
