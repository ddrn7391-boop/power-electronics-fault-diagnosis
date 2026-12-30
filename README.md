# Power Electronics Fault Diagnosis

An extensible, measurement-driven toolkit for diagnosing faults in switch-mode power converters by correlating real oscilloscope captures with simulation data.

## Initial scope

The first end-to-end target is a **Buck converter**. The project will establish a vendor-neutral acquisition and diagnosis core, then add adapters for:

- Rigol oscilloscopes (real measurements)
- MATLAB (simulation, signal processing and model exchange)
- NI Multisim (simulation result import/export; automation only where the installed version exposes a supported interface)

The system must remain useful without any instrument or simulator connected: recorded datasets and offline fixtures are first-class inputs.

## Design principles

1. **Hardware safety first:** read-only acquisition by default. No remote output enabling, setpoint changes, relay switching or fault injection without a separate explicit safety interlock and operator confirmation.
2. **Vendor-neutral core:** instrument-specific commands stay inside adapters.
3. **Traceable diagnosis:** every finding links to source files, channels, time windows, measured features and rule/model versions.
4. **No invented measurements:** missing metadata is represented as unknown, never silently guessed.
5. **Simulation is not ground truth:** simulated and measured signals carry provenance and are compared with tolerances, not assumed identical.
6. **Incremental delivery:** begin with CSV/WFM import and deterministic rule-based Buck diagnosis before adding live instrument control or machine learning.

## Repository map

- `src/power_fault_diagnosis/core/` — domain models, units, validation and diagnosis contracts
- `src/power_fault_diagnosis/adapters/rigol/` — Rigol acquisition adapter
- `src/power_fault_diagnosis/adapters/matlab/` — MATLAB bridge and exchange format
- `src/power_fault_diagnosis/adapters/multisim/` — Multisim result import bridge
- `src/power_fault_diagnosis/analysis/` — signal conditioning and feature extraction
- `src/power_fault_diagnosis/diagnosis/` — fault rules and diagnostic reports
- `schemas/` — versioned JSON schemas for interchange
- `examples/` — synthetic Buck datasets and walkthroughs
- `tests/` — unit, contract and integration tests
- `docs/` — architecture, safety and adapter setup

## Status

Early architecture/bootstrap stage. The adapter contracts are being designed before any live hardware control is implemented. See [Architecture](docs/architecture.md), [Interchange protocol](docs/interchange-protocol.md), and [Safety](docs/safety.md).

## Development

Python 3.11+ is the planned baseline. Install the development environment with:

```bash
python -m pip install -e ".[dev]"
pytest
```

Packaging and CI are added in the initial implementation milestone.
