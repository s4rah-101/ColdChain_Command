# Sandboxed Risk Calculation

[`risk_calculation/risk.py`](risk_calculation/risk.py) is deterministic code the agent runs in the
Daytona sandbox, so risk numbers are exact and reproducible instead of guessed by the model.
Standard library only.

**In:** JSON with the policy (from `get_policy`), raw readings from both sensors
(`get_temperature_readings` with `summary=false`), and optional `minutes_remaining`.
**Out:** JSON with minutes above 6 °C, peak, degree-minutes, sensor conflict, risk level,
risk score (0–100), projection if the truck carries on, recommendation and a one-line reason.

| Recommendation | When |
|---|---|
| `continue` | LOW |
| `move_to_cold_storage` | HIGH |
| `move_to_cold_storage_now` | HIGH now, CRITICAL if it carries on |
| `quarantine` | CRITICAL |
| `hold_and_inspect` | sensors disagree (conflict) |
| `escalate_decision_pending` | no policy, or no readings |

## Run it

```powershell
python sandbox/risk_calculation/risk.py --shipment DAI-042
```
(reads `data/coldchain.db`, for laptop testing), or pass a JSON file / stdin as the sandbox will.

## Test it

```powershell
python -m unittest sandbox/risk_calculation/test_risk.py -v
```

Checks all four scenarios against `docs/scenarios.md` using a fresh temporary database.

All thresholds are synthetic demo settings.
