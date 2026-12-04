# Frontend: live demo dashboard (Streamlit)

[dashboard.py](dashboard.py) is a read-only view of `data/coldchain.db` that refreshes every
3 seconds, so it updates while the agent runs in TrueForge:

- **Fleet overview:** each shipment's status, plus the risk and decision from its latest incident
- **Temperature trace:** primary vs backup sensor against the policy limit (a sensor conflict
  shows up as two diverging lines)
- **Actions & approvals:** the audit log: alerts, approved actions with their IDs, saved reports
- **Incident report:** the markdown report the agent saved

## Setup (once)

```powershell
.\.venv\Scripts\python.exe -m pip install -r frontend\requirements.txt
```

## Run (from the repo root)

```powershell
.\.venv\Scripts\python.exe -m streamlit run frontend/dashboard.py
```

Opens http://localhost:8501. For the demo, keep the dashboard and the TrueForge chat side by side.
