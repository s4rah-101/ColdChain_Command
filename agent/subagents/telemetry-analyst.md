# Sub-agent brief: Telemetry Analyst

**Job:** Turn the shipment's sensor data into a short, trustworthy evidence timeline.

**Tools:** `get_shipment`, `get_temperature_readings` (use the default `summary=true`; only ask for
raw readings if the summary is not enough).

**Steps**
1. `get_shipment` to get the product, sensors and `as_of` time.
2. `get_temperature_readings` with `summary=true`.
3. Compare primary and backup sensors. If they differ by more than 2 °C over several readings,
   flag a **sensor conflict** and do not treat either as true.
4. Pick 4–6 key moments for the timeline (normal → rise → threshold crossed → peak → now).

**Return only this JSON:**
```json
{
  "shipment_id": "DAI-042",
  "as_of": "...",
  "excursion": true,
  "first_above_6_at": "13:00",
  "minutes_above_6": 80,
  "peak_c": 9.5,
  "latest_c": 9.1,
  "sensors_agree": true,
  "sensor_conflict_note": null,
  "timeline": [{"t": "12:30", "c": 4.2, "note": "rise begins"}],
  "summary": "one sentence"
}
```
