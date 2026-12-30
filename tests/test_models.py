from power_fault_diagnosis.core.models import (
    DatasetManifest,
    DiagnosticFinding,
    OperatingPoint,
    SignalDescriptor,
)


def test_manifest_model_keeps_unknown_values_explicit():
    manifest = DatasetManifest(
        schema_version="0.1.0",
        dataset_id="buck-test",
        source_kind="synthetic",
        source_tool=None,
        captured_at=None,
        topology="buck",
        operating_point=OperatingPoint(vin_v=24.0),
        signals=(SignalDescriptor("vout", "V", "output_voltage"),),
    )

    assert manifest.operating_point.vin_v == 24.0
    assert manifest.operating_point.vout_target_v is None
    assert manifest.signals[0].unit == "V"


def test_finding_has_traceable_evidence_fields():
    finding = DiagnosticFinding(
        code="BUCK-OUT-001",
        title="Output voltage below target",
        severity="warning",
        summary="Measured output is below configured target.",
        evidence=("vout.mean_v=10.8",),
    )

    assert finding.evidence == ("vout.mean_v=10.8",)
    assert finding.confidence is None
