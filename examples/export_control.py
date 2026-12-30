"""Embed 24 discrete models so MATLAB can run independently."""
from pathlib import Path
from scipy.io import loadmat

def literal(a):
    return "["+";".join(" ".join(format(x,".17g") for x in row) for row in a)+"]"

def export():
    cases=[]
    for k in ("boost","forward","flyback","inverting"):
        for mode in ("PI","PD","PID"):
            for point in ("before","after"):
                name=f"{k}_{mode}_{point}"
                m=loadmat(f"control_runs/{name}.mat")
                numbers=", ".join(literal(m[key]) for key in ("F","B","T","radius"))
                cases.append(f"        '{name}', {numbers};")
    text=Path("examples/verify_template.txt").read_text()
    Path("matlab/verify_control.m").write_text(text.replace("% INSERT_MODELS","\n".join(cases)))

if __name__=="__main__":
    export()
