"""Offline only. Compare the PES Buck fixture and inspect a separate CH1 square wave."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import median_filter

from power_fault_diagnosis.adapters.exchange import read_packet


def square_wave(t, v):
    if len(t) < 16 or t.shape != v.shape or not np.isfinite([t, v]).all():
        raise ValueError("invalid CH1 samples")
    dt = np.diff(t)
    if dt.min() <= 0 or dt.max() > 1.02 * dt.min():
        raise ValueError("invalid timebase")
    low, high = np.percentile(v, [25, 75])
    if high <= low:
        raise ValueError("no distinct levels")
    bits = v > (low + high) / 2
    clean = median_filter(bits.astype(int), size=3, mode="nearest")
    rising = t[1:][np.diff(clean) == 1]
    falling = t[1:][np.diff(clean) == -1]
    periods = np.diff(rising)
    if not periods.size or periods.min() < 10 * dt.max() or np.ptp(periods) > 0.05 * periods.mean():
        raise ValueError("insufficient consistent complete periods")
    widths = []
    for start, stop in zip(rising[:-1], rising[1:]):
        edges = falling[(falling > start) & (falling < stop)]
        if len(edges) != 1:
            raise ValueError("ambiguous duty")
        widths.append(edges[0] - start)
    return dict(
        frequency_hz=1 / np.median(periods),
        duty=float(np.mean(widths / periods)),
        low_quartile_v=low,
        high_quartile_v=high,
        raw_pp_v=float(np.ptp(v)),
        complete_periods=len(periods),
        filtered_samples=int(np.sum(bits != clean)),
        scope="display estimate only; no converter diagnosis",
    )


def compare(folder):
    model = json.loads((folder / "parameters/model.json").read_text(encoding="utf8"))
    if model["topology"] != "buck":
        raise ValueError("Buck fixture required")
    end, hz = model["duration"], model["fs"]
    start = end - 20 / hz
    grid = start + np.arange(2000) / (100 * hz)
    results = {}
    for name in ("matlab", "multisim", "python"):
        t, v, _, i = np.loadtxt(folder / "waveforms" / (name + ".csv"), delimiter=",").T
        if (
            not np.isfinite([t, v, i]).all()
            or t[0] > 1e-12
            or t[-1] < end - 1e-12
            or np.any(np.diff(t) <= 0)
            or np.diff(t).max() > 0.051 / hz
        ):
            raise ValueError(f"incomplete or coarse {name} output")
        out = np.interp(grid, t, v)
        error = abs(out.mean() / model["vo"] - 1)
        ripple = float(np.ptp(out))
        results[name] = dict(
            mean_v=out.mean(),
            ripple_vpp=ripple,
            error_fraction=error,
            peak_v=v.max(),
            peak_a=i.max(),
            meets_voltage_and_ripple=bool(error <= model["error"] and ripple <= model["ripple"]),
        )
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--ch1-square-zip", type=Path)
    args = parser.parse_args()
    report = {"buck_simulations": compare(args.snapshot)}
    if args.ch1_square_zip:
        wave, meta = read_packet(args.ch1_square_zip, "rigol", {"CH1": "vout"})
        if meta.get("adc_clip"):
            raise ValueError("ADC clipping")
        report["separate_probe_test"] = square_wave(wave["time_s"], wave["vout"])
    print(json.dumps(report, indent=2, allow_nan=False))
