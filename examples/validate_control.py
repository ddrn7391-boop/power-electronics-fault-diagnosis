"""Generate comparison JSON and MATLAB inputs. Run from project root."""
from pathlib import Path
import json
from scipy.io import savemat
from power_fault_diagnosis.stability import Parts,preset,linearize,compare_controllers

def main():
    out=Path("control_runs")
    out.mkdir(exist_ok=True)
    results={}
    for k in ("boost","forward","flyback","inverting"):
        b=preset(k)
        results[k]=compare_controllers(k)
        for mode in results[k]:
            for name,factor in [("before",1.),("after",1.15)]:
                case=results[k][mode][name]
                _,data=linearize(k,b,Parts(controller=mode),factor)
                savemat(out/f"{k}_{mode}_{name}.mat",dict(**data,radius=case["radius"]))
    Path("docs/control.json").write_text(json.dumps(results,indent=2)+"\n",encoding="utf8")

if __name__=="__main__":
    main()
