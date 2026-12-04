# ColdChain Command

> ColdChain Command detects risky temperature excursions in dairy shipments, verifies evidence across logistics systems, recommends a safe recovery plan, and requires a human Quality Manager to approve any quarantine, reroute, or claim action.

**Track:** Agentic AI & Automation (Code Relay 5.0, IIT Bhubaneswar)

> ⚠️ This is an operational-assistance prototype. It does not make final food-safety decisions. All data and thresholds are synthetic demo settings.

## Repository layout

| Folder | Contents |
|---|---|
| `frontend/` | React + Vite dashboard |
| `backend/` | API serving tools, data, approvals and audit log |
| `mcp-tools/` | Mock MCP tools (telemetry, GPS, driver fallback, hubs, SOP, carrier history, notifications) |
| `agent/` | Orchestrator, sub-agent specs, safety rules, output schemas, memory |
| `data/` | Synthetic data schema, fixtures and generators |
| `sandbox/` | Deterministic risk-calculation code |
| `docs/` | Architecture, failure drill, Agent Card, demo script, pitch |

## Demo scenarios

1. **DAI-042 (hero):** excursion + GPS outage → driver fallback → reroute recommended → Quality Manager approval
2. **Low-risk:** short excursion, valid GPS → continue
3. **Sensor conflict:** sensors disagree → no release, manual inspection requested

## TrueForge capabilities

Tool Approval · Sub-agents · Memory · Context Engineering · MCP Tools & Skills · Sandboxed Code

## Setup

The team shares one TrueForge instance hosted on Railway, with Okta login. The agent is defined in `agent/` and pushed to TrueForge with `npm run agent:sync`. See [docs/shared-trueforge-setup.md](docs/shared-trueforge-setup.md).

Copy `.env.example` to `.env` and fill in your own values. Never commit keys, tokens, `.env`, local databases or TrueForge local data.
