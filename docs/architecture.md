# Architecture

> 此文为初始设计。当前支持范围及实际 CSV 接口见仓库 README 和 AI_GUIDE。

## System boundary

The application is split into four layers:

1. **Sources/adapters** acquire or import data from Rigol instruments, MATLAB and Multisim.
2. **Canonical measurement model** normalizes samples, units, timestamps, channel metadata and provenance.
3. **Analysis** performs validation, conditioning and feature extraction without knowing the source vendor.
4. **Diagnosis/reporting** evaluates deterministic, versioned rules and emits evidence-linked findings.

Adapters must never contain converter-specific diagnosis rules. Diagnosis must never issue instrument commands.

## Initial Buck workflow

1. Import a Rigol CSV/WFM capture or simulator export.
2. Validate sample rate, units, channel mapping, probe attenuation and timebase metadata.
3. Map channels to semantic signals (input voltage, switch node, inductor current, output voltage).
4. Extract steady-state windows and features: mean, RMS, peak-to-peak ripple, switching frequency, duty estimate and transient settling metrics.
5. Run transparent rules for a first set of faults: output undervoltage/overvoltage, excessive output ripple, missing/abnormal switching, abnormal duty estimate and current-limit-like waveform behavior.
6. Produce a report containing evidence, confidence/limitations and recommended next measurement—not an automatic repair command.

## Adapter contracts

Each adapter implements capability discovery and explicit import/acquisition methods. Optional capabilities must be reported rather than assumed. Connection lifecycle and transport details remain inside the adapter.

- Rigol: begin with offline CSV/WFM parsing; live VISA/SCPI read-only acquisition is a later opt-in capability.
- MATLAB: exchange versioned JSON metadata plus CSV/NPZ numeric arrays. A MATLAB-side helper may export results; Python should not require MATLAB Engine for offline operation.
- Multisim: support user-exported CSV data first. Do not assume a stable public automation API across editions; any automation backend must be capability-detected and optional.

## Extensibility

A future converter profile describes expected topology, signal roles, operating ranges and applicable diagnostic rules. Buck is the reference profile; Boost, Forward and Flyback profiles can be added without changing adapter contracts.
