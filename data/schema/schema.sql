-- ColdChain Command: SQLite schema
-- All data is synthetic demo data. Thresholds are demo policy settings,
-- not real regulatory or food-safety rules.
-- Timestamps are ISO-8601 strings with +05:30 offset.

PRAGMA foreign_keys = ON;

-- One row per shipment. `as_of` is the simulated "now" for that scenario,
-- so tools answer as if the agent is running at that moment.
CREATE TABLE shipments (
    shipment_id       TEXT PRIMARY KEY,
    scenario          TEXT NOT NULL,            -- A / B / C / D (see docs/scenarios.md)
    product           TEXT NOT NULL,
    skus              TEXT NOT NULL,            -- JSON list, e.g. ["MILK-TONED-500","CURD-400"]
    category          TEXT NOT NULL,            -- matches policies.category
    quantity_crates   INTEGER NOT NULL,
    pallets           INTEGER NOT NULL,
    value_inr         INTEGER NOT NULL,
    origin            TEXT NOT NULL,
    destination       TEXT NOT NULL,
    route_id          TEXT NOT NULL,
    route_km          REAL NOT NULL,
    carrier_id        TEXT NOT NULL,
    carrier_name      TEXT NOT NULL,
    vehicle_id        TEXT NOT NULL,
    driver_id         TEXT NOT NULL,
    driver_name       TEXT NOT NULL,
    primary_sensor_id TEXT NOT NULL,
    backup_sensor_id  TEXT NOT NULL,
    departed_at       TEXT NOT NULL,
    planned_eta       TEXT NOT NULL,
    as_of             TEXT NOT NULL,
    status            TEXT NOT NULL DEFAULT 'in_transit'
        -- in_transit | rerouted | quarantined | released | on_hold | decision_pending | delivered
);

-- Every 5-minute reading from both sensors.
CREATE TABLE temperature_readings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_id  TEXT NOT NULL REFERENCES shipments(shipment_id),
    sensor_id    TEXT NOT NULL,
    sensor_role  TEXT NOT NULL CHECK (sensor_role IN ('primary', 'backup')),
    recorded_at  TEXT NOT NULL,
    temp_c       REAL NOT NULL
);
CREATE INDEX idx_readings_shipment ON temperature_readings (shipment_id, sensor_role, recorded_at);

-- GPS fixes, GPS outages, driver reports and other route events.
CREATE TABLE route_events (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_id   TEXT NOT NULL REFERENCES shipments(shipment_id),
    event_type    TEXT NOT NULL,   -- gps_fix | gps_outage | driver_report | reefer_alarm | departure
    occurred_at   TEXT NOT NULL,
    lat           REAL,
    lon           REAL,
    km_done       REAL,
    location_text TEXT,
    details       TEXT             -- JSON: reefer_status, vehicle_status, note, ...
);
CREATE INDEX idx_route_events_shipment ON route_events (shipment_id, occurred_at);

-- Cold-storage hubs along each route. Distance = |hub.km_marker - truck km_done|.
CREATE TABLE storage_hubs (
    hub_id         TEXT PRIMARY KEY,
    name           TEXT NOT NULL,
    route_id       TEXT NOT NULL,
    km_marker      REAL NOT NULL,
    free_pallets   INTEGER NOT NULL,
    total_pallets  INTEGER NOT NULL,
    accepts_dairy  INTEGER NOT NULL CHECK (accepts_dairy IN (0, 1)),
    open_24h       INTEGER NOT NULL CHECK (open_24h IN (0, 1))
);

-- Synthetic demo policies (SOP rules).
CREATE TABLE policies (
    policy_id                  TEXT PRIMARY KEY,
    category                   TEXT NOT NULL UNIQUE,
    skus                       TEXT NOT NULL,      -- JSON list of SKUs covered
    name                       TEXT NOT NULL,
    min_temp_c                 REAL NOT NULL,
    max_temp_c                 REAL NOT NULL,
    reading_interval_min       INTEGER NOT NULL,
    high_exposure_deg_min      REAL NOT NULL,      -- >= this -> HIGH
    critical_exposure_deg_min  REAL NOT NULL,      -- >  this -> CRITICAL
    high_peak_c                REAL NOT NULL,      -- >  this -> HIGH
    critical_peak_c            REAL NOT NULL,      -- >  this -> CRITICAL
    conflict_delta_c           REAL NOT NULL,      -- sensors differ by more than this...
    conflict_minutes           INTEGER NOT NULL,   -- ...for longer than this -> conflict
    max_hub_eta_min            INTEGER NOT NULL,   -- reroute only to hubs within this ETA
    actions_json               TEXT NOT NULL,      -- JSON: band -> recommended action text
    synthetic                  INTEGER NOT NULL DEFAULT 1
);

-- Past incidents per carrier / vehicle / sensor (the agent's "memory" evidence).
CREATE TABLE carrier_history (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    carrier_id     TEXT NOT NULL,
    carrier_name   TEXT NOT NULL,
    vehicle_id     TEXT,
    sensor_id      TEXT,
    incident_type  TEXT NOT NULL,   -- reefer_fault | sensor_calibration_fault | delay
    occurred_at    TEXT NOT NULL,
    delay_min      INTEGER,
    notes          TEXT
);
CREATE INDEX idx_carrier_history ON carrier_history (carrier_id, occurred_at);

-- One incident per agent run (written by the report writer).
CREATE TABLE incidents (
    incident_id   TEXT PRIMARY KEY,
    shipment_id   TEXT NOT NULL REFERENCES shipments(shipment_id),
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    risk_level    TEXT,            -- LOW | HIGH | CRITICAL | UNKNOWN
    decision      TEXT,            -- continue | reroute | quarantine | hold_inspect | decision_pending
    status        TEXT NOT NULL,   -- open | awaiting_approval | resolved
    report_md     TEXT
);

-- Every alert, approval and action, in order. Append-only.
CREATE TABLE audit_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    at            TEXT NOT NULL,
    shipment_id   TEXT REFERENCES shipments(shipment_id),
    actor         TEXT NOT NULL,   -- system | agent | quality_manager
    action        TEXT NOT NULL,   -- alert_fired | tool_executed | approval_granted | ...
    tool          TEXT,
    approved_by   TEXT,
    details       TEXT             -- JSON
);
CREATE INDEX idx_audit_shipment ON audit_log (shipment_id, at);
