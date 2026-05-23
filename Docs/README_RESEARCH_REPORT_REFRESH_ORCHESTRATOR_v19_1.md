# Research Report Refresh Orchestrator v19.1

## Purpose

Adds safe refresh control for research reports only.

This patched version fixes the dashboard timeout problem permanently by using asynchronous refresh starts:

- dashboard buttons start a background refresh job with `--start`
- the dashboard returns immediately
- the orchestrator writes status/history/error files
- the dashboard reads those files instead of waiting for long subprocesses
- a lock file prevents duplicate overlapping refreshes

In other words, the button no longer stares at a 20-minute subprocess until Streamlit has a crisis.

## Safety Position

Research-only:

- no live betting
- no Betfair API calls from the orchestrator
- no order placement
- no scanner changes
- no cadence changes
- no strategy config changes
- no DB schema changes
- no production trade-table writes
- no background service installation

The orchestrator only runs approved local report runner scripts with safe arguments such as `--once`.

## Files

```text
Tools/research_report_refresh_orchestrator_v19_1.py
Dashboards/research_report_refresh_dashboard_v19_1.py
run_research_report_refresh_orchestrator_v19_1.py
Launch_Research_Report_Refresh_Orchestrator_v19_1.bat
Verify_Research_Report_Refresh_Orchestrator_v19_1.py
Docs/README_RESEARCH_REPORT_REFRESH_ORCHESTRATOR_v19_1.md
TEST_RESULTS_RESEARCH_REPORT_REFRESH_ORCHESTRATOR_v19_1.txt
```

## Outputs

```text
Exports/ResearchReportRefreshOrchestrator_v19_1/refresh_status_v19_1.json
Exports/ResearchReportRefreshOrchestrator_v19_1/refresh_async_job_v19_1.json
Exports/ResearchReportRefreshOrchestrator_v19_1/refresh_history_v19_1.csv
Exports/ResearchReportRefreshOrchestrator_v19_1/refresh_last_run_v19_1.json
Exports/ResearchReportRefreshOrchestrator_v19_1/refresh_errors_v19_1.csv
Exports/ResearchReportRefreshOrchestrator_v19_1/refresh_plain_english_report_v19_1.md
Exports/ResearchReportRefreshOrchestrator_v19_1/refresh_orchestrator.lock
```

## Commands

Verify:

```powershell
python Verify_Research_Report_Refresh_Orchestrator_v19_1.py
```

Write status only:

```powershell
python run_research_report_refresh_orchestrator_v19_1.py --status
```

Start stale refresh asynchronously:

```powershell
python run_research_report_refresh_orchestrator_v19_1.py --start stale
```

Start all reports asynchronously:

```powershell
python run_research_report_refresh_orchestrator_v19_1.py --start all
```

Run synchronously from terminal, if wanted:

```powershell
python run_research_report_refresh_orchestrator_v19_1.py --refresh stale
```

Dashboard:

```powershell
streamlit run Dashboards/research_report_refresh_dashboard_v19_1.py --server.port 8526
```

## Dashboard Behaviour

Buttons are now non-blocking.

When you press a refresh button:

1. the dashboard calls the runner with `--start`
2. the runner launches a normal background Python process
3. the dashboard returns immediately
4. the lock file indicates that a refresh is running
5. results appear when the worker finishes

If a lock exists, buttons are disabled. This prevents duplicate refresh jobs from trampling over each other like startled goats.

## Approved Refresh Order

Refresh All runs in this order:

1. Live Shadow Paper Trader
2. Selectivity Governance Refinement
3. AUS Region Comparative Intelligence
4. Portfolio Intelligence Centre, if available
5. Observation Control Centre

Observation runs last so it sees the latest outputs.

## Normal Usage

Use the dashboard.

- Press `Refresh Stale Reports`
- Wait for the `Running` indicator to return to `NO`
- Press `Reload Page`
- Review history, errors and freshness

For unattended monitoring, run watch mode explicitly:

```powershell
python run_research_report_refresh_orchestrator_v19_1.py --watch --interval 300 --stale-only
```

This is not installed as a service. It stops with Ctrl+C.

## Known Limitations

- Background jobs still take as long as the underlying report scripts take.
- If Python is force-killed, a stale lock file may remain. Remove only after confirming no refresh process is running.
- This does not make slow reports faster. It makes the dashboard stop waiting for them like a doomed receptionist.

## Rollback

Restore the previous dashboard and orchestrator from your prior zip/package or Git commit. This patch is additive/replacement only for the refresh orchestrator files.


## Permanent Lock / UK Time Fix

This patch fixes two operational issues:

1. **UK local time display**
   The dashboard now shows current UK local time and converts generated/started/finished UTC fields into UK local display fields where practical. In summer this will show BST; in winter it will show GMT. This is deliberate because the operational question is local UK time, not raw UTC.

2. **Stale lock recovery**
   The previous async dashboard could remain disabled if a refresh process ended badly and left `refresh_orchestrator.lock` behind. The orchestrator now checks whether the lock PID is still running. If the process is dead or the lock is older than the stale-lock threshold, the lock is treated as stale and can be cleared safely.

Dashboard controls added:

- **Clear Stale Lock Safely**: only clears the lock if the PID is not running or the lock is stale.
- **Force Clear Lock**: emergency option. Use only after checking no refresh process is actually running.

Recommended recovery if the dashboard looks frozen:

```powershell
python run_research_report_refresh_orchestrator_v19_1.py --status
python run_research_report_refresh_orchestrator_v19_1.py --clear-stale-lock
```

Then reload the dashboard.

## Lifecycle State Fix Notes

This patch fixes the stale RUNNING display bug.

Previous behaviour:

```text
ASYNC_REFRESH_START stayed visible after the background process exited.
The dashboard could therefore show Running = YES even when the PID no longer existed.
```

New behaviour:

- the orchestrator interprets PID and lock state as the source of truth
- completed refresh runs write `ASYNC_REFRESH_COMPLETE` or `ASYNC_REFRESH_FAILED`
- stale launch records are labelled `ENDED_WITHOUT_COMPLETION_MARKER` and treated as not running
- dashboard buttons are disabled only when a real PID/lock indicates a running job
- Portfolio Intelligence is excluded from `Refresh All` and `Refresh Stale Reports` until it has a true short-lived export mode

## Normal Use

Recommended daily flow:

```powershell
python run_research_report_refresh_orchestrator_v19_1.py --status
streamlit run Dashboards/research_report_refresh_dashboard_v19_1.py --server.port 8526
```

Use the dashboard to start `Refresh Stale Reports`. The dashboard should return immediately, then update status on reload.

If a job is shown as ended without completion marker, it is no longer treated as running. This is a warning about lifecycle logging, not evidence that the research reports are invalid.
