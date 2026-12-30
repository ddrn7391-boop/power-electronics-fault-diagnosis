"""Canonical, vendor-neutral measurement models."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class SignalDescriptor:
    name: str
    unit: str
    role: str
    file: str | None = None
    channel: str | None = None
    probe_attenuation: float | None = None


@dataclass(frozen=True)
class OperatingPoint:
    vin_v: float | None = None
    vout_target_v: float | None = None
    load_ohm: float | None = None
    switching_frequency_hz: float | None = None


@dataclass(frozen=True)
class DatasetManifest:
    schema_version: str
    dataset_id: str
    source_kind: str
    source_tool: str | None
    captured_at: datetime | None
    topology: str
    operating_point: OperatingPoint = field(default_factory=OperatingPoint)
    signals: tuple[SignalDescriptor, ...] = ()
    provenance: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class DiagnosticFinding:
    code: str
    title: str
    severity: str
    summary: str
    evidence: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    confidence: float | None = None
