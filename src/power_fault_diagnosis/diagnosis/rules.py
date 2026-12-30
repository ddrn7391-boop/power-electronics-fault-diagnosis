from functools import lru_cache
from ..buck import simulate, PHYSICAL
from ..analysis.features import features

@lru_cache(maxsize=64)
def reference(b,k="",s=0):
    return features(simulate(b,{k:s} if k else {}),b.hz)

def diagnose(w,b,precise=True,rate=None):
    a=features(w,b.hz,precise,rate)
    out=dict(features=a,status="unknown",candidates=[],next="确认接线、倍率、DC耦合并复采 RAW")
    if a["quality"]:
        return out
    ref=reference(b)
    scales=dict(mean_v=.012*b.target,ripple_v=.22*ref["ripple_v"]+.001,
                switch_hz=.02*b.hz,duty=.012,ipp=.10*ref["ipp"],mean_a=.08*b.target/b.load,
                sw_low_v=.045,sw_high_v=.075,spike_v=.04*b.vin)
    if "cap_fit_f" in a and "cap_fit_f" in ref:
        scales["cap_fit_f"]=.17*b.C
    def residual(m):
        return {k:round((a[k]-m[k])/scale,4) for k,scale in scales.items() if k in a and k in m}
    def score(m):
        return sum(min(100,d*d) for d in residual(m).values())
    base=score(ref)
    out.update(reference=ref,delta_v=a["mean_v"]-b.target,baseline_error=base)
    if base<2:
        out["status"]="normal" if "sw" in w and "il" in w else "unknown"
        out["next"]="核对不同负载下的纹波与电感电流"
        return out
    for k in PHYSICAL:
        trials=[]
        prev,ps=ref,0.
        for s in (.35,.65,1.):
            m=reference(b,k,s)
            for n in range(1,11):
                f=n/10
                mid={j:prev[j]+(m[j]-prev[j])*f for j in scales if j in m and j in prev}
                trials.append((score(mid),ps+(s-ps)*f,mid))
            prev,ps=m,s
        error,s,m=min(trials)
        if error>=base*.88:
            continue
        nodes={"cap_loss":"Cout 有效容量","esr_high":"Cout ESR","L_low":"电感量",
               "saturation":"电感随电流的增量变化","dcr_high":"电感直流电阻",
               "leakage":"静态负载电流","ron_high":"导通压降","vf_high":"续流压降",
               "frequency":"PWM 周期","duty":"PWM 高电平时间"}
        out["candidates"].append(dict(fault=k,error=error,severity_grid=s,
            support=[j for j,d in residual(m).items() if abs(d)<abs(residual(ref).get(j,0))],
            against={j:d for j,d in residual(m).items() if abs(d)>1},
            verify="独立核对"+nodes[k]+"，再用另一负载复验",
            limitation="单故障扫描，未排除组合故障、测量误差和模型失配"))
    ranked=sorted(out["candidates"],key=lambda x:x["error"])[:3]
    out["candidates"]=ranked
    if ranked:
        out["next"]=ranked[0]["verify"]
        if ranked[0]["error"]<6 and (len(ranked)==1 or ranked[1]["error"]-ranked[0]["error"]>.35):
            out["status"]="candidate"
    return out
