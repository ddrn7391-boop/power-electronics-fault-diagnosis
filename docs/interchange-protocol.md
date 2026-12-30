# Interchange protocol (v0.1)

> 此文为初始设计。当前支持范围及实际 CSV 接口见仓库 README 和 AI_GUIDE。

The canonical exchange is a directory containing:

- `manifest.json`: schema version, dataset ID, source, capture time, converter profile, operating conditions and channel definitions.
- `signals/<signal-name>.csv`: one signal per file, with `time_s,value` columns.
- Optional `simulation.json`: simulator name/version, model identifier, solver and run settings.
- Optional `notes.md`: operator observations.

## Manifest example

```json
{
  "schema_version": "0.1.0",
  "dataset_id": "buck-example-001",
  "source": {"kind": "synthetic", "tool": "example-generator", "version": "0.1"},
  "converter": {"topology": "buck", "profile_version": "0.1"},
  "operating_point": {"vin_v": 24.0, "vout_target_v": 12.0, "load_ohm": 12.0},
  "signals": [
    {"name": "vout", "file": "signals/vout.csv", "unit": "V", "role": "output_voltage"},
    {"name": "il", "file": "signals/il.csv", "unit": "A", "role": "inductor_current"}
  ],
  "provenance": {"is_simulated": true}
}
```

## Rules

- Time is seconds from capture start; values use SI units.
- Each signal has a strictly increasing time axis. Different signals may have different sample rates.
- No implicit unit conversion, probe attenuation or channel-role inference.
- Unknown metadata stays null/unknown.
- Schema changes require a version increment and migration notes.
- Original source files should be retained unchanged alongside normalized exports where licensing and storage permit.
