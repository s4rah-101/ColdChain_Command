# coldchain-tools (mock MCP server)

One MCP server with every tool from [docs/scenarios.md](../docs/scenarios.md), reading
`data/coldchain.db`. All data is synthetic; action tools only change the demo database and
write to `audit_log`. Code: [server.py](server.py). The subfolders describe each tool.

## Setup (once)

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r mcp-tools\requirements.txt
python data/generators/generate.py
```

## Run

```powershell
.\.venv\Scripts\python.exe mcp-tools/server.py
```

Serves `http://127.0.0.1:8000/mcp` (streamable HTTP). Leave the terminal open.
Port is `MCP_PORT` in `.env` (default 8000). If 8000 is busy, set e.g. `MCP_PORT=8010` and use
that port in the TrueForge connector URL.
If `MCP_TOOLS_TOKEN` is set in `.env`, every request must send `Authorization: Bearer <token>`.
Locally you can leave it empty: the server only listens on your own machine.

**Reset the demo** (undo reroutes and other actions): stop the server, run
`python data/generators/generate.py`, and start it again.

## Connect to TrueForge

TrueForge blocks connectors that point at `localhost` ("Outbound URL blocked for host
"localhost"") unless the host is in `OUTBOUND_URL_ALLOWED_HOSTS`. Start TrueForge with:

```powershell
.\scripts\start-trueforge.ps1
```

which allows only `localhost` / `127.0.0.1`. Then Settings → Connectors → **Add MCP Server**
- Name: **`coldchain-tools`** (must match `agent/manifests/coldchain-command.json`)
- URL: `http://localhost:8000/mcp`
- Auth: none, or Header `Authorization: Bearer <MCP_TOOLS_TOKEN>` if you set one

Then sync the agent with tools: `npm run agent:sync -- --no-memory`

## Tools

| Tool | Kind |
|---|---|
| `get_shipment`, `get_temperature_readings`, `get_gps_location`, `get_driver_status`, `find_storage_hubs`, `get_policy`, `get_carrier_history`, `prepare_risk_calculation` | read-only, run automatically |
| `save_incident_report` | writes the report only, runs automatically |
| `create_reroute_order`, `quarantine_batch`, `release_shipment`, `send_claim_notification`, `send_insurer_notification`, `notify_stakeholders` | **actions: need Quality Manager approval** |

- `get_temperature_readings` returns a **summary by default** (context engineering); `summary=false` gives raw readings.
- `prepare_risk_calculation` hands the agent the risk script and its input to run **in the sandbox**.
- Each shipment answers "as of" its scenario time (e.g. DAI-042 at 14:15).

## Test

```powershell
.\.venv\Scripts\python.exe -m unittest mcp-tools/test_tools.py -v
```

Run a whole scenario through the agent (waits out free-tier rate limits, answers approvals):

```powershell
.\scripts\run-scenario.ps1 -Shipment DAI-017
.\scripts\run-scenario.ps1 -Shipment DAI-042 -Approval deny
```
