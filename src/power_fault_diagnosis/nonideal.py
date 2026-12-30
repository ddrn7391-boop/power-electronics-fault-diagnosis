"""Low-order, cycle-sampled converter lab. Loss estimates are not device ratings."""
from functools import lru_cache
from math import sqrt, isfinite
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field
import numpy as np
from .converters import Stage, Kind, preset, operating
from .registry import tool

class Parts(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    esr: float=Field(.02,ge=0)
    dcr: float=Field(.035,ge=0)
    ron: float=Field(.025,ge=0)
    vf: float=Field(.4,ge=0)
    leakage_h: float|None=Field(None,ge=0)
    recovery_fraction: float=Field(0,ge=0,le=1)
    rise_s: float=Field(20e-9,ge=0)
    fall_s: float=Field(25e-9,ge=0)
    coss_f: float=Field(120e-12,ge=0)
    controller: Literal["PI","PD","PID"]="PI"
    kd: float=Field(2e-6,ge=0)
    filter_s: float=Field(50e-6,gt=0)
    kp: float=Field(.015,ge=0)
    ki: float=Field(65,ge=0)
    feedback: float=Field(1,gt=0)
    closed: bool=True

def isolated(k):
    return k in ("forward","flyback")

def run(k,b,p,step=1.,cycles=2400,resolution=12):
    """RK2 with exact PWM boundaries. Magnitudes internally, signed Vout externally."""
    D,i,_=operating(k,b)
    n=b.ratio
    forward=k=="forward"
    leak=p.leakage_h if p.leakage_h is not None else (1e-6 if isolated(k) else 0.)
    if leak and not isolated(k):
        raise ValueError("transformer leakage only for isolated stages")
    T=1/b.frequency
    ceiling=.98/(1+b.reset_to_primary) if forward else .95
    if D>=ceiling or D<.02 or (p.rise_s+p.fall_s)>.1*T:
        raise ValueError("outside PWM model")
    if not .25<=step<=2 or not 100<=cycles<=5000:
        raise ValueError("step or cycles outside range")
    D,i=initial(k,b,p,D,i,ceiling)
    v=b.target
    duty=D
    integral=filtered=0.
    esr=p.esr
    rows=[]
    for j in range(cycles):
        load=b.target/(b.amps*(step if j>=cycles//2 else 1))
        i,v,mean,low,high,imin,imax,turnoff,start,loss=cycle(k,b,p,i,v,duty,load,resolution)
        block={"boost":mean+p.vf,"forward":b.vin*(1+1/b.reset_to_primary),
               "flyback":b.vin+(mean+p.vf)/n,"inverting":b.vin+mean+p.vf}[k]
        turnon=start*(n if forward else 1.)
        switch=.5*(block*(turnon*p.rise_s+turnoff*p.fall_s)+p.coss_f*block**2)/T
        clamp=.5*leak*turnoff**2*(1-p.recovery_fraction)/T
        eff=(mean**2/load)/(mean**2/load+loss+switch+clamp)
        rows.append([mean,high-low,imax-imin,imax,duty,loss,switch,clamp,eff])
        if p.closed:
            error=1-p.feedback*mean/b.target
            duty,integral,filtered=update(p,T,D,ceiling,error,integral,filtered)
    return np.array(rows)

def update(p,T,D,ceiling,error,integral,filtered):
    trial=integral+p.ki*T*error if p.controller!="PD" and p.ki else 0.
    derivative=0.
    if p.controller!="PI" and p.kd:
        slope=(error-filtered)/(p.filter_s+T)
        filtered+=T*slope
        derivative=p.kd*slope
    else:
        filtered=0.
    demand=D+p.kp*error+trial+derivative
    duty=max(.01,min(ceiling,demand))
    if demand==duty or (demand-duty)*error<0:
        integral=trial
    return duty,integral,filtered

def cycle(k,b,p,i,v,duty,load,resolution):
    n=b.ratio
    forward=k=="forward"
    esr=p.esr
    T=1/b.frequency
    gain=load/(load+esr)
    low,high=float("inf"),-float("inf")
    mean=loss=0.
    imin=imax=i
    start=i
    for on,fraction in ((True,duty),(False,1-duty)):
        h=T*fraction/resolution
        a=1. if forward else (0. if on else 1/n)
        source=(b.vin*n if forward else b.vin) if on else (b.vin if k=="boost" else 0.)
        switch_ratio=(n if forward else 1.) if on else 0.
        r=p.dcr+p.ron*switch_ratio**2
        source-=a*p.vf
        if h>.15*min(sqrt(b.inductance*b.capacitance),(load+esr)*b.capacitance):
            raise ValueError("increase resolution")
        for _ in range(resolution):
            y=gain*(v+esr*a*i)
            low,high=min(low,y),max(high,y)
            mid=i+.5*h*(source-r*i-a*y)/b.inductance
            vm=v+.5*h*(a*i-y/load)/b.capacitance
            ym=gain*(vm+esr*a*mid)
            ic=a*mid-ym/load
            i+=h*(source-r*mid-a*ym)/b.inductance
            v+=h*ic/b.capacitance
            if min(i,mid,v)<=0 or not isfinite(i+v) or i>1e5 or v>100*b.target:
                raise ValueError("DCM or divergent transient; no valid CCM prediction")
            imin,imax=min(imin,i),max(imax,i)
            mean+=ym*h/T
            loss+=(r*mid**2+p.vf*a*mid+esr*ic**2)*h/T
        y=gain*(v+esr*a*i)
        low,high=min(low,y),max(high,y)
        if on:
            turnoff=i*(n if forward else 1.)
    return i,v,mean,low,high,imin,imax,turnoff,start,loss

NAMES=["mean_v","ripple_v","ripple_a","peak_a","duty","conduction_w","switch_w","clamp_w","efficiency"]

def steady_window(w, target):
    """Check the last 40 cycle averages against the documented voltage band."""
    return bool(len(w) >= 40 and np.ptp(w[-40:, 0]) < .002 * target)


def checked_metrics(k, b, w):
    if not steady_window(w, b.target):
        raise ValueError("unsettled voltage window")
    return metrics(k, w)


def metrics(k,w):
    data=dict(zip(NAMES,map(float,w[-20:].mean(axis=0))))
    if k=="inverting":
        data["mean_v"]*=-1
    return data

@tool
def simulate_nonideal(topology:Kind,stage:Stage|None=None,parts:Parts=Parts(),
                      load_factor:float=1.,cycles:int=2400)->dict[str,Any]:
    """CCM startup from nominal state. Multiply load conductance halfway. Losses postprocessed."""
    b=stage or preset(topology)
    w=run(topology,b,parts,load_factor,cycles)
    tail=w[cycles//2:,0]
    bad=np.flatnonzero(abs(tail-b.target)>.02*b.target)
    index=int(bad[-1]+1) if len(bad) else 0
    mode = parts.controller.lower() if parts.closed else "open"
    return dict(model=f"ccm-{mode}-1",stage=b.model_dump(),parts=parts.model_dump(),final=metrics(topology,w),
                before=metrics(topology,w[:cycles//2]),min_magnitude_v=float(tail.min()),
                max_magnitude_v=float(tail.max()),settling_2pct_s=index/b.frequency if index<=len(tail)-20 else None,
                steady_window=steady_window(w, b.target),
                limitation="CCM; loss-only leakage and switching; not a stability proof")

FAULTS={"esr_high":("esr",4.),"cap_loss":("capacitance",-.65),"L_low":("inductance",-.4),
        "dcr_high":("dcr",4.),"feedback_high":("feedback",.1),"slow_edge":("fall_s",5.),
        "leakage_high":("leakage_h",4.)}

def variant(k,b,p,key,severity):
    attr,scale=FAULTS[key]
    if key=="leakage_high" and not isolated(k):
        raise ValueError("no transformer")
    if attr in Stage.model_fields:
        return b.model_copy(update={attr:getattr(b,attr)*(1+severity*scale)}),p
    value=getattr(p,attr)
    return b,p.model_copy(update={attr:(1e-6 if value is None else value)*(1+severity*scale)})

@lru_cache(maxsize=32)
def library(k,bjson,pjson):
    b,p=Stage.model_validate_json(bjson),Parts.model_validate_json(pjson)
    try:
        ref = checked_metrics(k, b, run(k,b,p))
    except ValueError as exc:
        return None, {}, [{"fault":"nominal", "reason":str(exc)}]
    grid={}
    excluded=[]
    for key in FAULTS:
        if key=="leakage_high" and not isolated(k):
            continue
        for s in (.4,.7,1.):
            try:
                stage, parts = variant(k,b,p,key,s)
                grid[key,s] = checked_metrics(k, stage, run(k,stage,parts))
            except ValueError as exc:
                excluded.append({"fault":key, "severity":s, "reason":str(exc)})
    # Interpolate only within each parameter sweep, never between mechanisms.
    for key in FAULTS:
        prev,level=ref,0.
        for s in (.4,.7,1.):
            if (key,s) not in grid:
                break
            point=grid[key,s]
            for j in range(1,10):
                grid[key,level+(s-level)*j/10]={name:prev[name]+(point[name]-prev[name])*j/10 for name in NAMES}
            prev,level=point,s
    return ref,grid,excluded

class Observation(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)
    mean_v: float
    ripple_v: float=Field(ge=0)
    ripple_a: float|None=Field(None,ge=0)
    peak_a: float|None=Field(None,ge=0)
    duty: float|None=Field(None,gt=0,lt=1)
    switch_w: float|None=Field(None,ge=0)
    clamp_w: float|None=Field(None,ge=0)
    efficiency: float|None=Field(None,gt=0,le=1)

@tool
def diagnose_converter(topology:Kind,observed:Observation,stage:Stage|None=None,
                       parts:Parts=Parts())->dict[str,Any]:
    """Rank fault templates using SI measurements under matched steady-state conditions."""
    b=stage or preset(topology)
    ref,grid,excluded=library(topology,b.model_dump_json(),parts.model_dump_json())
    values=observed.model_dump(exclude_none=True)
    floors=dict(mean_v=.005*b.target,ripple_v=.001,ripple_a=.015,peak_a=.02,
                duty=.002,switch_w=.01,clamp_w=.005,efficiency=.005)
    if ref is None:
        return dict(status="unknown", candidates=[], reference=None, baseline_error=None,
                    missing=sorted(set(floors)-values.keys()), excluded_templates=excluded,
                    caution="No valid steady reference. Check CCM and settling.")
    def residual(m):
        return {k:(x-m[k])/max(floors[k],abs(ref[k])*.05 if k in ("ripple_v","ripple_a") else 0)
                for k,x in values.items()}
    def cost(m):
        return sum(v*v for v in residual(m).values())
    baseline=cost(ref)
    scores={}
    for (key,s),m in grid.items():
        error=cost(m)
        if error<.85*baseline and error<scores.get(key,{}).get("error",float("inf")):
            scores[key]=dict(fault=key,severity=s,error=error,residual=residual(m))
    best=sorted(scores.values(),key=lambda item:item["error"])[:3]
    status="unknown"
    if baseline<1:
        status="within_observed_tolerances"
    elif len(values)>=3 and best and best[0]["error"]<2*len(values) and (
            len(best)==1 or best[1]["error"]-best[0]["error"]>1):
        status="candidate"
    return dict(status=status,candidates=best,reference=ref,baseline_error=baseline,
                missing=list(sorted(set(floors)-values.keys())), excluded_templates=excluded,
                caution="Single-fault screen. Leakage and edge loss require independent loss evidence.")

@tool
def benchmark_converter(topology:Kind,seed:int=308)->dict[str,Any]:
    """One synthetic holdout per mechanism, with and without separately measured losses."""
    b=preset(topology)
    p=Parts()
    rng=np.random.default_rng(seed)
    rows=[]
    for key in FAULTS:
        if key=="leakage_high" and not isolated(topology):
            continue
        s=float(rng.uniform(.48,.89))
        try:
            w=run(topology,*variant(topology,b,p,key,s),resolution=16)
            m=checked_metrics(topology,b,w)
        except ValueError as exc:
            rows.append(dict(truth=key,error=str(exc)))
            continue
        data={k:m[k] for k in ("mean_v","ripple_v","ripple_a","peak_a","duty")}
        row=dict(truth=key,severity=s)
        for label in ("wave","with_losses"):
            if label=="with_losses":
                data.update(switch_w=m["switch_w"],clamp_w=m["clamp_w"])
            out=diagnose_converter(topology,Observation(**data))
            row[label]=out["candidates"][0]["fault"] if out["status"]=="candidate" else out["status"]
        rows.append(row)
    return dict(source="synthetic",cases=rows,seed=seed)

@tool
def diagnose_stage_capture(topology:Kind,stage:Stage,filename:str,
                           source:Literal["rigol","matlab","multisim"],
                           channels:dict[str,Literal["vout","il"]],parts:Parts=Parts(),
                           amp_per_v:float|None=None,raw_dc_confirmed:bool=False)->dict[str,Any]:
    """Import steady SI traces from inbox. il must be continuous state current, not switch current."""
    from .storage import root
    from .adapters.exchange import read_packet,values
    from .analysis.features import features
    path=root()/"inbox"/filename
    if path.resolve().parent!=(root()/"inbox").resolve() or path.suffix.lower() not in (".zip",".csv",".json"):
        raise ValueError("inbox only")
    wave,meta=read_packet(path,source,channels,amp_per_v)
    rates=[float(x) for x in values(meta,"actual_sample_rate_hz") if x]
    a=features(wave,stage.frequency,True,min(rates,default=None))
    if source=="rigol" and (not raw_dc_confirmed or any(values(meta,"clipped")) or
          meta.get("adc_clip") or
          any(str(x).strip().upper() == "NORM" for x in values(meta, "mode")) or
          any(str(x).strip().upper() == "AC" for x in values(meta, "coupling"))):
        a["quality"].append("verify RAW/DC and clipping")
    chunks=np.array_split(wave["vout"],4)
    if np.ptp([np.mean(c) for c in chunks])>.01*stage.target:
        a["quality"].append("nonstationary")
    if a["quality"]:
        return dict(status="unknown",quality=a["quality"])
    obs=Observation(mean_v=a["mean_v"],ripple_v=a["ripple_v"],ripple_a=a.get("ipp"),peak_a=a.get("peak_a"))
    return dict(source=source,observed=obs.model_dump(),**diagnose_converter(topology,obs,stage,parts))

def initial(k,b,p,D,i,ceiling):
    n=b.ratio
    T=1/b.frequency
    forward=k=="forward"
    if p.closed:
        # Resistive feed-forward for an initial operating point, followed by sampled control.
        off_v=b.target+p.vf
        if forward:
            if b.vin*n<=p.ron*n*n*i: raise ValueError("insufficient input")
            D=(off_v+p.dcr*i)/(b.vin*n-p.ron*n*n*i)
        else:
            drop=off_v/n-(b.vin if k=="boost" else 0)
            if b.vin+drop<=p.ron*i: raise ValueError("insufficient input")
            D=(drop+p.dcr*i)/(b.vin+drop-p.ron*i)
        if not .02<=D<ceiling:
            raise ValueError("insufficient duty headroom")
        i-=.5*T*D*((b.vin*n-off_v if forward else b.vin)-i*(p.dcr+p.ron*(n*n if forward else 1)))/b.inductance
    return D,i
