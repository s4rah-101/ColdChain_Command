# Orchestrator

Coordinates the sub-agents for one temperature-alert event.

1. Receive the temperature alert
2. Telemetry Analyst: review sensor history, build evidence timeline
3. Logistics Coordinator: GPS (falls back to driver status), ETA, hub capacity
4. Compliance Reviewer: synthetic SOP and shipment rules
5. Sandboxed risk calculation
6. Recommend: continue / reroute / quarantine
7. **Stop and wait for Quality Manager approval**
8. Execute only the approved mock action
9. Incident Report Writer: report + audit trail
