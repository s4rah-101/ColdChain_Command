"""ColdChain Command: live demo dashboard (read-only).

Shows what the agent sees and does: shipment status, the temperature trace from both
sensors against the policy limit, every approved action from the audit log, and the
incident report the agent saved. Refreshes every few seconds, so it updates while the
agent runs in TrueForge.

Run (from the repo root):  .\\.venv\\Scripts\\streamlit.exe run frontend/dashboard.py
"""

import json
import os
import sqlite3
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / os.environ.get("DATABASE_PATH", "data/coldchain.db")
REFRESH = "3s"

STATUS_COLORS = {
    "in_transit": "blue",
    "rerouted": "orange",
    "quarantined": "red",
    "on_hold": "orange",
    "decision_pending": "violet",
    "released": "green",
    "delivered": "green",
}
RISK_COLORS = {"LOW": "green", "HIGH": "orange", "CRITICAL": "red", "UNKNOWN": "gray"}

st.set_page_config(page_title="ColdChain Command", page_icon=":material/ac_unit:", layout="wide")


def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    """Read-only query; the dashboard never writes to the demo database."""
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        return pd.read_sql_query(sql, con, params=params)
    finally:
        con.close()


def badge(text: str, colors: dict) -> str:
    color = colors.get(text, "gray")
    return f":{color}-badge[{text.replace('_', ' ')}]"


st.title(":material/ac_unit: ColdChain Command")
st.caption(
    "Dairy cold-chain exception desk. Synthetic demo data and policy; decision support only, "
    "final food-safety decisions rest with the Quality Manager."
)

if not DB_PATH.exists():
    st.error(f"Database not found at `{DB_PATH}`. Run `python data/generators/generate.py` first.")
    st.stop()

shipments = query("SELECT shipment_id, product, origin, destination, carrier_name, vehicle_id FROM shipments ORDER BY shipment_id")
selected = st.segmented_control(
    "Shipment",
    options=shipments["shipment_id"].tolist(),
    default="DAI-042" if "DAI-042" in shipments["shipment_id"].values else shipments["shipment_id"].iloc[0],
    key="shipment",
    required=True,
)


@st.fragment(run_every=REFRESH)
def fleet_overview():
    df = query(
        """SELECT s.shipment_id, s.status,
                  (SELECT risk_level FROM incidents i WHERE i.shipment_id = s.shipment_id
                   ORDER BY updated_at DESC LIMIT 1) AS risk,
                  (SELECT decision FROM incidents i WHERE i.shipment_id = s.shipment_id
                   ORDER BY updated_at DESC LIMIT 1) AS decision
           FROM shipments s ORDER BY s.shipment_id"""
    )
    with st.container(horizontal=True):
        for row in df.itertuples():
            with st.container(border=True):
                st.markdown(f"**{row.shipment_id}**")
                st.markdown(badge(row.status, STATUS_COLORS))
                if row.risk:
                    st.markdown(f"{badge(row.risk, RISK_COLORS)} {row.decision.replace('_', ' ')}")
                else:
                    st.caption("No incident yet")


@st.fragment(run_every=REFRESH)
def shipment_detail(shipment_id: str):
    ship = query("SELECT * FROM shipments WHERE shipment_id = ?", (shipment_id,)).iloc[0]
    policy = query("SELECT max_temp_c, min_temp_c FROM policies WHERE category = ?", (ship["category"],))
    max_c = float(policy["max_temp_c"].iloc[0]) if not policy.empty else 6.0

    readings = query(
        "SELECT recorded_at, sensor_role, temp_c FROM temperature_readings WHERE shipment_id = ? ORDER BY recorded_at",
        (shipment_id,),
    )
    readings["time"] = pd.to_datetime(readings["recorded_at"].str[:16])

    left, right = st.columns([3, 2])
    with left:
        with st.container(border=True):
            st.subheader("Temperature trace")
            st.caption(
                f"{ship['product']} · {ship['origin']} → {ship['destination']} · "
                f"{ship['carrier_name']} {ship['vehicle_id']}"
            )
            lines = (
                alt.Chart(readings)
                .mark_line(point=alt.OverlayMarkDef(size=18))
                .encode(
                    x=alt.X("time:T", title=None, axis=alt.Axis(format="%H:%M")),
                    y=alt.Y("temp_c:Q", title="°C"),
                    color=alt.Color("sensor_role:N", title="Sensor",
                                    scale=alt.Scale(domain=["primary", "backup"],
                                                    range=["#f28e2b", "#4e9be8"])),
                    tooltip=["recorded_at", "sensor_role", "temp_c"],
                )
            )
            limit = alt.Chart(pd.DataFrame({"y": [max_c]})).mark_rule(strokeDash=[6, 4], color="red").encode(y="y:Q")
            label = (
                alt.Chart(pd.DataFrame({"y": [max_c], "text": [f"limit {max_c:g} °C"]}))
                .mark_text(align="left", dx=4, dy=-6, color="red")
                .encode(y="y:Q", text="text:N", x=alt.value(0))
            )
            st.altair_chart(lines + limit + label, alt=f"Temperature readings for {shipment_id}")

    primary = readings[readings["sensor_role"] == "primary"]
    over = primary[primary["temp_c"] > max_c]
    with right:
        with st.container(horizontal=True):
            st.metric("Peak (primary)", f"{primary['temp_c'].max():.1f} °C", border=True)
            st.metric("Minutes above limit", f"{len(over) * 5}", border=True)
            st.metric("Status", ship["status"].replace("_", " "), border=True)

        with st.container(border=True):
            st.subheader("Actions & approvals")
            audit = query(
                "SELECT at, actor, action, tool, approved_by, details FROM audit_log WHERE shipment_id = ? ORDER BY id",
                (shipment_id,),
            )
            audit["action_id"] = audit["details"].map(lambda d: (json.loads(d or "{}") or {}).get("action_id")
                                                      or (json.loads(d or "{}") or {}).get("incident_id"))
            audit["time"] = audit["at"].str[11:16]
            st.dataframe(
                audit[["time", "actor", "action", "tool", "approved_by", "action_id"]].fillna(""),
                hide_index=True,
                alt=f"Audit log for {shipment_id}",
                column_config={
                    "time": "Time",
                    "actor": "Actor",
                    "action": "Event",
                    "tool": "Tool",
                    "approved_by": "Approved by",
                    "action_id": "ID",
                },
            )

    incident = query(
        "SELECT incident_id, risk_level, decision, status, updated_at, report_md FROM incidents "
        "WHERE shipment_id = ? ORDER BY updated_at DESC LIMIT 1",
        (shipment_id,),
    )
    with st.container(border=True):
        st.subheader("Incident report")
        if incident.empty:
            st.info("No incident report yet. Ask the agent in TrueForge: "
                    f"*Temperature alert for {shipment_id}*", icon=":material/smart_toy:")
        else:
            inc = incident.iloc[0]
            st.markdown(
                f"{badge(inc['risk_level'] or 'UNKNOWN', RISK_COLORS)} "
                f":gray-badge[{inc['decision'].replace('_', ' ')}] "
                f":gray-badge[{inc['status'].replace('_', ' ')}] "
                f"`{inc['incident_id']}`"
            )
            st.markdown(inc["report_md"])


fleet_overview()
shipment_detail(selected)
