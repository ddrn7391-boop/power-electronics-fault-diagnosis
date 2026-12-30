from pathlib import Path
import random,uuid
from matplotlib.figure import Figure
from .buck import Buck,simulate
from .storage import root,folder,write,read
from .analysis.features import features

def create(level):
    b=Buck()
    r=random.SystemRandom()
    keys=r.sample(["esr_high","L_low","frequency","duty"],2 if level==3 else 1)
    faults=dict.fromkeys(keys,.9 if level==1 else .55)
    seed=r.randrange(2**32)
    p=root()/"lessons"/uuid.uuid4().hex
    p.mkdir()
    write(p/"private.json",dict(faults=faults,seed=seed,attempts=[],level=level))
    return dict(schematic=str(Path(__file__).with_name("buck.svg")),
                **observe(p.name,"vout"),normal=b.model_dump(),question="与正常输出相比，最先发现什么异常？")

def observe(case_id,node):
    p=folder("lessons",case_id)
    data=read(p/"private.json")
    b=Buck()
    fig=Figure(figsize=(7,3),layout="tight")
    ax=fig.subplots()
    for label,f in [("reference",{}),("case",data["faults"])]:
        w=simulate(b,f,data["seed"])
        ax.plot(1e6*w["time_s"][:640],w[node][:640],label=label)
    ax.set(xlabel="time (us)",ylabel=node+(" (A)" if node=="il" else " (V)"))
    ax.legend()
    path=p/(node+".png")
    fig.savefig(path)
    return dict(case_id=case_id,waveform=str(path),source="synthetic")

def check(case_id,answer,finish):
    p=folder("lessons",case_id)/"private.json"
    data=read(p)
    ok=set(answer)==set(data["faults"])
    data["attempts"].append(answer)
    write(p,data)
    if finish or ok:
        w=simulate(Buck(),data["faults"],data["seed"])
        return dict(correct=ok,truth=data["faults"],evidence=features(w,100000),
                    question="请用自己的话解释故障如何改变波形，以及怎样验证。")
    return dict(correct=False,question="对比开关周期后，电感电流纹波有何变化？")
