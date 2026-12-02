# Architecture

```text
React / Vite Dashboard
    ├── Control Tower
    ├── Temperature Evidence Timeline
    ├── Approval Queue
    └── Final Incident Report
        |
TrueForge Agent Orchestrator
    ├── Telemetry sub-agent
    ├── Logistics sub-agent
    ├── Compliance sub-agent
    └── Report sub-agent
        |
Mock MCP Tools / Backend
    ├── Sensor telemetry
    ├── GPS / route
    ├── Driver fallback
    ├── Cold-storage hub capacity
    ├── SOP / policy lookup
    ├── Carrier-history memory
    └── Notification / action
        |
Sandboxed risk-calculation code
```
