"""Public functions, also exposed as tools by server.py."""
from typing import Any
from typing import Literal,Annotated
from pydantic import Field,validate_call
from . import storage as db,jobs,lesson
from .buck import Buck,PHYSICAL,PROXY,MEASURE,simulate
from .diagnosis.rules import diagnose
from .analysis.features import transient
from .adapters.exchange import read_packet,values

Count=Annotated[int,Field(ge=1,le=10000)]
Seed=Annotated[int,Field(ge=0,le=2**48)]
Node=Literal["vout","il","sw"]
TOOLS={}

def tool(fn):
    TOOLS[fn.__name__]=validate_call(fn)
    return TOOLS[fn.__name__]

@tool
def list_fault_types()->dict[str,Any]:
    """List Buck injections by fidelity. Only physical entries are scanned."""
    return dict(scanned=PHYSICAL,synthetic_proxies=PROXY,measurement=MEASURE)

@tool
def inject_fault(faults:dict[str,float],normal:Buck=Buck(),seed:Seed=42)->dict[str,Any]:
    """Synthesize Buck case. Map fault codes to (0,1] severity. Empty map for nominal."""
    w=simulate(normal,faults,seed)
    return dict(record_id=db.fixture(normal,w,faults,seed),source="synthetic")

@tool
def import_waveform(filename:str,source:Literal["matlab","multisim","rigol"],
                    channels:dict[str,Node],normal:Buck,mode:Literal["RAW","NORM","unknown"]="unknown",
                    amp_per_v:float|None=None,dc_confirmed:bool=False)->dict[str,Any]:
    """Read inbox CSV or Rigol ZIP. Map columns or CH1/CH2 to SI nodes."""
    p=db.root()/"inbox"/filename
    if p.resolve().parent!=(db.root()/"inbox").resolve() or p.suffix.lower() not in (".zip",".csv",".json"):
        raise ValueError("inbox only")
    if set(Buck.model_fields)-normal.model_fields_set:
        raise ValueError("specify all nominal parameters for imported data")
    w,m=read_packet(p,source,channels,amp_per_v)
    rates=[float(r) for r in values(m,"actual_sample_rate_hz") if r]
    flags=[]
    if source=="rigol":
        if not dc_confirmed or any(str(x).upper()=="AC" for x in values(m,"coupling")):
            flags.append("DC reference not confirmed")
        if any(values(m,"clipped")) or m.get("adc_clip"):
            flags.append("possible ADC clipping")
        if "NORM" in list(values(m,"mode")):
            mode="NORM"
    info=dict(source=source,mode=mode,precise=source!="rigol" or mode=="RAW",rate=min(rates,default=None),
              channels=channels,metadata=m,flags=flags,amp_per_v=amp_per_v,filename=filename)
    return dict(record_id=db.save(normal,w,info),warnings=flags,source=source)

@tool
def extract_waveform_features(record_id:str,event_s:float|None=None)->dict[str,Any]:
    """SI statistics, optionally assess recovery after a known event."""
    w,info=db.load(record_id)
    a=info["features"]
    a["quality"]+=info.get("flags",[])
    if event_s is not None and not a["quality"]:
        a.update(transient(w,event_s,info["normal"]["target"]))
    return a

def analyze(id):
    w,info=db.load(id)
    out=diagnose(w,Buck(**info["normal"]),info.get("precise",True),info.get("rate"))
    if info.get("flags"):
        out.update(status="unknown",candidates=[],next="核实量程及直流参考")
        out["features"]["quality"]+=info["flags"]
    out.update(source=info["source"],record_id=id,rules="buck/1",normal=info["normal"])
    db.write(db.folder("records",id)/"diagnosis.json",out)
    return out

@tool
def diagnose_fault(record_id:str)->dict[str,Any]:
    """Rank single-fault hypotheses. Unknown means insufficient evidence."""
    r=analyze(record_id)
    return dict(status=r["status"],source=r["source"],quality=r["features"]["quality"],
                candidates=[x["fault"] for x in r["candidates"]],next=r["next"])

@tool
def suggest_next_measurement(record_id:str)->dict[str,Any]:
    """Read a suggestion only. Operator confirms all wiring."""
    return dict(next=explain_diagnosis(record_id)["next"])

@tool
def explain_diagnosis(record_id:str)->dict[str,Any]:
    """Read full evidence, residuals and limitations on request."""
    p=db.folder("records",record_id)/"diagnosis.json"
    return db.read(p) if p.exists() else analyze(record_id)

@tool
def generate_diagnosis_report(record_id:str)->dict[str,Any]:
    """Create a local analysis ZIP. Review waveforms before sharing."""
    explain_diagnosis(record_id)
    return dict(path=db.report(record_id))

@tool
def generate_fault_dataset(count:Count=10,seed:Seed=42,normal:Buck=Buck(),background:bool=False)->dict[str,Any]:
    """Generate training records. Use background on persistent servers."""
    return jobs.start(normal,seed,count,False,background)

@tool
def run_blind_benchmark(count:Count=25,seed:Seed=83,normal:Buck=Buck(),background:bool=False)->dict[str,Any]:
    """Run synthetic test split, report aggregate metrics independently."""
    return jobs.start(normal,seed,count,True,background)

@tool
def job_control(job_id:str,action:Literal["status","cancel","resume"]="status")->dict[str,Any]:
    """Inspect, cancel or resume a batch at a case boundary."""
    return jobs.control(job_id,action)

@tool
def create_training_case(level:Literal[1,2,3]=1)->dict[str,Any]:
    """Show Buck schematic first, then Vout. Wait for one answer."""
    return lesson.create(level)

@tool
def observe_case(case_id:str,node:Node)->dict[str,Any]:
    """Reveal only the requested trace."""
    return lesson.observe(case_id,node)

@tool
def check_training_answer(case_id:str,answer:list[str],finish:bool=False)->dict[str,Any]:
    """Grade a hypothesis. Only finish when the learner requests the solution."""
    return lesson.check(case_id,answer,finish)
