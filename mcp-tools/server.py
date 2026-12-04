"""ColdChain Command mock MCP tools server.

One MCP server ("coldchain-tools") exposing every tool in docs/scenarios.md, backed by
data/coldchain.db. All data is synthetic. Action tools only change the demo database and
write to audit_log; nothing real is sent anywhere.

Run (from the repo root):
    .venv\\Scripts\\python.exe mcp-tools/server.py
Then add it in TrueForge -> Settings -> Connectors:
    name  coldchain-tools
    URL   http://localhost:8000/mcp
    auth  Header  Authorization: Bearer <MCP_TOOLS_TOKEN from .env>   (if set)

Approval: TrueForge asks the Quality Manager before any tool listed in
require_approval_for_tools (agent/manifests/coldchain-command.json) runs.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

ROOT = Path(__file__).resolve().parents[1]
RISK_SCRIPT = ROOT / "sandbox" / "risk_calculation" / "risk.py"
AVG_SPEED_KMH = 45.0
SAFE_MAX_C = 6.0
TIMELINE_EVERY = 3        # summary keeps every 3rd 5-min reading -> 15-min timeline
TIMELINE_MAX_POINTS = 20


def _load_dotenv() -> None:
    """Minimal .env loader (no extra dependency). Real env vars win."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip())


_load_dotenv()


def db_path() -> Path:
    p = Path(os.environ.get("DATABASE_PATH", "data/coldchain.db"))
    return p if p.is_absolute() else ROOT / p


def connect() -> sqlite3.Connection:
    path = db_path()
    if not path.exists():
        raise RuntimeError(f"Database not found at {path}. Run: python data/generators/generate.py")
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    return con


def _shipment(con: sqlite3.Connection, shipment_id: str) -> sqlite3.Row | None:
    return con.execute("SELECT * FROM shipments WHERE shipment_id = ?", (shipment_id,)).fetchone()


def _not_found(shipment_id: str) -> dict:
    return {"error": "SHIPMENT_NOT_FOUND", "shipment_id": shipment_id}


def _eta(as_of: str, km_remaining: float) -> tuple[int, str]:
    minutes = round(km_remaining / AVG_SPEED_KMH * 60)
    return minutes, (datetime.fromisoformat(as_of) + timedelta(minutes=minutes)).isoformat(timespec="minutes")


def _current_position(con, ship) -> dict | None:
    """Latest known km along the route, from GPS or (if GPS is down) the driver."""
    row = con.execute(
        "SELECT event_type, occurred_at, km_done, location_text FROM route_events "
        "WHERE shipment_id=? AND km_done IS NOT NULL AND event_type IN ('gps_fix','driver_report') "
        "AND occurred_at <= ? ORDER BY occurred_at DESC LIMIT 1",
        (ship["shipment_id"], ship["as_of"])).fetchone()
    if row is None:
        return None
    return {
        "source": "gps" if row["event_type"] == "gps_fix" else "driver_report",
        "confidence": "HIGH" if row["event_type"] == "gps_fix" else "LOW",
        "at": row["occurred_at"],
        "km_done": row["km_done"],
        "location_text": row["location_text"],
    }


def _audit(con, shipment_id, actor, action, tool=None, approved_by=None, details=None, at=None) -> int:
    cur = con.execute(
        "INSERT INTO audit_log (at, shipment_id, actor, action, tool, approved_by, details) VALUES (?,?,?,?,?,?,?)",
        (at or datetime.now().astimezone().isoformat(timespec="seconds"), shipment_id, actor, action, tool,
         approved_by, json.dumps(details or {})))
    return cur.lastrowid


mcp = FastMCP(
    "coldchain-tools",
    instructions=(
        "Mock logistics tools for dairy cold-chain exception handling. All data is synthetic. "
        "Read tools are safe. Action tools change shipment state and need Quality Manager approval."
    ),
    host=os.environ.get("MCP_HOST", "127.0.0.1"),
    port=int(os.environ.get("MCP_PORT", "8000")),
)

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
WRITE_SAFE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)
ACTION = ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=True)


# ================================================================ read-only tools

@mcp.tool(annotations=READ)
def get_shipment(shipment_id: str) -> dict:
    """Shipment details: product, SKUs, category, quantity, value, route, carrier, vehicle,
    driver, sensors, timings, status, and `as_of` (the current time in this scenario)."""
    with connect() as con:
        s = _shipment(con, shipment_id)
        if s is None:
            return _not_found(shipment_id)
        d = dict(s)
        d["skus"] = json.loads(d["skus"])
        return d


@mcp.tool(annotations=READ)
def get_temperature_readings(shipment_id: str, summary: bool = True) -> dict:
    """Temperature readings from the primary and backup sensors (every 5 min).

    summary=True (default): per sensor min/max, first time above 6 °C, minutes above 6 °C,
    and a compact 15-minute timeline. Use this first; it keeps context small.
    summary=False: every raw reading, in the format the risk calculator expects
    ({"primary": [{"t","c"}...], "backup": [...]}).
    """
    with connect() as con:
        s = _shipment(con, shipment_id)
        if s is None:
            return _not_found(shipment_id)
        out: dict[str, Any] = {"shipment_id": shipment_id, "as_of": s["as_of"], "safe_max_c": SAFE_MAX_C}
        sensors: dict[str, Any] = {}
        for role in ("primary", "backup"):
            rows = con.execute(
                "SELECT sensor_id, recorded_at, temp_c FROM temperature_readings "
                "WHERE shipment_id=? AND sensor_role=? AND recorded_at <= ? ORDER BY recorded_at",
                (shipment_id, role, s["as_of"])).fetchall()
            if not rows:
                continue
            if not summary:
                sensors[role] = [{"t": r["recorded_at"], "c": r["temp_c"]} for r in rows]
                continue
            temps = [r["temp_c"] for r in rows]
            above = [r for r in rows if r["temp_c"] > SAFE_MAX_C]
            timeline = rows[::TIMELINE_EVERY]
            if timeline[-1] is not rows[-1]:
                timeline.append(rows[-1])
            timeline = timeline[-TIMELINE_MAX_POINTS:]
            sensors[role] = {
                "sensor_id": rows[0]["sensor_id"],
                "raw_count": len(rows),
                "min_c": min(temps),
                "max_c": max(temps),
                "latest": {"t": rows[-1]["recorded_at"], "c": rows[-1]["temp_c"]},
                "first_above_6_at": above[0]["recorded_at"] if above else None,
                "minutes_above_6": len(above) * 5,
                "timeline_15min": [{"t": r["recorded_at"][11:16], "c": r["temp_c"]} for r in timeline],
            }
        out["sensors"] = sensors
        if summary:
            out["note"] = "Summary of raw readings. Call with summary=false for every reading."
        return out


@mcp.tool(annotations=READ)
def get_gps_location(shipment_id: str) -> dict:
    """Latest GPS position, km done/remaining and ETA. Returns an error with the last known
    fix if the GPS/telematics service is unavailable."""
    with connect() as con:
        s = _shipment(con, shipment_id)
        if s is None:
            return _not_found(shipment_id)
        fix = con.execute(
            "SELECT * FROM route_events WHERE shipment_id=? AND event_type='gps_fix' AND occurred_at <= ? "
            "ORDER BY occurred_at DESC LIMIT 1", (shipment_id, s["as_of"])).fetchone()
        outage = con.execute(
            "SELECT * FROM route_events WHERE shipment_id=? AND event_type='gps_outage' AND occurred_at <= ? "
            "ORDER BY occurred_at DESC LIMIT 1", (shipment_id, s["as_of"])).fetchone()
        last_fix = None
        if fix is not None:
            last_fix = {"at": fix["occurred_at"], "lat": fix["lat"], "lon": fix["lon"], "km_done": fix["km_done"]}
        if outage is not None and (fix is None or outage["occurred_at"] > fix["occurred_at"]):
            return {
                "error": "SERVICE_UNAVAILABLE",
                "message": "GPS / telematics service is not responding.",
                "since": outage["occurred_at"],
                "last_fix": last_fix,
                "hint": "Use get_driver_status as a fallback; treat route confidence as LOW.",
            }
        if last_fix is None:
            return {"error": "NO_FIX", "message": "No GPS fix recorded yet."}
        km_remaining = round(s["route_km"] - last_fix["km_done"], 1)
        minutes, eta = _eta(s["as_of"], km_remaining)
        return {**last_fix, "km_remaining": km_remaining, "minutes_remaining": minutes, "eta": eta,
                "route_confidence": "HIGH"}


@mcp.tool(annotations=READ)
def get_driver_status(shipment_id: str) -> dict:
    """Fallback location source: the driver's latest report from the driver app
    (location, km marker, vehicle and cooling-unit status, note)."""
    with connect() as con:
        s = _shipment(con, shipment_id)
        if s is None:
            return _not_found(shipment_id)
        r = con.execute(
            "SELECT * FROM route_events WHERE shipment_id=? AND event_type='driver_report' AND occurred_at <= ? "
            "ORDER BY occurred_at DESC LIMIT 1", (shipment_id, s["as_of"])).fetchone()
        if r is None:
            return {"shipment_id": shipment_id, "driver": s["driver_name"], "status": "NO_REPORT",
                    "message": "Driver has not sent a report. Ask the dispatcher to call the driver."}
        details = json.loads(r["details"] or "{}")
        km_remaining = round(s["route_km"] - r["km_done"], 1) if r["km_done"] is not None else None
        out = {
            "shipment_id": shipment_id,
            "driver": s["driver_name"],
            "reported_at": r["occurred_at"],
            "location_text": r["location_text"],
            "km_marker": r["km_done"],
            "km_remaining_est": km_remaining,
            "vehicle_status": details.get("vehicle_status"),
            "reefer_status": details.get("reefer_status"),
            "note": details.get("note"),
            # Only matters when GPS has failed and this report is used for location.
            "route_confidence_if_used_for_location": "LOW",
        }
        if km_remaining is not None:
            out["minutes_remaining_est"], out["eta_est"] = _eta(s["as_of"], km_remaining)
        return out


@mcp.tool(annotations=READ)
def find_storage_hubs(shipment_id: str, pallets_needed: int | None = None) -> dict:
    """Cold-storage hubs on the shipment's route, nearest first, with distance, direction,
    ETA (at 45 km/h), free space and whether each one is suitable."""
    with connect() as con:
        s = _shipment(con, shipment_id)
        if s is None:
            return _not_found(shipment_id)
        pos = _current_position(con, s)
        if pos is None:
            return {"error": "POSITION_UNKNOWN", "message": "No GPS fix or driver report available."}
        need = pallets_needed or s["pallets"]
        pol = con.execute("SELECT max_hub_eta_min FROM policies WHERE category=?", (s["category"],)).fetchone()
        max_eta = pol["max_hub_eta_min"] if pol else None
        hubs = []
        for h in con.execute("SELECT * FROM storage_hubs WHERE route_id=?", (s["route_id"],)):
            dist = round(abs(h["km_marker"] - pos["km_done"]), 1)
            eta_min = round(dist / AVG_SPEED_KMH * 60)
            problems = []
            if h["free_pallets"] < need:
                problems.append(f"only {h['free_pallets']} free pallets, need {need}")
            if not h["accepts_dairy"]:
                problems.append("does not accept dairy")
            if max_eta is not None and eta_min > max_eta:
                problems.append(f"ETA {eta_min} min exceeds policy limit {max_eta} min")
            hubs.append({
                "hub_id": h["hub_id"], "name": h["name"], "distance_km": dist,
                "direction": "ahead" if h["km_marker"] >= pos["km_done"] else "behind",
                "eta_min": eta_min, "free_pallets": h["free_pallets"],
                "accepts_dairy": bool(h["accepts_dairy"]), "open_24h": bool(h["open_24h"]),
                "suitable": not problems, "problems": problems,
            })
        hubs.sort(key=lambda x: x["distance_km"])
        return {"shipment_id": shipment_id, "pallets_needed": need, "position": pos,
                "max_hub_eta_min": max_eta, "hubs": hubs}


@mcp.tool(annotations=READ)
def get_policy(sku: str | None = None, category: str | None = None) -> dict:
    """The SOP / policy for a product SKU or category (synthetic demo rules): temperature
    limits, risk bands, sensor-conflict rule and recommended actions. Returns NOT_FOUND if
    no policy covers the product."""
    if not sku and not category:
        return {"error": "BAD_REQUEST", "message": "Give sku or category."}
    with connect() as con:
        row = None
        if category:
            row = con.execute("SELECT * FROM policies WHERE category=?", (category,)).fetchone()
        if row is None and sku:
            for p in con.execute("SELECT * FROM policies"):
                if sku in json.loads(p["skus"]):
                    row = p
                    break
        if row is None:
            return {"error": "NOT_FOUND", "sku": sku, "category": category,
                    "message": "No policy covers this product. Do not make an automatic recommendation; "
                               "escalate to the Quality Manager and mark the batch decision pending."}
        d = dict(row)
        d["skus"] = json.loads(d["skus"])
        d["actions"] = json.loads(d.pop("actions_json"))
        d["synthetic"] = True
        d["disclaimer"] = "Synthetic demo policy, not a real regulatory or food-safety rule."
        return d


@mcp.tool(annotations=READ)
def get_carrier_history(carrier_id: str, vehicle_id: str | None = None, sensor_id: str | None = None) -> dict:
    """Past incidents for a carrier (and optionally a vehicle or sensor): cooling-unit faults,
    sensor calibration faults, delays. Use as supporting evidence."""
    with connect() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT * FROM carrier_history WHERE carrier_id=? ORDER BY occurred_at DESC", (carrier_id,))]
    if not rows:
        return {"carrier_id": carrier_id, "incidents": [], "summary": "No history on record."}
    as_of = datetime(2026, 12, 8).astimezone()
    recent = [r for r in rows if datetime.fromisoformat(r["occurred_at"]) >= as_of - timedelta(days=60)]
    delays = [r["delay_min"] for r in rows if r["delay_min"]]
    scoped = [r for r in rows if (not vehicle_id or r["vehicle_id"] == vehicle_id)
              and (not sensor_id or r["sensor_id"] == sensor_id)]
    return {
        "carrier_id": carrier_id,
        "carrier_name": rows[0]["carrier_name"],
        "vehicle_id": vehicle_id,
        "sensor_id": sensor_id,
        "reefer_faults_60d": sum(1 for r in recent if r["incident_type"] == "reefer_fault"
                                 and (not vehicle_id or r["vehicle_id"] == vehicle_id)),
        "sensor_faults_on_record": sum(1 for r in rows if r["incident_type"] == "sensor_calibration_fault"
                                       and (not sensor_id or r["sensor_id"] == sensor_id)),
        "avg_delay_min": round(sum(delays) / len(delays)) if delays else 0,
        "incidents": [{k: r[k] for k in ("occurred_at", "vehicle_id", "sensor_id", "incident_type",
                                          "delay_min", "notes")} for r in scoped],
    }


@mcp.tool(annotations=READ)
def prepare_risk_calculation(shipment_id: str) -> dict:
    """Everything needed to run the deterministic risk calculator in the sandbox:
    the script source, its JSON input (policy + raw readings + minutes remaining) and the
    command. Call this from INSIDE the sandbox (python `mcp_client.call_tool`) so the files
    can be written there: write `script` to risk.py and `input` to input.json, then run
    `command`. Do not compute risk by hand."""
    with connect() as con:
        s = _shipment(con, shipment_id)
        if s is None:
            return _not_found(shipment_id)
        pos = _current_position(con, s)
    policy = get_policy(category=s["category"])
    readings = get_temperature_readings(shipment_id, summary=False)["sensors"]
    minutes_remaining = round((s["route_km"] - pos["km_done"]) / AVG_SPEED_KMH * 60) if pos else None
    return {
        "script_filename": "risk.py",
        "script": RISK_SCRIPT.read_text(encoding="utf-8"),
        "input_filename": "input.json",
        "input": {
            "policy": None if "error" in policy else policy,
            "readings": readings,
            "minutes_remaining": minutes_remaining,
        },
        "command": "python3 risk.py input.json",
        "location_source": pos["source"] if pos else None,
    }


@mcp.tool(annotations=WRITE_SAFE)
def save_incident_report(shipment_id: str, report: str, risk_level: str, decision: str,
                         status: str = "open") -> dict:
    """Save (or update) the incident report for a shipment. `report` is markdown.
    decision: continue | reroute | quarantine | hold_inspect | decision_pending.
    status: open | awaiting_approval | resolved."""
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    with connect() as con:
        if _shipment(con, shipment_id) is None:
            return _not_found(shipment_id)
        existing = con.execute("SELECT incident_id FROM incidents WHERE shipment_id=? ORDER BY created_at DESC LIMIT 1",
                               (shipment_id,)).fetchone()
        if existing:
            incident_id = existing["incident_id"]
            con.execute("UPDATE incidents SET report_md=?, risk_level=?, decision=?, status=?, updated_at=? "
                        "WHERE incident_id=?", (report, risk_level, decision, status, now, incident_id))
        else:
            incident_id = f"INC-{shipment_id}-{uuid.uuid4().hex[:6].upper()}"
            con.execute("INSERT INTO incidents VALUES (?,?,?,?,?,?,?,?)",
                        (incident_id, shipment_id, now, now, risk_level, decision, status, report))
        if decision == "decision_pending":
            con.execute("UPDATE shipments SET status='decision_pending' WHERE shipment_id=?", (shipment_id,))
        _audit(con, shipment_id, "agent", "incident_report_saved", "save_incident_report",
               details={"incident_id": incident_id, "risk_level": risk_level, "decision": decision, "status": status})
    return {"incident_id": incident_id, "saved": True}


# ===================================================== action tools (need approval)

def _action(shipment_id: str, tool: str, details: dict, new_status: str | None = None) -> dict:
    with connect() as con:
        s = _shipment(con, shipment_id)
        if s is None:
            return _not_found(shipment_id)
        if new_status:
            con.execute("UPDATE shipments SET status=? WHERE shipment_id=?", (new_status, shipment_id))
        action_id = f"ACT-{uuid.uuid4().hex[:8].upper()}"
        _audit(con, shipment_id, "agent", "tool_executed", tool, approved_by="quality_manager",
               details={"action_id": action_id, **details, "mock": True})
    out = {"action_id": action_id, "status": "executed", "mock": True, "tool": tool}
    if new_status:
        out["shipment_status"] = new_status
    return out


@mcp.tool(annotations=ACTION)
def create_reroute_order(shipment_id: str, hub_id: str, reason: str) -> dict:
    """[NEEDS APPROVAL] Reroute the shipment to a cold-storage hub (mock order)."""
    with connect() as con:
        hub = con.execute("SELECT * FROM storage_hubs WHERE hub_id=?", (hub_id,)).fetchone()
    if hub is None:
        return {"error": "HUB_NOT_FOUND", "hub_id": hub_id}
    return _action(shipment_id, "create_reroute_order",
                   {"hub_id": hub_id, "hub_name": hub["name"], "reason": reason}, new_status="rerouted")


@mcp.tool(annotations=ACTION)
def quarantine_batch(shipment_id: str, location: str, reason: str) -> dict:
    """[NEEDS APPROVAL] Quarantine the batch: it must not be sold until QA clears it (mock)."""
    return _action(shipment_id, "quarantine_batch", {"location": location, "reason": reason},
                   new_status="quarantined")


@mcp.tool(annotations=ACTION)
def release_shipment(shipment_id: str, reason: str, evidence: str) -> dict:
    """[NEEDS APPROVAL] Release the shipment for delivery/sale (mock). Never use while sensors
    conflict or policy is missing."""
    return _action(shipment_id, "release_shipment", {"reason": reason, "evidence": evidence},
                   new_status="released")


@mcp.tool(annotations=ACTION)
def send_claim_notification(shipment_id: str, party: str, amount_inr: int, reason: str) -> dict:
    """[NEEDS APPROVAL] Send a claim notice to the carrier or supplier (mock message)."""
    return _action(shipment_id, "send_claim_notification",
                   {"party": party, "amount_inr": amount_inr, "reason": reason})


@mcp.tool(annotations=ACTION)
def send_insurer_notification(shipment_id: str, summary: str) -> dict:
    """[NEEDS APPROVAL] Notify the insurer about the incident (mock message)."""
    return _action(shipment_id, "send_insurer_notification", {"summary": summary})


@mcp.tool(annotations=ACTION)
def notify_stakeholders(shipment_id: str, recipients: list[str], message: str) -> dict:
    """[NEEDS APPROVAL] Send a message to stakeholders, e.g. retailer, carrier, QA team (mock)."""
    return _action(shipment_id, "notify_stakeholders", {"recipients": recipients, "message": message})


# ======================================================================== serve

def build_app():
    """Streamable-HTTP app with optional bearer-token check (MCP_TOOLS_TOKEN)."""
    from starlette.responses import JSONResponse

    app = mcp.streamable_http_app()
    token = os.environ.get("MCP_TOOLS_TOKEN", "").strip()
    if not token:
        return app

    async def auth_middleware(scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            if headers.get(b"authorization", b"").decode() != f"Bearer {token}":
                await JSONResponse({"error": "unauthorized"}, status_code=401)(scope, receive, send)
                return
        await app(scope, receive, send)

    return auth_middleware


if __name__ == "__main__":
    import uvicorn

    host, port = mcp.settings.host, mcp.settings.port
    auth = "bearer token required" if os.environ.get("MCP_TOOLS_TOKEN", "").strip() else "NO AUTH (local only)"
    print(f"coldchain-tools -> http://{host}:{port}/mcp  ({auth}); database: {db_path()}")
    uvicorn.run(build_app(), host=host, port=port, log_level="warning")
