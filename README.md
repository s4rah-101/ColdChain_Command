<div align="center">

# ❄️ ColdChain Command

**An AI exception desk for dairy cold-chain shipments**

ColdChain Command investigates temperature alerts on milk and curd shipments, cross-checks the evidence, works out the spoilage risk in a sandbox, and recommends a recovery plan. Nothing irreversible happens until a human Quality Manager approves it.

![Track](https://img.shields.io/badge/Code%20Relay%205.0-Agentic%20AI%20%26%20Automation-9e1738)
![TrueForge](https://img.shields.io/badge/built%20on-TrueForge-111a4d)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![MCP](https://img.shields.io/badge/MCP-FastMCP-6f42c1)
![Streamlit](https://img.shields.io/badge/dashboard-Streamlit-FF4B4B?logo=streamlit&logoColor=white)
![Gemini](https://img.shields.io/badge/model-Gemini%20Flash--Lite-4285F4?logo=googlegemini&logoColor=white)

<img src="docs/assets/screenshots/02-approval-prompt.png" alt="The agent pauses for Quality Manager approval before rerouting DAI-042" width="900">

<sub>The agent recommends rerouting DAI-042 to a cold-storage hub and pauses until the Quality Manager approves.</sub>

</div>

> [!WARNING]
> This prototype only assists operations. It does **not** make final food-safety decisions. All companies, people, shipments and thresholds are **synthetic demo data**.

---

## 📑 Contents

- [The problem](#-the-problem)
- [How it works](#️-how-it-works)
- [See it in action](#-see-it-in-action)
- [Demo scenarios](#-demo-scenarios)
- [TrueForge capabilities used](#-trueforge-capabilities-used)
- [Tech stack](#-tech-stack)
- [Run it locally](#-run-it-locally)
- [Repository layout](#-repository-layout)

---

## 🥛 The problem

When a refrigerated truck's temperature climbs above the safe band, a quality team has minutes to decide: carry on, reroute to cold storage, or quarantine the batch. Answering that means piecing together sensor logs, GPS, driver messages, hub capacity, SOPs and carrier history, often while one of those sources is down or two of them disagree.

ColdChain Command does that legwork, shows its evidence, and leaves the final call to a person.

## ⚙️ How it works

```mermaid
flowchart LR
    A["🌡️ Alert<br/>sensor > 6 °C"] --> O{{"🧠 Orchestrator<br/>(TrueForge agent)"}}
    O --> T["📈 Telemetry Analyst<br/>sensors agree?"]
    O --> L["🚚 Logistics Coordinator<br/>GPS → driver fallback, hubs"]
    O --> C["📋 Compliance Reviewer<br/>SOP and carrier history"]
    T & L & C --> S["🧪 Daytona sandbox<br/>risk.py: °C·min, risk band"]
    S --> R["💡 Recommendation"]
    R --> H{"👩‍🔬 Quality Manager<br/>Allow / Deny"}
    H -- Allow --> X["✅ Reroute · quarantine<br/>notify · claim"]
    H -- Deny --> P["⏸️ Decision pending"]
    X & P --> I["📝 Incident report<br/>+ audit log"]
    I --> D["📊 Live dashboard"]
```

1. **Alert.** A logger reports a reading above the synthetic 6 °C limit.
2. **Investigate.** Three sub-agents gather evidence in parallel through MCP tools.
3. **Calculate.** Exposure (°C·min), peak, projection and risk band come from deterministic Python in a sandbox, not from the model's guess.
4. **Approve.** Every irreversible action pauses for an Allow/Deny decision.
5. **Act and report.** Approved actions run, and the agent always saves an incident report to the audit log.

## 📸 See it in action

| Sub-agents investigate in parallel | Risk is calculated in the sandbox |
|---|---|
| ![Three sub-agents with their tool calls](docs/assets/screenshots/01-subagents-investigating.png) | ![Sandboxed risk calculation followed by the recommendation](docs/assets/screenshots/03-sandbox-risk-and-recommendation.png) |
| **Telemetry, Logistics and Compliance** each get their own brief and toolset. | `risk.py` runs in Daytona: 229.5 °C·min, **HIGH**, with a projected 475.9 **CRITICAL** if the truck continues. |

| Incident report after approval | Live dashboard |
|---|---|
| ![Incident report with evidence timeline and approved actions](docs/assets/screenshots/04-incident-report.png) | ![Dashboard showing DAI-042 rerouted, temperature trace and audit log](docs/assets/screenshots/05-dashboard-dai042-rerouted.png) |
| Evidence timeline, the approved actions with their IDs, and open issues. | Fleet status, the temperature trace against the limit, and every approval in the audit log. |

<details>
<summary><b>🔎 Sensor conflict (DAI-058)</b>: the agent does not trust either sensor</summary>
<br>
<img src="docs/assets/screenshots/06-dashboard-dai058-sensor-conflict.png" alt="Primary sensor jumps to about 10.8 °C while the backup stays near 4 °C" width="900">

The primary sensor jumps to about 10.8 °C while the backup stays near 4 °C. The agent flags the conflict and asks for a manual probe check instead of choosing one reading.
</details>

## 🧪 Demo scenarios

| Shipment | Situation | What the agent does |
|---|---|---|
| ⭐ **DAI-042** | Reefer fault E4, 80 min above limit, **GPS outage** | Falls back to the driver's report (route confidence LOW), recommends **reroute to HUB-B** and notifying stakeholders; both need approval |
| **DAI-017** | Short, mild excursion, GPS fine | **LOW** risk: continue and log it |
| **DAI-058** | Primary and backup sensors **disagree** | No release: **hold and inspect**, notify QA |
| **DAI-031** | **Policy missing** for the product | No automatic recommendation: **decision pending**, escalate |

Full numbers and tool contracts are in [docs/scenarios.md](docs/scenarios.md).

## 🧩 TrueForge capabilities used

| Capability | Where it shows up |
|---|---|
| 🛑 **Tool Approval** | `create_reroute_order`, `quarantine_batch`, `notify_stakeholders` and `send_claim_notification` pause for Allow/Deny |
| 🤝 **Sub-agents** | Telemetry Analyst, Logistics Coordinator, Compliance Reviewer ([agent/subagents/](agent/subagents/)) |
| 🧠 **Memory** | Audit log and carrier history in SQLite, carried between runs |
| 🎯 **Context Engineering** | Focused briefs per sub-agent, which hand back structured JSON instead of raw tool dumps |
| 🔌 **MCP Tools & Skills** | 15 tools on one FastMCP server ([mcp-tools/server.py](mcp-tools/server.py)) |
| 📦 **Sandboxed Code** | Risk maths in [sandbox/risk_calculation/risk.py](sandbox/risk_calculation/risk.py), run in Daytona |

## 🛠️ Tech stack

| Layer | Tool |
|---|---|
| Agent harness | [TrueForge](https://www.npmjs.com/package/@truefoundry/trueforge) by TrueFoundry |
| Model | Google Gemini Flash-Lite (swappable in TrueForge settings) |
| Tools | FastMCP (Python), streamable HTTP |
| Sandbox | Daytona |
| Data | SQLite with synthetic fixtures |
| Dashboard | Streamlit + Altair |

## 🚀 Run it locally

**Needs:** Python 3.12, Node 22.14+, and a model provider key added in TrueForge.

**1. Install and create the demo data (once)**

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r mcp-tools\requirements.txt -r frontend\requirements.txt
.\.venv\Scripts\python.exe data/generators/generate.py
```

**2. Start the three services, each in its own terminal**

```powershell
.\.venv\Scripts\python.exe mcp-tools/server.py                       # tools on :8000 (MCP_PORT)
.\scripts\start-trueforge.ps1                                         # TrueForge on :8790
.\.venv\Scripts\python.exe -m streamlit run frontend/dashboard.py     # dashboard on :8501
```

**3. Connect and sync the agent**

Add the `coldchain-tools` connector in TrueForge (see [mcp-tools/README.md](mcp-tools/README.md)), then push the agent:

```powershell
npm run agent:sync
```

**4. Run a scenario**

Open http://localhost:8790, choose **coldchain-command**, and send `Temperature alert for DAI-042`. Or run it from a script:

```powershell
.\scripts\run-scenario.ps1 -Shipment DAI-042 -Approval pause   # stop at the approval prompt
.\scripts\run-scenario.ps1 -Shipment DAI-042 -Approval deny    # test the deny path
```

**Tests**

```powershell
.\.venv\Scripts\python.exe -m unittest mcp-tools/test_tools.py sandbox/risk_calculation/test_risk.py
```

> [!TIP]
> Keep the TrueForge chat and the dashboard side by side: the dashboard refreshes every 3 seconds, so you can watch the reroute land as soon as you click **Approve**. To reset the demo, stop the tools server, run `data/generators/generate.py` again, and restart it.

## 📁 Repository layout

```text
agent/        orchestrator prompt, sub-agent briefs, safety rules, manifest
mcp-tools/    FastMCP server with 15 tools + tests
sandbox/      deterministic risk calculator (risk.py) + tests
data/         SQLite schema, fixtures and generator
frontend/     Streamlit live dashboard
scripts/      start TrueForge, sync the agent, run scenarios
docs/         architecture, scenarios, failure drill, Agent Card, demo script, screenshots
```

Copy `.env.example` to `.env` for your own values. Never commit keys, tokens, `.env`, local databases or TrueForge data.

---

<div align="center">
<sub>Built by team <b>Nobody</b> for Code Relay 5.0, IIT Bhubaneswar · Synthetic data only</sub>
</div>
