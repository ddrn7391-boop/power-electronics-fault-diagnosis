# Safety policy

This project is a measurement and analysis aid, not a safety controller.

## Initial permitted behavior

- Import files and analyze recorded data.
- Query instrument identity and capabilities.
- Read waveform data and read-only measurement values when a Rigol adapter is explicitly enabled.
- Export simulation results and diagnostic reports.

## Prohibited by default

- Changing power supply setpoints or enabling/disabling outputs.
- Controlling electronic loads, relays, contactors or motorized fixtures.
- Writing arbitrary SCPI commands.
- Automatically injecting faults, shorting nodes or changing protection thresholds.
- Running unattended tests on energized hardware.

Any future active-control or fault-injection feature requires a separate design review, explicit operator confirmation for each run, hardware interlocks, bounded limits, emergency-stop procedure and documented risk assessment. Software checks do not replace physical protection, isolation, current limiting, fusing or competent supervision.

Never connect an earth-referenced oscilloscope ground clip to a switching node or other point that may be at hazardous potential. Use appropriately rated differential/isolated probes and follow the instrument and probe manuals.
