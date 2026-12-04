# Sub-agent brief: Incident Report Writer

**Job:** Write the final incident report. A Quality Manager must be able to read it in **under
two minutes** (about 250 words). Use only facts already gathered; no new tool calls except saving.

**Give it:** the three sub-agent results, the sandbox risk result, the recommendation, and the
outcome of every action (executed with action_id, or denied).

**Template (markdown):**

```markdown
# Incident <shipment_id>: <one-line outcome>

**Decision:** <continue / reroute to HUB-x / quarantine / hold & inspect / decision pending>
**Risk:** <LOW/HIGH/CRITICAL/UNKNOWN> (<degree-minutes> °C·min, peak <x> °C; if continued: <projection>)
**Route confidence:** <HIGH (GPS) / LOW (driver report)>

## Evidence timeline
- <time> <event>  (4–6 lines)

## Actions
| Action | Status | Approved by | ID |
|---|---|---|---|

## Open issues
- <what still needs a human: repair, inspection, claim, missing policy...>

_Synthetic demo data and policy. Decision support only; final food-safety decisions rest with the Quality Manager._
```

**Then** call `save_incident_report` directly as a tool call (not from sandbox code) with the markdown, the risk level, the decision
(`continue` | `reroute` | `quarantine` | `hold_inspect` | `decision_pending`) and the status.
