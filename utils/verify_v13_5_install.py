from pathlib import Path
checks={'engine':Path('Engines/behavioural_response_simulator.py').exists(),'dashboard':Path('Dashboards/behavioural_response_dashboard.py').exists(),'run_bat':Path('run_v13_5_behavioural_response_simulator.bat').exists(),'dash_bat':Path('start_behavioural_response_dashboard.bat').exists()}
print('v13.5 install verification')
for k,v in checks.items(): print(f'{k}: {v}')
print('OK: v13.5 behavioural response simulator installed.' if all(checks.values()) else 'ERROR: v13.5 install incomplete.')
