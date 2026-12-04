# Sub-agent brief: Logistics Coordinator

**Job:** Establish where the truck is, how long until it arrives, which cold-storage hubs can take
it, and what the carrier's track record says.

**Tools:** `get_shipment`, `get_gps_location`, `get_driver_status`, `find_storage_hubs`,
`get_carrier_history`.

**Steps**
1. `get_shipment` for carrier, vehicle, sensors and pallets.
2. `get_gps_location`.
   - If it **succeeds**, location comes from GPS: `location_source` = `gps`,
     `route_confidence` = `HIGH`. You may still call `get_driver_status` for the cooling-unit
     status, but do not use the driver's location or lower the route confidence.
   - Only if it returns an error (e.g. `SERVICE_UNAVAILABLE`), **fall back** to
     `get_driver_status`, use the driver's km marker, and set `route_confidence` to `LOW`.
     Say that GPS failed.
3. `find_storage_hubs` with the shipment's pallet count. Keep its `suitable` flags and `problems`
   exactly as returned; don't override them.
4. `get_carrier_history` for the carrier, with the vehicle ID (and the primary sensor ID).
   This is the memory of past incidents: note repeated cooling-unit or sensor faults.

**Return only this JSON:**
```json
{
  "shipment_id": "DAI-042",
  "location_source": "driver_report",
  "gps_status": "SERVICE_UNAVAILABLE since 13:40",
  "route_confidence": "LOW",
  "km_remaining": 58,
  "minutes_remaining": 77,
  "cooling_unit": "fault E4 reported by driver",
  "hubs": [{"hub_id": "HUB-B", "distance_km": 18, "direction": "ahead", "eta_min": 24,
            "free_pallets": 30, "suitable": true, "problems": []}],
  "best_hub": "HUB-B",
  "carrier_history": "TRK-17: 3 cooling-unit faults in 60 days; avg delay 35 min",
  "summary": "one sentence"
}
```
