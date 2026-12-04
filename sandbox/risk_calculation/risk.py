"""Deterministic temperature-excursion risk calculator (runs in the sandbox).

Same input -> same output, every time. No AI involved: the agent calls this so the
risk numbers are exact and reproducible.

INPUT (JSON, from a file or stdin):
{
  "policy": {                      # the object returned by get_policy
    "max_temp_c": 6.0, "reading_interval_min": 5,
    "high_exposure_deg_min": 60, "critical_exposure_deg_min": 300,
    "high_peak_c": 8.0, "critical_peak_c": 12.0,
    "conflict_delta_c": 2.0, "conflict_minutes": 15
  },                               # or null when get_policy returned NOT_FOUND
  "readings": {                    # from get_temperature_readings(summary=false)
    "primary": [{"t": "2026-12-08T13:00+05:30", "c": 7.1}, ...],
    "backup":  [{"t": "...", "c": ...}, ...]
  },
  "minutes_remaining": 77          # optional: time left to destination
}

OUTPUT (JSON): see `assess()`.

Usage:
    python risk.py input.json
    type input.json | python risk.py
    python risk.py --shipment DAI-042            # local test: reads data/coldchain.db

Thresholds are synthetic demo policy settings, not real food-safety rules.
"""

from __future__ import annotations

import json
import sys
from typing import Any

AVG_SPEED_KMH = 45.0
PROJECTION_WINDOW = 3  # average of the last N trusted readings


def _sensor_stats(series: list[dict], max_c: float, interval: int) -> dict[str, Any]:
    above = [r for r in series if r["c"] > max_c]
    return {
        "readings": len(series),
        "first_above_at": above[0]["t"] if above else None,
        "minutes_above": len(above) * interval,
        "peak_c": round(max((r["c"] for r in series), default=0.0), 2),
        "degree_minutes": round(sum(r["c"] - max_c for r in above) * interval, 1),
        "latest_c": series[-1]["c"] if series else None,
    }


def _longest_disagreement(primary: list[dict], backup: list[dict], delta: float, interval: int) -> int:
    """Longest run (minutes) where the two sensors differ by more than `delta`."""
    b_by_t = {r["t"]: r["c"] for r in backup}
    run = best = 0
    for r in primary:
        b = b_by_t.get(r["t"])
        if b is not None and abs(r["c"] - b) > delta:
            run += 1
            best = max(best, run)
        else:
            run = 0
    return best * interval


def _band(degree_minutes: float, peak_c: float, p: dict) -> str:
    if degree_minutes > p["critical_exposure_deg_min"] or peak_c > p["critical_peak_c"]:
        return "CRITICAL"
    if degree_minutes >= p["high_exposure_deg_min"] or peak_c > p["high_peak_c"]:
        return "HIGH"
    return "LOW"


RECOMMENDATION = {
    "LOW": "continue",
    "HIGH": "move_to_cold_storage",
    "CRITICAL": "quarantine",
}


def assess(data: dict) -> dict[str, Any]:
    policy = data.get("policy")
    readings = data.get("readings") or {}
    primary = sorted(readings.get("primary") or [], key=lambda r: r["t"])
    backup = sorted(readings.get("backup") or [], key=lambda r: r["t"])
    minutes_remaining = data.get("minutes_remaining")

    if not policy:
        return {
            "risk_level": "UNKNOWN",
            "recommendation": "escalate_decision_pending",
            "reason": "POLICY_MISSING: no policy covers this product, so no automatic recommendation is allowed.",
            "synthetic_policy": True,
        }
    if not primary:
        return {
            "risk_level": "UNKNOWN",
            "recommendation": "escalate_decision_pending",
            "reason": "NO_READINGS: no primary sensor data.",
            "synthetic_policy": True,
        }

    max_c = policy["max_temp_c"]
    interval = policy["reading_interval_min"]
    stats = {"primary": _sensor_stats(primary, max_c, interval)}
    if backup:
        stats["backup"] = _sensor_stats(backup, max_c, interval)

    disagreement = _longest_disagreement(primary, backup, policy["conflict_delta_c"], interval) if backup else 0
    conflict = disagreement > policy["conflict_minutes"]

    result: dict[str, Any] = {
        "sensors": stats,
        "sensor_conflict": conflict,
        "sensor_disagreement_minutes": disagreement,
        "synthetic_policy": True,
    }

    if conflict:
        result.update(
            risk_level="UNKNOWN",
            risk_score=None,
            recommendation="hold_and_inspect",
            reason=(
                f"SENSOR_CONFLICT: sensors differ by more than {policy['conflict_delta_c']} °C "
                f"for {disagreement} min (limit {policy['conflict_minutes']} min). Neither reading can be "
                "trusted; do not release. Request a manual probe inspection."
            ),
        )
        return result

    s = stats["primary"]
    level = _band(s["degree_minutes"], s["peak_c"], policy)
    score = min(100, round(100 * s["degree_minutes"] / policy["critical_exposure_deg_min"]))
    result.update(
        trusted_sensor="primary",
        minutes_above=s["minutes_above"],
        peak_c=s["peak_c"],
        degree_minutes=s["degree_minutes"],
        risk_level=level,
        risk_score=score,
    )

    # Projection: what happens if the truck carries on at the current temperature?
    if minutes_remaining is not None:
        recent = [r["c"] for r in primary[-PROJECTION_WINDOW:]]
        projected_temp = round(sum(recent) / len(recent), 2)
        extra = max(0.0, projected_temp - max_c) * minutes_remaining
        projected_dm = round(s["degree_minutes"] + extra, 1)
        projected_level = _band(projected_dm, max(s["peak_c"], projected_temp), policy)
        result["projection"] = {
            "minutes_remaining": minutes_remaining,
            "assumed_temp_c": projected_temp,
            "projected_degree_minutes": projected_dm,
            "projected_risk_level": projected_level,
        }
    else:
        projected_level = level

    rec = RECOMMENDATION[level]
    if level == "HIGH" and projected_level == "CRITICAL":
        reason = (
            f"HIGH now ({s['degree_minutes']} °C·min, peak {s['peak_c']} °C) and continuing would reach CRITICAL "
            f"({result['projection']['projected_degree_minutes']} °C·min). Move to cold storage now."
        )
        rec = "move_to_cold_storage_now"
    elif level == "LOW":
        reason = f"LOW: {s['degree_minutes']} °C·min, peak {s['peak_c']} °C; within demo policy limits."
    else:
        reason = f"{level}: {s['degree_minutes']} °C·min, peak {s['peak_c']} °C."
    result.update(recommendation=rec, reason=reason)
    return result


# ----------------------------------------------------------- local test helper

def load_from_db(shipment_id: str, db_path: str | None = None) -> dict:
    """Build the calculator input straight from data/coldchain.db (laptop testing only)."""
    import sqlite3
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    db = Path(db_path) if db_path else root / "data" / "coldchain.db"
    con = sqlite3.connect(db)
    con.row_factory = sqlite3.Row
    ship = con.execute("SELECT * FROM shipments WHERE shipment_id=?", (shipment_id,)).fetchone()
    if ship is None:
        raise SystemExit(f"Unknown shipment {shipment_id}")

    pol = con.execute("SELECT * FROM policies WHERE category=?", (ship["category"],)).fetchone()
    readings = {
        role: [{"t": r["recorded_at"], "c": r["temp_c"]} for r in con.execute(
            "SELECT recorded_at, temp_c FROM temperature_readings WHERE shipment_id=? AND sensor_role=? "
            "ORDER BY recorded_at", (shipment_id, role))]
        for role in ("primary", "backup")
    }
    loc = con.execute(
        "SELECT km_done FROM route_events WHERE shipment_id=? AND km_done IS NOT NULL "
        "AND event_type IN ('gps_fix','driver_report') ORDER BY occurred_at DESC LIMIT 1",
        (shipment_id,)).fetchone()
    con.close()

    minutes_remaining = None
    if loc is not None:
        minutes_remaining = round((ship["route_km"] - loc["km_done"]) / AVG_SPEED_KMH * 60)
    return {"policy": dict(pol) if pol else None, "readings": readings, "minutes_remaining": minutes_remaining}


def main(argv: list[str]) -> None:
    if len(argv) >= 2 and argv[0] == "--shipment":
        data = load_from_db(argv[1], argv[2] if len(argv) > 2 else None)
    elif argv:
        with open(argv[0], encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = json.load(sys.stdin)
    print(json.dumps(assess(data), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
