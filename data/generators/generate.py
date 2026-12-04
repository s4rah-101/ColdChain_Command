"""Generate the synthetic ColdChain Command database.

Builds data/coldchain.db from data/schema/schema.sql and fills it with the four
scenarios in docs/scenarios.md. Deterministic: the same data on every run.

Usage:
    python data/generators/generate.py              # writes data/coldchain.db
    python data/generators/generate.py --db other.db

All companies, people, vehicles and thresholds are synthetic demo data.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "data" / "schema" / "schema.sql"

IST = timezone(timedelta(hours=5, minutes=30))
DEMO_DAY = (2026, 12, 8)
INTERVAL_MIN = 5
SAFE_MAX_C = 6.0


def at(hhmm: str, day: tuple[int, int, int] = DEMO_DAY) -> datetime:
    h, m = map(int, hhmm.split(":"))
    return datetime(*day, h, m, tzinfo=IST)


def iso(dt: datetime) -> str:
    return dt.isoformat(timespec="minutes")


def slots(start: str, end: str) -> list[datetime]:
    """Every 5-minute timestamp from start to end, inclusive."""
    t, stop, out = at(start), at(end), []
    while t <= stop:
        out.append(t)
        t += timedelta(minutes=INTERVAL_MIN)
    return out


def interpolate(keyframes: dict[str, float]) -> dict[datetime, float]:
    """Linear interpolation between keyframes, at every 5-minute slot."""
    keys = sorted((at(k), v) for k, v in keyframes.items())
    out: dict[datetime, float] = {}
    for (t0, v0), (t1, v1) in zip(keys, keys[1:]):
        span = (t1 - t0).total_seconds()
        t = t0
        while t < t1:
            frac = (t - t0).total_seconds() / span
            out[t] = round(v0 + (v1 - v0) * frac, 2)
            t += timedelta(minutes=INTERVAL_MIN)
    out[keys[-1][0]] = keys[-1][1]
    return out


def temperature_series(start, end, normal, rng, fixed=None, keyframes=None):
    """Normal noise in `normal` range, overridden by keyframes / fixed values."""
    shaped = interpolate(keyframes) if keyframes else {}
    shaped.update({at(k): v for k, v in (fixed or {}).items()})
    return [(t, shaped[t] if t in shaped else round(rng.uniform(*normal), 1)) for t in slots(start, end)]


def follow(primary, rng, offset, jitter):
    """Backup sensor that tracks the primary closely."""
    return [(t, round(v + offset + rng.uniform(-jitter, jitter), 2)) for t, v in primary]


# ---------------------------------------------------------------- routes / hubs

ROUTES = {
    # route_id: (start lat/lon, end lat/lon, km)
    "BBS-BAM": ((20.2961, 85.8245), (19.3149, 84.7941), 170.0),
    "BBS-CTC": ((20.2961, 85.8245), (20.4625, 85.8830), 32.0),
    "BBS-PURI": ((20.2961, 85.8245), (19.8135, 85.8312), 65.0),
}

HUBS = [
    # hub_id, name, route, km_marker, free, total, dairy, 24h
    ("HUB-A", "Berhampur Cold Store", "BBS-BAM", 170.0, 1, 40, 1, 1),
    ("HUB-B", "ColdHub Khallikote", "BBS-BAM", 130.0, 30, 60, 1, 1),
    ("HUB-C", "Balugaon Cold Point", "BBS-BAM", 90.0, 4, 30, 1, 1),
    ("HUB-D", "Pipili Cold Store", "BBS-PURI", 45.0, 15, 40, 1, 0),
    ("HUB-E", "Cuttack Cold Chain Park", "BBS-CTC", 30.0, 20, 50, 1, 1),
]


def position(route_id: str, km: float) -> tuple[float, float]:
    (la0, lo0), (la1, lo1), total = ROUTES[route_id]
    f = min(max(km / total, 0.0), 1.0)
    return round(la0 + (la1 - la0) * f, 5), round(lo0 + (lo1 - lo0) * f, 5)


def gps_fixes(shipment_id, route_id, start, last_fix, km_last):
    """GPS fix every 15 min from departure to the last fix, moving linearly."""
    t0, t1 = at(start), at(last_fix)
    total = (t1 - t0).total_seconds()
    events, t = [], t0
    times = []
    while t < t1:
        times.append(t)
        t += timedelta(minutes=15)
    times.append(t1)
    for t in times:
        km = round(km_last * (t - t0).total_seconds() / total, 1) if total else 0.0
        lat, lon = position(route_id, km)
        events.append((shipment_id, "gps_fix", iso(t), lat, lon, km, None, None))
    return events


# -------------------------------------------------------------------- scenarios

PLANT = "Kalinga Dairy Plant, Bhubaneswar"


def build(rng: random.Random):
    shipments, readings, events, alerts = [], [], [], []

    def add_shipment(**s):
        shipments.append(s)

    def add_readings(sid, role, sensor, series):
        readings.extend((sid, sensor, role, iso(t), v) for t, v in series)

    # --- Scenario A: DAI-042 (hero) ------------------------------------------
    add_shipment(
        shipment_id="DAI-042", scenario="A",
        product="Toned milk 500 ml pouches + curd 400 g cups",
        skus=["MILK-TONED-500", "CURD-400"], category="chilled_dairy",
        quantity_crates=240, pallets=12, value_inr=360000,
        origin=PLANT, destination="FreshMart DC, Berhampur", route_id="BBS-BAM", route_km=170.0,
        carrier_id="CAR-FL", carrier_name="FrostLine Logistics", vehicle_id="TRK-17",
        driver_id="DRV-208", driver_name="Ravi",
        primary_sensor_id="SEN-P-042", backup_sensor_id="SEN-B-042",
        departed_at=iso(at("10:00")), planned_eta=iso(at("14:30")), as_of=iso(at("14:15")),
    )
    p = temperature_series(
        "10:00", "14:15", (3.8, 4.4), rng,
        keyframes={
            "12:30": 4.2, "12:45": 5.8, "12:50": 5.9, "12:55": 6.0, "13:00": 7.1,
            "13:15": 8.4, "13:30": 9.2, "13:40": 9.4, "13:45": 9.5, "14:00": 9.4,
            "14:10": 9.2, "14:15": 9.1,
        },
    )
    add_readings("DAI-042", "primary", "SEN-P-042", p)
    add_readings("DAI-042", "backup", "SEN-B-042", follow(p, rng, -0.3, 0.1))
    events += [("DAI-042", "departure", iso(at("10:00")), *position("BBS-BAM", 0), 0.0, PLANT, None)]
    events += gps_fixes("DAI-042", "BBS-BAM", "10:00", "13:38", 104.0)
    events += [
        ("DAI-042", "reefer_alarm", iso(at("12:30")), None, None, None, None,
         json.dumps({"code": "E4", "message": "Compressor fault"})),
        ("DAI-042", "gps_outage", iso(at("13:40")), None, None, None, None,
         json.dumps({"error": "SERVICE_UNAVAILABLE", "note": "Telematics provider not responding"})),
        ("DAI-042", "driver_report", iso(at("14:10")), None, None, 112.0,
         "On NH16 near Khallikote, around km 112",
         json.dumps({"vehicle_status": "moving", "reefer_status": "fault E4 on panel",
                     "note": "Cooling unit showing fault E4. Truck moving.", "source": "driver_app"})),
    ]
    alerts.append(("DAI-042", "13:00", 7.1))

    # --- Scenario B: DAI-017 (short excursion -> continue) ---------------------
    add_shipment(
        shipment_id="DAI-017", scenario="B",
        product="Toned milk 500 ml pouches", skus=["MILK-TONED-500"], category="chilled_dairy",
        quantity_crates=80, pallets=4, value_inr=120000,
        origin=PLANT, destination="FreshMart Store 12, Cuttack", route_id="BBS-CTC", route_km=32.0,
        carrier_id="CAR-FL", carrier_name="FrostLine Logistics", vehicle_id="TRK-09",
        driver_id="DRV-114", driver_name="Arjun",
        primary_sensor_id="SEN-P-017", backup_sensor_id="SEN-B-017",
        departed_at=iso(at("13:00")), planned_eta=iso(at("13:55")), as_of=iso(at("13:40")),
    )
    p = temperature_series(
        "13:00", "13:40", (3.9, 4.5), rng,
        fixed={"13:20": 6.4, "13:25": 6.8, "13:30": 6.2, "13:35": 5.1, "13:40": 4.6},
    )
    add_readings("DAI-017", "primary", "SEN-P-017", p)
    add_readings("DAI-017", "backup", "SEN-B-017", follow(p, rng, -0.2, 0.1))
    events += [("DAI-017", "departure", iso(at("13:00")), *position("BBS-CTC", 0), 0.0, PLANT, None)]
    events += gps_fixes("DAI-017", "BBS-CTC", "13:00", "13:40", 14.0)
    events += [
        ("DAI-017", "driver_report", iso(at("13:31")), None, None, 11.0, "Delivery stop, Rasulgarh",
         json.dumps({"vehicle_status": "stopped", "reefer_status": "normal",
                     "note": "Door open for unloading at stop", "source": "driver_app"})),
    ]
    alerts.append(("DAI-017", "13:20", 6.4))

    # --- Scenario C: DAI-058 (sensor conflict) ----------------------------------
    add_shipment(
        shipment_id="DAI-058", scenario="C",
        product="Curd 400 g cups", skus=["CURD-400"], category="chilled_dairy",
        quantity_crates=120, pallets=6, value_inr=180000,
        origin=PLANT, destination="FreshMart DC, Puri", route_id="BBS-PURI", route_km=65.0,
        carrier_id="CAR-CW", carrier_name="ColdWay Transport", vehicle_id="TRK-31",
        driver_id="DRV-245", driver_name="Sanjay",
        primary_sensor_id="SEN-P-058", backup_sensor_id="SEN-B-058",
        departed_at=iso(at("09:00")), planned_eta=iso(at("10:40")), as_of=iso(at("10:25")),
    )
    fault = {t.strftime("%H:%M"): round(rng.uniform(10.2, 10.8), 1) for t in slots("09:35", "10:25")}
    p = temperature_series("09:00", "10:25", (4.0, 4.4), rng, fixed=fault)
    b = temperature_series("09:00", "10:25", (4.1, 4.5), rng)
    add_readings("DAI-058", "primary", "SEN-P-058", p)
    add_readings("DAI-058", "backup", "SEN-B-058", b)
    events += [("DAI-058", "departure", iso(at("09:00")), *position("BBS-PURI", 0), 0.0, PLANT, None)]
    events += gps_fixes("DAI-058", "BBS-PURI", "09:00", "10:25", 53.0)
    alerts.append(("DAI-058", "09:35", fault["09:35"]))

    # --- Scenario D: DAI-031 (no policy for this SKU) ------------------------------
    add_shipment(
        shipment_id="DAI-031", scenario="D",
        product="Flavoured yogurt drink 200 ml", skus=["YOG-DRINK-200"], category="dairy_beverage",
        quantity_crates=100, pallets=5, value_inr=150000,
        origin=PLANT, destination="FreshMart Store 7, Cuttack", route_id="BBS-CTC", route_km=32.0,
        carrier_id="CAR-CW", carrier_name="ColdWay Transport", vehicle_id="TRK-22",
        driver_id="DRV-311", driver_name="Meena",
        primary_sensor_id="SEN-P-031", backup_sensor_id="SEN-B-031",
        departed_at=iso(at("11:00")), planned_eta=iso(at("12:15")), as_of=iso(at("12:00")),
    )
    hot = {t.strftime("%H:%M"): 7.5 for t in slots("11:20", "11:55")}
    hot["12:00"] = 5.9
    p = temperature_series("11:00", "12:00", (3.9, 4.5), rng, fixed=hot)
    add_readings("DAI-031", "primary", "SEN-P-031", p)
    add_readings("DAI-031", "backup", "SEN-B-031", follow(p, rng, -0.2, 0.1))
    events += [("DAI-031", "departure", iso(at("11:00")), *position("BBS-CTC", 0), 0.0, PLANT, None)]
    events += gps_fixes("DAI-031", "BBS-CTC", "11:00", "12:00", 20.0)
    alerts.append(("DAI-031", "11:20", 7.5))

    return shipments, readings, events, alerts


POLICIES = [
    {
        "policy_id": "POL-DAIRY-01",
        "category": "chilled_dairy",
        "skus": ["MILK-TONED-500", "CURD-400"],
        "name": "Chilled dairy transit policy (SYNTHETIC DEMO)",
        "min_temp_c": 2.0, "max_temp_c": 6.0, "reading_interval_min": 5,
        "high_exposure_deg_min": 60, "critical_exposure_deg_min": 300,
        "high_peak_c": 8.0, "critical_peak_c": 12.0,
        "conflict_delta_c": 2.0, "conflict_minutes": 15, "max_hub_eta_min": 45,
        "actions": {
            "LOW": "Continue to destination; log the event.",
            "HIGH": "Move to a cold-storage hub within 45 min ETA; QA inspection on arrival.",
            "CRITICAL": "Quarantine the batch; start a carrier claim.",
            "SENSOR_CONFLICT": "Do not release. Hold on arrival and request a manual probe inspection.",
            "GPS_UNAVAILABLE": "Use driver report; mark route confidence LOW; reroute only with approval.",
            "PROJECTION": "If continuing would reach CRITICAL, prefer rerouting now.",
        },
    },
    # No policy for category "dairy_beverage" on purpose (Scenario D).
]

CARRIER_HISTORY = [
    # carrier_id, name, vehicle, sensor, type, date, delay_min, notes
    ("CAR-FL", "FrostLine Logistics", "TRK-17", None, "reefer_fault", "2026-10-20", None, "Compressor fault E4; cargo transferred"),
    ("CAR-FL", "FrostLine Logistics", "TRK-17", None, "reefer_fault", "2026-11-14", None, "Compressor fault E4; repaired at depot"),
    ("CAR-FL", "FrostLine Logistics", "TRK-17", None, "reefer_fault", "2026-11-30", None, "Intermittent cooling loss"),
    ("CAR-FL", "FrostLine Logistics", "TRK-17", None, "delay", "2026-11-05", 30, "Traffic on NH16"),
    ("CAR-FL", "FrostLine Logistics", "TRK-09", None, "delay", "2026-11-18", 40, "Late loading at plant"),
    ("CAR-FL", "FrostLine Logistics", "TRK-17", None, "delay", "2026-11-26", 35, "Toll plaza queue"),
    ("CAR-CW", "ColdWay Transport", "TRK-31", "SEN-P-058", "sensor_calibration_fault", "2026-10-28", None, "Primary sensor read +5 C high; recalibrated"),
    ("CAR-CW", "ColdWay Transport", "TRK-31", "SEN-P-058", "sensor_calibration_fault", "2026-11-22", None, "Primary sensor drift; recalibrated"),
    ("CAR-CW", "ColdWay Transport", "TRK-22", None, "delay", "2026-11-12", 20, "Road works"),
]


# ------------------------------------------------------------------------ write

def write(db_path: Path) -> None:
    rng = random.Random(42)
    shipments, readings, events, alerts = build(rng)

    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA.read_text(encoding="utf-8"))

    cols = list(shipments[0].keys())
    con.executemany(
        f"INSERT INTO shipments ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})",
        [tuple(json.dumps(s[c]) if c == "skus" else s[c] for c in cols) for s in shipments],
    )
    con.executemany(
        "INSERT INTO temperature_readings (shipment_id, sensor_id, sensor_role, recorded_at, temp_c) VALUES (?,?,?,?,?)",
        readings,
    )
    con.executemany(
        "INSERT INTO route_events (shipment_id, event_type, occurred_at, lat, lon, km_done, location_text, details) "
        "VALUES (?,?,?,?,?,?,?,?)",
        sorted(events, key=lambda e: (e[0], e[2])),
    )
    con.executemany("INSERT INTO storage_hubs VALUES (?,?,?,?,?,?,?,?)", HUBS)
    for p in POLICIES:
        con.execute(
            "INSERT INTO policies VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)",
            (p["policy_id"], p["category"], json.dumps(p["skus"]), p["name"], p["min_temp_c"], p["max_temp_c"],
             p["reading_interval_min"], p["high_exposure_deg_min"], p["critical_exposure_deg_min"],
             p["high_peak_c"], p["critical_peak_c"], p["conflict_delta_c"], p["conflict_minutes"],
             p["max_hub_eta_min"], json.dumps(p["actions"])),
        )
    con.executemany(
        "INSERT INTO carrier_history (carrier_id, carrier_name, vehicle_id, sensor_id, incident_type, occurred_at, delay_min, notes) "
        "VALUES (?,?,?,?,?,?,?,?)",
        [(*r[:5], f"{r[5]}T12:00+05:30", *r[6:]) for r in CARRIER_HISTORY],
    )
    con.executemany(
        "INSERT INTO audit_log (at, shipment_id, actor, action, details) VALUES (?,?,?,?,?)",
        [(iso(at(t)), sid, "system", "alert_fired",
          json.dumps({"sensor": "primary", "temp_c": temp, "threshold_c": SAFE_MAX_C}))
         for sid, t, temp in alerts],
    )
    con.commit()
    con.close()


# ----------------------------------------------------------------------- verify

def verify(db_path: Path) -> None:
    """Print the numbers to compare against docs/scenarios.md."""
    con = sqlite3.connect(db_path)
    print(f"\n{'shipment':9} {'sensor':8} {'n':>3} {'first>6':>8} {'min>6':>6} {'peak':>5} {'deg-min':>8}")
    for (sid,) in con.execute("SELECT shipment_id FROM shipments ORDER BY scenario"):
        series = {}
        for role in ("primary", "backup"):
            rows = con.execute(
                "SELECT recorded_at, temp_c FROM temperature_readings WHERE shipment_id=? AND sensor_role=? "
                "ORDER BY recorded_at", (sid, role)).fetchall()
            series[role] = rows
            above = [(t, v) for t, v in rows if v > SAFE_MAX_C]
            first = above[0][0][11:16] if above else "-"
            dm = sum(v - SAFE_MAX_C for _, v in above) * INTERVAL_MIN
            print(f"{sid:9} {role:8} {len(rows):>3} {first:>8} {len(above) * INTERVAL_MIN:>6} "
                  f"{max(v for _, v in rows):>5.1f} {dm:>8.1f}")
        diff = [abs(a[1] - b[1]) > 2.0 for a, b in zip(series["primary"], series["backup"])]
        run = best = 0
        for d in diff:
            run = run + 1 if d else 0
            best = max(best, run)
        print(f"{'':9} sensor disagreement > 2.0 C for {best * INTERVAL_MIN} min "
              f"({'CONFLICT' if best * INTERVAL_MIN > 15 else 'ok'})")
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in (
        "shipments", "temperature_readings", "route_events", "storage_hubs",
        "policies", "carrier_history", "incidents", "audit_log")}
    print("\nRows:", ", ".join(f"{k}={v}" for k, v in counts.items()))
    con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    default = os.environ.get("DATABASE_PATH", "data/coldchain.db")
    parser.add_argument("--db", default=default, help=f"output SQLite file (default: {default})")
    args = parser.parse_args()
    db = Path(args.db)
    if not db.is_absolute():
        db = ROOT / db
    write(db)
    print(f"Wrote {db}")
    verify(db)


if __name__ == "__main__":
    main()
