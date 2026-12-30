"""Reproduce the synthetic nonideal validation from repository root."""
import json
from pathlib import Path
from power_fault_diagnosis.nonideal import simulate_nonideal,benchmark_converter,Parts

results={}
for k in ("boost","forward","flyback","inverting"):
    results[k]=dict(nominal=simulate_nonideal(k),step=simulate_nonideal(k,load_factor=1.15,cycles=4800),
                    open_loop=simulate_nonideal(k,parts=Parts(closed=False)),
                    benchmark=benchmark_converter(k))
Path("docs/nonideal.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")
