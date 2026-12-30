"""Event-driven rectifier conduction and a separate flyback turn-off transient."""

from typing import Any
from functools import lru_cache
from math import exp, isfinite, pi, sqrt

import numpy as np
from scipy.integrate import solve_ivp
from scipy.linalg import expm
from scipy.optimize import brentq

from .converters import Kind, Stage, operating, preset
from .nonideal import Parts, initial, update
from .registry import tool


@tool
def simulate_modes(
    topology: Kind,
    stage: Stage | None = None,
    parts: Parts | None = None,
    load_factor: float = 1.0,
    cycles: int = 1200,
) -> dict[str, Any]:
    """Simulate CCM/BCM/DCM with a midpoint conductance step and zero-current events."""
    b, p = stage or preset(topology), parts or Parts()
    if not 100 <= cycles <= 5000 or not 0.01 <= load_factor <= 5:
        raise ValueError("invalid duration or load factor")
    forward = topology == "forward"
    boost = topology == "boost"
    n, period = b.ratio, 1 / b.frequency
    ceiling = 0.98 / (1 + b.reset_to_primary) if forward else 0.95
    base, current = initial(topology, b, p, *operating(topology, b)[:2], ceiling)
    if not 0.01 <= base <= ceiling:
        raise ValueError("outside PWM range")
    state = np.array([max(0.0, current), b.target, 1.0, 0.0])
    duty = base
    integral = filtered = 0.0
    rows = []
    counts = dict(CCM=0, BCM=0, DCM=0)
    changes = []

    @lru_cache(maxsize=128)
    def transition(on, load, duration):
        # State: current, capacitor voltage, affine constant, voltage integral.
        a = 1.0 if forward else (0.0 if on else 1 / n)
        src = (b.vin * n if forward else b.vin) if on else (b.vin if boost else 0.0)
        r = p.dcr + (p.ron * (n if forward else 1.0) ** 2 if on else 0.0)
        gain = load / (load + p.esr)
        y = gain * np.array([p.esr * a, 1.0, 0.0, 0.0])
        di = (np.array([-r, 0.0, src - a * p.vf, 0.0]) - a * y) / b.inductance
        dv = (np.array([a, 0.0, 0.0, 0.0]) - y / load) / b.capacitance
        return expm(np.vstack((di, dv, y * 0, y)) * duration)

    def remaining(t):
        return (transition(False, load, t) @ peak)[0]

    for j in range(cycles):
        load = b.target / (b.amps * (load_factor if j >= cycles // 2 else 1.0))
        gain = load / (load + p.esr)
        if period * max(1.0, 1 / n if not forward else 1.0) > 0.5 * sqrt(
            b.inductance * b.capacitance
        ):
            raise ValueError("LC dynamics outside single-crossing approximation")
        state[3] = 0.0
        peak = transition(True, load, duty * period) @ state
        if peak[0] <= 0 or peak[1] <= 0 or (forward and peak[0] < state[0]):
            raise ValueError("unsupported on interval")
        off = (1 - duty) * period
        end = transition(False, load, off) @ peak
        idle = 0.0
        tol = 1e-8 * max(1.0, peak[0])
        mode = "CCM" if end[0] > tol else "BCM"
        if end[0] < 0:
            zero = brentq(remaining, 0.0, off, xtol=period * 1e-12)
            idle = off - zero
            end = transition(False, load, zero) @ peak
            end[0] = 0.0
            tau = (load + p.esr) * b.capacitance
            decay = exp(-idle / tau)
            end[3] += gain * end[1] * tau * (1 - decay)
            end[1] *= decay
            if idle > period * 1e-8:
                mode = "DCM"
        if boost and gain * end[1] + p.vf <= b.vin:
            raise ValueError("boost diode re-conduction outside model")
        if not np.isfinite(end).all() or end[1] <= 0 or end[0] > 1e5 or end[1] > 100 * b.target:
            raise ValueError("invalid transient")
        mean = float(end[3] / period)
        counts[mode] += 1
        if not rows or rows[-1]["mode"] != mode:
            changes.append(dict(cycle=j + 1, mode=mode))
        rows.append(
            dict(
                mode=mode,
                mean_v=-mean if topology == "inverting" else mean,
                duty=duty,
                idle_fraction=float(idle / period),
                end_a=float(end[0]),
                turnoff_a=float(peak[0] * (n if forward else 1.0)),
            )
        )
        state = end
        if p.closed:
            duty, integral, filtered = update(
                p, period, base, ceiling, 1 - p.feedback * mean / b.target, integral, filtered
            )
    return dict(
        model="rectifier-event-1",
        before=rows[cycles // 2 - 1],
        final=rows[-1],
        counts=counts,
        transitions=changes[:64],
        transition_count=len(changes) - 1,
        steady_window=bool(np.ptp([r["mean_v"] for r in rows[-40:]]) < 0.002 * b.target),
        limitation="Nominal start; single off-time zero; no switching or leakage loss.",
    )


@tool
def simulate_flyback_rcd(
    vin: float = 24.0,
    reflected_v: float = 12.4,
    turnoff_a: float = 2.0,
    leakage_h: float = 1e-6,
    parasitic_f: float = 120e-12,
    winding_ohm: float = 0.1,
    clamp_f: float = 10e-9,
    bleed_ohm: float = 10000.0,
    initial_clamp_v: float = 30.0,
    diode_v: float = 0.7,
    path_ohm: float = 2.0,
    enabled: bool = True,
) -> dict[str, Any]:
    """Flyback leakage ringing for six natural periods from the reflected plateau, SI units."""
    positive = (vin, reflected_v, turnoff_a, leakage_h, parasitic_f, clamp_f, bleed_ohm, path_ohm)
    if not all(isfinite(x) and x > 0 for x in positive) or not all(
        isfinite(x) and x >= 0 for x in (initial_clamp_v, diode_v, winding_ohm)
    ):
        raise ValueError("invalid flyback parameters")
    if not (
        1e-9 <= leakage_h <= 1e-3
        and 1e-12 <= parasitic_f <= 1e-7
        and 1e-11 <= clamp_f <= 1e-3
        and 0.01 <= path_ohm <= 100
        and 1 <= bleed_ohm <= 1e8
        and winding_ohm <= 100
        and max(vin, reflected_v, turnoff_a, initial_clamp_v, diode_v) <= 1e4
    ):
        raise ValueError("outside transient model range")
    period = 2 * pi * sqrt(leakage_h * parasitic_f)

    # v and c are relative to the input rail. The diode cannot conduct backwards.
    def rhs(t, y):
        i, v, c, _, _ = y
        diode = max(0.0, (v - c - diode_v) / path_ohm) if enabled else 0.0
        bleed = c / bleed_ohm if enabled else 0.0
        return [
            (reflected_v - v - winding_ohm * i) / leakage_h,
            (i - diode) / parasitic_f,
            (diode - bleed) / clamp_f,
            bleed * c,
            diode,
        ]

    def crest(t, y):
        return rhs(t, y)[1]

    crest.direction = -1
    sol = solve_ivp(
        rhs,
        (0.0, 6 * period),
        [turnoff_a, reflected_v, initial_clamp_v, 0.0, 0.0],
        method="Radau",
        events=crest,
        max_step=period / 80,
        rtol=1e-8,
        atol=[1e-10, 1e-9, 1e-9, 1e-17, 1e-17],
        dense_output=True,
    )
    if not sol.success:
        raise ValueError(sol.message)
    peak = max(float(sol.y[1].max()), *(float(row[1]) for row in sol.y_events[0]), reflected_v)
    t = np.linspace(0.0, 6 * period, 241)
    _, v, c, _, _ = sol.sol(t)
    return dict(
        model="flyback-turnoff-1",
        enabled=enabled,
        peak_vds_v=vin + peak,
        overshoot_v=peak - reflected_v,
        natural_hz=1 / period,
        end_clamp_v=float(c[-1]),
        bleed_energy_j=float(sol.y[3, -1]),
        diode_charge_c=float(sol.y[4, -1]),
        duration_s=6 * period,
        trace=dict(time_s=t.tolist(), vds_v=(vin + v).tolist(), clamp_v=c.tolist()),
        limitation="Fixed reflected source, linear capacitances, single transient only.",
    )
