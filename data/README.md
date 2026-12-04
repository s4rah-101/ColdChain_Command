# Synthetic Data

Tables: `shipments`, `temperature_readings`, `route_events`, `storage_hubs`, `policies`, `carrier_history`, `incidents`, `audit_log`.

- `schema/`: SQLite schema
- `fixtures/scenarios/`: DAI-042 (hero), low-risk, sensor-conflict
- `generators/`: scripts that generate the synthetic data

Local `.db` files are not committed.

## Build the database

```powershell
python data/generators/generate.py
```

Creates `data/coldchain.db` (overwrites it) and prints a check table: minutes above 6 °C, peak,
degree-minutes and sensor disagreement for every shipment. Compare it with `docs/scenarios.md`.
Uses only Python's standard library, and gives identical data on every run (fixed random seed).

Each shipment has an `as_of` time: the simulated "now" the tools should answer for.
