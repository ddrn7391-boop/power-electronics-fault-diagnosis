"""Ideal switches, resistive load, steady CCM. Independent of Buck fault templates."""
from typing import Literal, Any
import numpy as np
from scipy.linalg import expm
from pydantic import BaseModel, Field, ConfigDict
from .registry import tool

Kind = Literal["boost", "forward", "flyback", "inverting"]
PRESETS = {
    "boost": (12, 24, 1, 100e-6, 1),
    "forward": (24, 5, 3, 47e-6, .5),
    "flyback": (24, 12, 1, 150e-6, 1),
    "inverting": (12, 5, 2, 68e-6, 1),
}

class Stage(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    vin: float = Field(gt=0)
    target: float = Field(gt=0)
    amps: float = Field(gt=0)
    inductance: float = Field(gt=0)
    ratio: float = Field(1, gt=0)
    capacitance: float = Field(220e-6, gt=0)
    frequency: float = Field(100000, gt=0)
    reset_to_primary: float = Field(1, gt=0)

def preset(kind):
    vin, target, amps, inductance, ratio = PRESETS[kind]
    return Stage(vin=vin, target=target, amps=amps, inductance=inductance, ratio=ratio)

def operating(kind, b):
    n = b.ratio
    if kind in ("boost", "inverting") and n != 1:
        raise ValueError("nonisolated: ratio must be 1")
    if kind == "forward":
        duty = b.target/(b.vin*n)
        if duty*(1+b.reset_to_primary) >= 1:
            raise ValueError("insufficient forward reset interval")
        return duty, b.amps, b.vin*n-b.target
    duty = 1-b.vin/b.target if kind=="boost" else b.target/(b.target+n*b.vin)
    if not 0 < duty < 1:
        raise ValueError("invalid conversion ratio")
    return duty, n*b.amps/(1-duty), b.vin

def solve(kind, b, points=256):
    duty, mean_i, on_v = operating(kind,b)
    period = 1/b.frequency
    load = b.target/b.amps
    # State = inductor current (primary magnetizing for flyback), |Vo|, affine 1.
    def matrix(source, transfer):
        L,C = b.inductance,b.capacitance
        return np.array([[0,-transfer/L,source/L],
                         [transfer/C,-1/(load*C),0],[0,0,0]])
    if kind=="forward":
        on,off = matrix(b.vin*b.ratio,1),matrix(0,1)
    else:
        on,off = matrix(b.vin,0),matrix(b.vin if kind=="boost" else 0,1/b.ratio)
    ton = period*duty
    cycle = expm(off*(period-ton)) @ expm(on*ton)
    initial = np.linalg.solve(np.eye(2)-cycle[:2,:2],cycle[:2,2])
    state = np.r_[initial,1.]
    samples = []
    for matrix_,duration in [(on,ton),(off,period-ton)]:
        step = expm(matrix_*duration/points)
        for _ in range(points):
            samples.append(state)
            state = step @ state
    i,v,_ = np.array(samples).T
    if not np.isfinite(samples).all() or min(i)<=0 or min(v)<=0:
        raise ValueError("outside positive CCM; DCM model required")
    def avg(x):
        correction=(2*duty-1)*(x[points]-x[0])/(2*points)
        return duty*x[:points].mean()+(1-duty)*x[points:].mean()+correction
    pin = b.vin*(b.ratio*duty*i[:points].mean() if kind=="forward" else
                 avg(i) if kind=="boost" else duty*i[:points].mean())
    # Trapezoidal endpoint correction for input current gated at turn-off.
    if kind!="boost":
        pin += b.vin*(b.ratio if kind=="forward" else 1)*duty*(i[points]-i[0])/(2*points)
    polarity = -1 if kind=="inverting" else 1
    return dict(duty=float(duty), mean_v=float(polarity*avg(v)), ripple_v=float(np.ptp(v)),
                peak_a=float(i.max()),minimum_a=float(i.min()),ripple_a=float(np.ptp(i)),
                triangular_ripple_a=float(on_v*ton/b.inductance),
                balance_error=float(abs(pin-avg(v*v)/load)/pin),
                periodic_error=float(np.max(abs(state[:2]-initial))),
                reset_free_fraction=float(1-duty*(1+b.reset_to_primary)) if kind=="forward" else None)

@tool
def test_converter(topology:Kind, stage:Stage|None=None, count:int=1000,
                   seed:int=42, ripple_limit_v:float=.05)->dict[str,Any]:
    """Ideal periodic CCM solution and analytic tolerance screen. Target is magnitude."""
    if not 1<=count<=10000 or seed<0 or not 0<ripple_limit_v<np.inf:
        raise ValueError("invalid test settings")
    b=stage or preset(topology)
    duty,i,on_v=operating(topology,b)
    nominal=solve(topology,b)
    l,c,f=np.random.default_rng(seed).uniform([.8,.8,.95],[1.2,1.2,1.05],(count,3)).T
    delta=on_v*duty/(l*b.inductance*f*b.frequency)
    valid=delta<2*i
    charge=delta/8 if topology=="forward" else b.amps*duty
    if topology!="forward":
        # Additional positive capacitor charge when secondary current drops below load.
        valley=(i-delta/2)/b.ratio
        charge=charge+.5*(1-duty)*np.maximum(b.amps-valley,0)**2/(delta/b.ratio)
    ripple=charge/(c*b.capacitance*f*b.frequency)
    # Anchor the on-interval exponential discharge to the periodic mean.
    # Mean ramp offset depends on the off-time triangular secondary current.
    if topology!="forward":
        cap=c*b.capacitance
        period=1/(f*b.frequency)
        correction=(delta/b.ratio)*(1-duty)**2*period/(12*cap)
        drop=-np.expm1(-duty*period*b.amps/(b.target*cap))
        ripple=np.where(valley>=b.amps,(b.target-correction)*drop/(1-drop/2),ripple)
    worst=int(np.argmax(np.where(valid,ripple,-1)))
    replay=None
    if valid.any():
        variant=b.model_copy(update=dict(inductance=b.inductance*l[worst],
                    capacitance=b.capacitance*c[worst],frequency=b.frequency*f[worst]))
        try:
            replay=dict(stage=variant.model_dump(),result=solve(topology,variant))
        except ValueError as error:
            replay=dict(unverified=str(error))
    return dict(topology=topology,stage=b.model_dump(),nominal=nominal,
                model="ideal CCM; triangular screen; no ESR or switching spikes",
                samples=count,seed=seed,limit_v=ripple_limit_v,
                outside_ccm=int(sum(~valid)),estimated_pass=int(sum(valid&(ripple<ripple_limit_v))),
                worst_estimate_v=float(ripple[worst]) if valid.any() else None,replay=replay)
