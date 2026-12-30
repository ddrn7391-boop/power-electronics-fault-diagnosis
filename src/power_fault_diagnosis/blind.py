"""Generator, anonymous numeric boundary, independent scoring. No file I/O by classifier."""
import random
from collections import Counter,defaultdict
from .buck import PHYSICAL, simulate
from .diagnosis.rules import diagnose

def case_seed(seed,index,split):
    return (seed << 16) + index*2 + int(split=="test")

def generate(b,seed,index,split):
    r=random.Random(f"{split}:{seed}:{index}")
    keys=r.sample(PHYSICAL, [0,1,1,1,2][index%5])
    severity=r.uniform(.2,.95)
    faults=dict.fromkeys(keys,severity)
    return faults,simulate(b,faults,case_seed(seed,index,split))

def anonymous(w,b):
    return diagnose({k:w[k].copy() for k in ("time_s","vout","il","sw")},b)

def score(rows):
    cm=defaultdict(Counter)
    groups=defaultdict(Counter)
    totals=Counter()
    for truth,result in rows:
        labels=set(truth) or {"normal"}
        order=[x["fault"] for x in result["candidates"]]
        first=order[0] if result["status"]=="candidate" else result["status"]
        top=order[:3] or [first]
        cm["+".join(sorted(labels))][first]+=1
        totals.update(n=1,unknown=int(first=="unknown"),normal=int(not truth),
                      fp=int(not truth and first not in ("normal","unknown")),
                      missed=int(bool(truth) and first in ("normal","unknown")),
                      hit=int(first in labels),top3=int(bool(set(top)&labels)))
        level="weak" if max(truth.values(),default=0)<.55 else "strong"
        for name in (["multi"] if len(labels)>1 else [])+([level] if truth else [])+sorted(labels):
            g=groups[name]
            g.update(n=1,hit=int(first==name if name in labels else first in labels),
                     all_in_top3=int(labels.issubset(top)))
    def ratio(k,n):
        return totals[k]/n if n else None
    n=totals["n"]
    return dict(n=n,top1=ratio("hit",n),top3=ratio("top3",n),unknown=ratio("unknown",n),
                false_alarm=ratio("fp",totals["normal"]),miss=ratio("missed",n-totals["normal"]),
                groups=dict(groups),confusion=dict(cm))
