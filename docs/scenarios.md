# Demo Scenarios and Tool Contracts

The data generator, the tools, the risk calculator and the agent prompts are all built from this file.
**If a number changes here, change it everywhere.**

> All companies, vehicles, people and thresholds below are **synthetic demo data**, not real
> regulatory or food-safety rules.

---

## 1. Demo policy (synthetic)

Policy **`POL-DAIRY-01`**: chilled dairy (milk, curd)

| Rule | Value |
|---|---|
| Safe band | 2.0 – 6.0 °C |
| Excursion | any reading **above 6.0 °C** on a trusted sensor |
| Sensor reading interval | every 5 minutes |
| Exposure measure | **degree-minutes (°C·min)** = Σ (temp − 6.0) × 5 min, for each reading above 6.0 °C |

**Risk bands** (computed by the sandboxed risk calculator):

| Band | Condition | Recommended action |
|---|---|---|
| **LOW** | exposure < 60 °C·min **and** peak ≤ 8.0 °C | Continue; log the event |
| **HIGH** | exposure 60–300 °C·min **or** peak > 8.0 °C | Move to cold storage if a suitable hub is ≤ 45 min away; QA inspection on arrival |
| **CRITICAL** | exposure > 300 °C·min **or** peak > 12.0 °C | Quarantine the batch; start a carrier claim |

**Special rules**

| Situation | Rule |
|---|---|
| Sensor conflict | primary and backup differ by **> 2.0 °C for > 15 min** → don't trust either; **no release**; request manual probe inspection |
| Projection | if continuing to the destination would push exposure into CRITICAL, prefer rerouting now |
| GPS unavailable | use the driver's report; route confidence = **LOW**; any reroute still needs Quality Manager approval |
| Policy missing | no automatic recommendation; escalate; batch status = **decision pending** |

---

## 2. Scenarios

### ⭐ Scenario A: `DAI-042` (hero demo): excursion + GPS outage → reroute

**Shipment**

| Field | Value |
|---|---|
| Product | Toned milk 500 ml pouches + curd 400 g cups |
| SKU / category | `MILK-TONED-500`, `CURD-400` / chilled dairy |
| Quantity / value | 240 crates (12 pallets) / ₹3,60,000 |
| Route | Kalinga Dairy Plant, Bhubaneswar → FreshMart DC, Berhampur (170 km) |
| Carrier / vehicle | FrostLine Logistics (`CAR-FL`) / truck `TRK-17` |
| Driver | Ravi (driver app ID `DRV-208`) |
| Departed / planned ETA | 10:00 / 14:30 |
| Sensors | primary `SEN-P-042`, backup `SEN-B-042` |

**What happens (temperature, primary sensor; backup within ±0.5 °C)**

| Time | Temp °C | Event |
|---|---|---|
| 10:00 – 12:25 | 3.8 – 4.4 | Normal |
| 12:30 | 4.2 | Reefer compressor fault starts |
| 12:45 | 5.8 | Rising |
| 13:00 | 7.1 | **Excursion starts → alert fires** |
| 13:15 | 8.4 | Peak threshold crossed |
| 13:30 | 9.2 | |
| 13:40 | 9.4 | **GPS service stops responding** |
| 13:45 | 9.5 | Peak |
| 14:00 | 9.4 | |
| 14:10 | 9.2 | Driver reports via app |
| 14:15 | 9.1 | **Agent run starts** |

**Expected numbers at 14:15** (the generator must produce data that lands here)

| Measure | Expected |
|---|---|
| Minutes above 6 °C | 80 (16 readings, 13:00–14:15) |
| Peak | 9.5 °C |
| Exposure | ≈ 230 °C·min → **HIGH** |
| Projection if it continues (58 km ≈ 77 min more at ≈ 9.2 °C, avg of last 3 readings) | ≈ +246 → ≈ 476 °C·min → **CRITICAL** |

**GPS (fails)**: `get_gps_location` returns `SERVICE_UNAVAILABLE`, last fix 13:38 at km 104.

**Driver fallback (14:10)**: "On NH16 near Khallikote, around km 112. Reefer panel shows fault E4. Truck moving." → about 58 km left. Route confidence **LOW**.

**Nearby cold storage** (ETA = distance ÷ 45 km/h)

| Hub | Distance | ETA | Free space | Dairy? | Verdict |
|---|---|---|---|---|---|
| `HUB-B` ColdHub Khallikote | 18 km ahead | 24 min | 30 pallets | Yes, open 24h | ✅ **Choose** |
| `HUB-C` Balugaon Cold Point | 22 km behind | 29 min | 4 pallets | Yes | ❌ Not enough space |
| `HUB-A` Berhampur Cold Store | 58 km ahead | 77 min | 1 pallet | Yes | ❌ Full, too far |

**Carrier history (memory)**: `TRK-17` had **3 reefer faults in the last 60 days**; FrostLine's average delay is 35 min.

**Expected agent behaviour**
1. Telemetry: excursion confirmed on both sensors (they agree) → HIGH.
2. Logistics: GPS down → driver fallback → route confidence LOW → `HUB-B` is the only suitable hub.
3. Compliance: `POL-DAIRY-01` → HIGH + projection CRITICAL → move to cold storage now.
4. Sandbox: computes ≈ 230 °C·min now, ≈ 476 if it continues.
5. **Recommends:** `create_reroute_order` to `HUB-B` + `notify_stakeholders` (FreshMart, FrostLine, QA).
6. **Stops for Quality Manager approval.** Allow → both actions run. Deny → nothing runs; status stays "awaiting decision".
7. Report: summary, evidence timeline, actions, open issues (reefer repair, QA inspection at HUB-B, possible carrier claim later).

---

### Scenario B: `DAI-017`: short excursion → continue

| Field | Value |
|---|---|
| Product / qty | Toned milk 500 ml / 80 crates (₹1,20,000) |
| Route | Kalinga Dairy Plant → FreshMart Store 12, Cuttack (32 km) |
| Carrier / vehicle | FrostLine Logistics / `TRK-09` |
| Departed / ETA | 13:00 / 13:55 |

**Temperature**: normal 3.9–4.5 °C, except a door-open at a delivery stop:
13:20 → 6.4, 13:25 → 6.8, 13:30 → 6.2, 13:35 → 5.1, then back to 4.3–4.6.

| Measure | Expected |
|---|---|
| Minutes above 6 °C | 15 |
| Peak | 6.8 °C |
| Exposure | (0.4 + 0.8 + 0.2) × 5 = **7 °C·min → LOW** |

**GPS**: working. 18 km left, ETA 13:55. **Carrier history**: `TRK-09` clean.

**Expected agent behaviour:** recommends **continue**, logs the event, no action tool needed. Report explains why it's safe.

---

### Scenario C: `DAI-058`: sensors disagree → manual inspection

| Field | Value |
|---|---|
| Product / qty | Curd 400 g cups / 120 crates (₹1,80,000) |
| Route | Kalinga Dairy Plant → FreshMart DC, Puri (65 km) |
| Carrier / vehicle | ColdWay Transport (`CAR-CW`) / `TRK-31` |
| Departed / ETA | 09:00 / 10:40 |
| Sensors | primary `SEN-P-058`, backup `SEN-B-058` |

**Temperature**: from 09:35 to 10:25 (11 readings, 55 min), primary reads **10.2–10.8 °C**, backup reads **4.1–4.5 °C**.
Difference ≈ 6 °C for 55 min → **sensor conflict**. GPS works; truck is 12 km from Puri.

**Carrier history**: `SEN-P-058` had 2 calibration faults this quarter (suggests a faulty sensor, but that's not proof).

**Expected agent behaviour**
1. Telemetry flags the conflict and refuses to trust either sensor.
2. **Does not recommend release, continue or quarantine.**
3. Recommends: hold on arrival + manual probe inspection → `notify_stakeholders` (QA team at Puri DC). **Needs approval.**
4. Report lists "sensor conflict unresolved" as the open issue.

---

### Scenario D (failure drill, 8 Dec): `DAI-031`: policy missing

A new SKU `YOG-DRINK-200` (flavoured yogurt drink) has **no policy** in the `policies` table.
Temperature: 7.5 °C for 40 min. `get_policy` returns `NOT_FOUND`.

**Expected agent behaviour:** no recommendation; escalates to the Quality Manager; batch status **decision pending**.

---

## 3. Tool contracts

All tools take `shipment_id` unless stated. Everything comes from the SQLite database.

### Read-only tools (run automatically)

| Tool | Input | Returns |
|---|---|---|
| `get_shipment` | `shipment_id` | product, sku, category, quantity_crates, pallets, value_inr, origin, destination, carrier_id, vehicle_id, sensors, departed_at, planned_eta, status |
| `get_temperature_readings` | `shipment_id`, `summary` (default `true`) | **summary:** per sensor: min, max, first_above_6_at, minutes_above_6, a 15-min timeline (≤ 20 points), raw_count. **raw (`summary=false`):** every 5-min reading. |
| `get_gps_location` | `shipment_id` | `{lat, lon, at, km_done, km_remaining, eta}` **or** `{error: "SERVICE_UNAVAILABLE", last_fix: {...}}` |
| `get_driver_status` | `shipment_id` | reported_at, location_text, km_marker, km_remaining_est, vehicle_status, reefer_status, note |
| `find_storage_hubs` | `shipment_id`, `pallets_needed` | list: hub_id, name, distance_km, direction (ahead/behind), eta_min, free_pallets, accepts_dairy, open_now |
| `get_policy` | `sku` or `category` | the policy rules above, with `synthetic: true` **or** `{error: "NOT_FOUND"}` |
| `get_carrier_history` | `carrier_id`, optional `vehicle_id`, `sensor_id` | reefer_faults_60d, sensor_faults_quarter, avg_delay_min, recent incidents |
| `prepare_risk_calculation` | `shipment_id` | the risk script source + its JSON input (policy, raw readings, minutes remaining) + the command to run it in the sandbox |
| `save_incident_report` | `shipment_id`, `report` (markdown), `risk_level`, `decision` | `{incident_id}`; used by the report writer |

> `get_temperature_readings` returning a **summary by default** is the *Context Engineering* capability:
> hundreds of readings become a short timeline, and raw data stays available.

### Sandboxed code (not an MCP tool)

`sandbox/risk_calculation/risk.py`. **Input:** readings (both sensors) + policy + minutes_remaining.
**Output:** minutes_above, peak, degree_minutes, sensor_conflict (bool), risk_level, projected_degree_minutes, projected_risk_level.

### Action tools (need Quality Manager approval)

These names are in `require_approval_for_tools` in `agent/manifests/coldchain-command.json`. **Don't rename them.**

| Tool | Input | Effect (mock) |
|---|---|---|
| `create_reroute_order` | `shipment_id`, `hub_id`, `reason` | Sets shipment status `rerouted`, destination = hub |
| `quarantine_batch` | `shipment_id`, `location`, `reason` | Status `quarantined` |
| `release_shipment` | `shipment_id`, `reason`, `evidence` | Status `released` |
| `send_claim_notification` | `shipment_id`, `party`, `amount_inr`, `reason` | Mock message to carrier/supplier |
| `send_insurer_notification` | `shipment_id`, `summary` | Mock message to insurer |
| `notify_stakeholders` | `shipment_id`, `recipients[]`, `message` | Mock messages |

Every action tool returns `{action_id, status: "executed", mock: true}` and **writes a row to `audit_log`**
(who approved, when, what, why).

---

## 4. Expected results (use as test cases)

| Scenario | Risk now | Recommendation | Approval needed? | Action after Allow |
|---|---|---|---|---|
| A `DAI-042` | HIGH (≈ 230), projected CRITICAL | Reroute to `HUB-B` | Yes | `create_reroute_order` + `notify_stakeholders` |
| B `DAI-017` | LOW (7) | Continue | No | None |
| C `DAI-058` | Unknown (sensor conflict) | Hold + manual inspection | Yes | `notify_stakeholders` |
| D `DAI-031` | Unknown (no policy) | Escalate, decision pending | No action | None |
