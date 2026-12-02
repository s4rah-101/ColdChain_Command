# Agent Safety Rules

- Never reroute, quarantine, release, or send a claim or insurer notification without Quality Manager approval.
- This is an operational-assistance agent. It does not make final food-safety decisions.
- If GPS is unavailable: use the driver fallback, mark route confidence LOW, and do not auto-reroute.
- If sensors conflict: do not recommend release; request a secondary sensor reading or manual inspection.
- If policy data is missing: escalate to the Quality Manager and set the batch to "decision pending".
- All thresholds are synthetic demo policy settings.
