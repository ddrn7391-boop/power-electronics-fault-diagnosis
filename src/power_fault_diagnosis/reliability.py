"""Reliability tools sharing the diagnosis tool registry, local store and batch scheduler."""
from typing import Literal,Any,Annotated
from pathlib import Path
import uuid
import numpy as np
from pydantic import Field
from .api import tool,Count,Seed,import_waveform,Node
from .risk import (Design,DEFAULT,sample,summary,evaluate,stress,corners,
                   sensitivity,optimize,row)
from .storage import root,folder,read,write,load,fixture
from .jobs import control,worker
from .buck import Buck,simulate
from .diagnosis.rules import diagnose

Method=Literal["random","lhs","sobol","adaptive"]
Result=dict[str,Any]

def store(name,d,result,**settings):
    p=root()/"jobs"/uuid.uuid4().hex
    p.mkdir()
    write(p/"config.json",dict(analysis=name,design=d.model_dump(),**settings))
    write(p/"state.json",dict(status="completed",result=result))
    return dict(job_id=p.name,**result)

@tool
def define_parameter_distribution(design:Design=Design())->Result:
    """Validate SI Buck assumptions. Matrix order follows distribution key order."""
    return dict(config=design.model_dump(),order=list(design.distributions),defaults=DEFAULT)

@tool
def generate_samples(count:Count=100,seed:Seed=0,design:Design=Design(),
                     method:Literal["random","lhs","sobol"]="lhs")->Result:
    """Save parameter draws locally without returning sample arrays."""
    x=sample(design,count,seed,method)
    data=store("samples",design,dict(count=count),seed=seed,method=method)
    path=folder("jobs",data["job_id"])/"samples.npz"
    np.savez(path,**x)
    return dict(**data,path=str(path))

def execute(p,cfg):
    design=Design(**cfg["design"])
    method=cfg["method"]
    adaptive=method=="adaptive"
    x=sample(design,cfg["count"],cfg["seed"],"random" if adaptive else method)
    n=cfg["count"]
    for i in range(0,n,250):
        if (p/"cancel").exists():
            write(p/"state.json",dict(status="cancelled",done=i))
            return
        stop=min(i+250,n)
        path=p/f"batch-{i}.json"
        if not path.exists():
            write(path,summary(design,{k:v[i:stop] for k,v in x.items()}))
        write(p/"state.json",dict(status="running",done=stop))
        if adaptive and stop>=500:
            a,b=summary(design,{k:v[:stop] for k,v in x.items()},True)["wilson95"]
            if b-a<=cfg["width"]:
                break
    x={k:v[:stop] for k,v in x.items()}
    np.savez(p/"samples.npz",**x)
    result=summary(design,x,method=="random")
    if adaptive:
        result["stopping"]="Wilson width heuristic or budget, no fixed-sample CI"
    write(p/"state.json",dict(status="completed",done=stop,result=result))

@tool
def run_monte_carlo(count:Count=1000,seed:Seed=42,design:Design=Design(),method:Method="random",
                    background:bool=False,width:Annotated[float,Field(gt=0,lt=1)]=.03)->Result:
    """Screen regulated Buck samples. Pass rate covers output voltage and ripple only."""
    p=root()/"jobs"/uuid.uuid4().hex
    p.mkdir()
    write(p/"config.json",dict(analysis="mc",design=design.model_dump(),method=method,
                                seed=seed,count=count,width=width))
    write(p/"state.json",dict(status="queued",done=0))
    if background:
        return control(p.name,"resume")
    worker(p)
    return control(p.name)

@tool
def run_worst_case_analysis(design:Design=Design(),seed:Seed=42)->Result:
    """All box corners plus 1024 interior samples. No claim of global optimality."""
    x=corners(design)
    y=sample(design,1024,seed,"lhs")
    data=summary(design,{k:np.r_[v,y[k]] for k,v in x.items()})
    data.pop("pass_fraction")
    return store("wca",design,data,seed=seed)

@tool
def run_sensitivity_analysis(design:Design=Design(),count:Count=1024,seed:Seed=42,
        metric:str="risk",method:Literal["sobol","local","elementary"]="sobol")->Result:
    """Jansen Sobol estimates or elementary effects in quantile space."""
    return store("sensitivity",design,sensitivity(design,count,seed,metric,method),seed=seed,count=count)

@tool
def check_component_stress(design:Design=Design())->Result:
    """Check supplied rating limits over bounded corners, missing limits unverified."""
    m,ok=evaluate(design,corners(design))
    return dict(stress=stress(design,m,ok),invalid=int((~ok).sum()),coverage="corners only")

@tool
def check_design_margin(design:Design=Design())->Result:
    """Minimum observed voltage and ripple headroom over bounded corners."""
    m,ok=evaluate(design,corners(design))
    if not ok.all():
        return dict(status="unverified")
    return dict(ripple_v=float(design.ripple_limit-m["ripple"].max()),
                voltage_v=float(design.target*design.tolerance-abs(m["vout"]-design.target).max()))

@tool
def optimize_robustness(design:Design=Design(),count:Count=1000,seed:Seed=42,
                        penalty:Annotated[float,Field(ge=0)]=.01)->Result:
    """Scan uniform divider tolerances, C and ESR with a size/cost proxy and independent validation."""
    return store("optimization",design,optimize(design,count,seed,penalty),seed=seed,count=count)

@tool
def import_hardware_measurement(filename:str,channels:dict[str,Node],normal:Buck,board_id:str,
        mode:Literal["RAW","NORM","unknown"]="unknown",amp_per_v:float|None=None,
        dc_confirmed:bool=False)->Result:
    """Import an existing Rigol packet and associate an anonymous board identifier."""
    data=import_waveform(filename,"rigol",channels,normal,mode,amp_per_v,dc_confirmed)
    p=folder("records",data["record_id"])/"board.json"
    if p.exists() and read(p)!=board_id:
        raise ValueError("conflicting board id")
    write(p,board_id)
    return data

def run(job_id):
    p=folder("jobs",job_id)
    cfg=read(p/"config.json")
    if cfg.get("analysis")!="mc":
        raise ValueError("requires Monte Carlo job")
    d=Design(**cfg["design"])
    with np.load(p/"samples.npz") as data:
        x=dict(data)
    return p,d,x

@tool
def compare_prediction_with_hardware(job_id:str,record_ids:list[str])->Result:
    """Compare same-board repeats against conditional simulation ranges near Vin and load."""
    p,d,x=run(job_id)
    boards={}
    for rid in dict.fromkeys(record_ids):
        _,info=load(rid)
        board=read(folder("records",rid)/"board.json")
        if info["source"]!="rigol" or info["flags"] or info["features"]["quality"]:
            raise ValueError("require qualified Rigol data")
        b=Buck(**info["normal"])
        mask=True
        for k,value in dict(vin=b.vin,amps=b.target/b.load,hz=b.hz).items():
            mask=mask & np.isclose(x.get(k,d.nominal.get(k,DEFAULT[k])),value,rtol=.05)
        if b.target!=d.target or not np.any(mask):
            raise ValueError("unmatched conditions")
        m,ok=evaluate(d,x)
        keep=mask&ok
        if keep.sum()<10:
            raise ValueError("insufficient nearby draws")
        report={}
        for k,col in [("vout","mean_v"),("ripple","ripple_v")]:
            y=info["features"][col]
            limits=np.quantile(m[k][keep],[.025,.975])
            report[k]=dict(measured=y,interval=limits.tolist(),outside=bool(y<limits[0] or y>limits[1]))
        boards.setdefault(board,[]).append(dict(record=rid,metrics=report))
    return dict(boards=boards,independent_boards=len(boards))

@tool
def explain_reliability_result(job_id:str)->Result:
    """Load stored engineering assumptions and results on demand."""
    p=folder("jobs",job_id)
    cfg=read(p/"config.json")
    if "analysis" not in cfg:
        raise ValueError("not a reliability job")
    return dict(settings=cfg,state=read(p/"state.json"))

@tool
def diagnose_risk_sample(job_id:str)->Result:
    """Replay highest risk point using separate fixed duty synthetic Buck fixture."""
    p,d,x=run(job_id)
    s=read(p/"state.json")["result"]
    a=DEFAULT|d.nominal|s["worst_input"]
    kw={k:a[k] for k in ("vin","L","C","esr","dcr","ron","vf","hz")}
    kw["C"]*=a["bias"]*a["aging"]
    kw["ron"]*=1+a["alpha"]*(a["ambient"]-25)
    b=Buck(**kw,target=d.target,load=d.target/a["amps"])
    w=simulate(b,{})
    ref=DEFAULT|d.nominal
    base=Buck(**{k:ref[k] for k in kw if k!="vin"},vin=b.vin,target=b.target,load=b.load)
    return dict(record_id=fixture(b,w,{},0),screen=s["worst_output"],
                warning="fixed duty replay excludes feedback and DCM regulation; hypotheses only",
                diagnosis=diagnose(w,base))

@tool
def generate_reliability_report(job_id:str)->Result:
    """Save Monte Carlo Markdown, reproducible JSON and six local plots."""
    from matplotlib.figure import Figure
    import json
    p,d,x=run(job_id)
    m,ok=evaluate(d,x)
    fig=Figure(figsize=(11,6),layout="tight")
    for ax,k in zip(fig.subplots(2,3).flat,["vout","ripple","efficiency","peak","risk","mos_w"]):
        ax.hist(m[k][ok],bins=32,color="#087976")
        ax.set_title(k)
    fig.savefig(p/"hist.png")
    data=explain_reliability_result(job_id)
    msg="# Buck 容差筛查\n\n仅含导通损耗估算。样本通过率不能代表良率或寿命。\n\n![分布](hist.png)\n\n"
    (p/"report.md").write_text(msg+json.dumps(data,indent=2,ensure_ascii=False),encoding="utf8")
    if d.correlation is None and ok.all():
        effects=sensitivity(d,1024,0,"risk","elementary")
        chart=Figure(figsize=(8,4),layout="tight")
        ax=chart.subplots()
        keys=effects["ranking"][::-1]
        ax.barh(keys,[effects["indices"][k]["score"] for k in keys],color="#087976")
        ax.set_xlabel("Mean absolute elementary effect on risk")
        chart.savefig(p/"effects.png")
        with (p/"report.md").open("a",encoding="utf8") as report:
            report.write("\n\n![敏感度](effects.png)\n")
    return dict(path=str(p/"report.md"))

@tool
def analyze_loop(frequency_hz:list[float],gain_db:list[float],phase_deg:list[float],
                 operating_point:str)->Result:
    """Analyze a supplied negative-feedback return ratio sweep. Phase in unwrapped degrees."""
    from matplotlib.figure import Figure
    f,g,phase=map(np.asarray,(frequency_hz,gain_db,phase_deg))
    if len(f)<3 or not (len(g)==len(f)==len(phase)) or f[0]<=0 or np.any(np.diff(f)<=0):
        raise ValueError("positive increasing frequency grid required")
    if not np.isfinite([f,g,phase]).all() or np.any(abs(np.diff(phase))>=180):
        raise ValueError("require finite data with sufficiently dense unwrapped phase")
    def cross(y,z):
        hits=[]
        for j in range(len(f)-1):
            if y[j]==0 or y[j]*y[j+1]<0:
                a=0 if y[j]==0 else -y[j]/(y[j+1]-y[j])
                hits.append(dict(hz=float(f[j]*(f[j+1]/f[j])**a),
                                 margin=float(z[j]+a*(z[j+1]-z[j]))))
        if y[-1]==0:
            hits.append(dict(hz=float(f[-1]),margin=float(z[-1])))
        return hits
    p=root()/"jobs"/uuid.uuid4().hex
    p.mkdir()
    fig=Figure(figsize=(8,5),layout="tight")
    for ax,y,limit,label in zip(fig.subplots(2),[g,phase],[0,-180],["gain (dB)","phase (deg)"]):
        ax.semilogx(f,y)
        ax.axhline(limit,color="gray")
        ax.set(xlabel="Hz",ylabel=label)
    fig.savefig(p/"bode.png")
    result=dict(phase_margin_deg=cross(g,phase+180),gain_margin_db=cross(phase+180,-g),
                plot=str(p/"bode.png"),warning="empty means no crossing in sweep, not proof of stability")
    write(p/"config.json",dict(analysis="loop",operating_point=operating_point,frequency_hz=frequency_hz,
                               gain_db=gain_db,phase_deg=phase_deg))
    write(p/"state.json",dict(status="completed",result=result))
    return dict(job_id=p.name,**result)
