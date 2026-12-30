"""Linearize the full sampled switching map, including the PWM update delay."""
from typing import Any
import numpy as np
from scipy.optimize import root
from .nonideal import Parts,cycle,initial,update,run
from .converters import Kind,Stage,preset,operating
from .registry import tool

def linearize(k,b,p,factor):
    if not p.closed or not .25<=factor<=2:
        raise ValueError("closed loop and valid load required")
    ceiling=.98/(1+b.reset_to_primary) if k=="forward" else .95
    D,i=initial(k,b,p,*operating(k,b)[:2],ceiling)
    T=1/b.frequency
    load=b.target/(b.amps*factor)
    def mapping(x):
        current,v,duty,integral,filtered=x
        if not .01<duty<ceiling:
            raise ValueError("PWM saturation or reset boundary")
        j,u,y=cycle(k,b,p,current,v,duty,load,12)[:3]
        control=update(p,T,D,ceiling,1-p.feedback*y/b.target,integral,filtered)
        return np.array([j,u,*control])
    sol=root(lambda x:mapping(x)-x,[i*factor,b.target,D,0,0])
    if not sol.success or max(abs(sol.fun))>1e-7:
        raise ValueError("no CCM fixed point")
    x=sol.x
    def jacobian(h):
        cols=[]
        for dx in np.eye(5)*h:
            plus,minus=mapping(x+dx),mapping(x-dx)
            if min(plus[2],minus[2])<=.01 or max(plus[2],minus[2])>=ceiling:
                raise ValueError("linearization intersects duty limit")
            cols.append((plus-minus)/(2*h))
        return np.array(cols).T
    A=jacobian(1e-6)
    if not np.allclose(A,jacobian(5e-7),atol=1e-6,rtol=1e-4):
        raise ValueError("inconsistent finite differences")
    # Break the held duty at the plant input, preserving controller memory.
    B=A[:,2].copy()
    F=A.copy()
    F[:,2]=0
    f=np.geomspace(b.frequency*1e-7,b.frequency*.49999,4096)
    z=np.exp(2j*np.pi*f*T)
    L=-np.linalg.solve(z[:,None,None]*np.eye(5)-F,B[:,None])[:,2,0]
    poles=np.linalg.eigvals(A)
    rho=float(max(abs(poles)))
    def crossings(y,v):
        out=[]
        for j in np.flatnonzero(np.diff(y>=0)):
            t=y[j]/(y[j]-y[j+1])
            out.append([float(f[j]*(f[j+1]/f[j])**t),float(v[j]+t*(v[j+1]-v[j]))])
        return out
    db=20*np.log10(np.maximum(abs(L),1e-30))
    phase=np.rad2deg(np.unwrap(np.angle(L)))
    gm=[]
    for level in np.arange(-900,901,360):
        gm+=crossings(phase-level,-db)
    pm=crossings(db,phase+180)
    for item in pm:
        item[1]=(item[1]+180)%360-180
    return dict(radius=rho,verdict="stable" if rho<.999999 else "unstable" if rho>1.000001 else "boundary",
                poles=[[float(v.real),float(v.imag)] for v in poles],duty=float(x[2]),
                phase_margin_hz_deg=pm,gain_margin_hz_db=gm),dict(F=F,B=B[:,None],T=T)

@tool
def compare_controllers(topology:Kind,stage:Stage|None=None,parts:Parts=Parts(),
                        load_factor:float=1.15,cycles:int=4800)->dict[str,Any]:
    """Compare PI, PD and PID at identical gains, before and after a conductance step."""
    b=stage or preset(topology)
    if not parts.closed or min(parts.ki,parts.kd)<=0:
        raise ValueError("comparison requires closed loop, positive Ki and Kd")
    result={}
    for mode in ("PI","PD","PID"):
        p=parts.model_copy(update={"controller":mode})
        r=result[mode]={}
        for name,factor in [("before",1.),("after",load_factor)]:
            try:
                r[name]=linearize(topology,b,p,factor)[0]
            except (ValueError,np.linalg.LinAlgError) as exc:
                r[name]=dict(verdict="unverified",reason=str(exc))
        try:
            w=run(topology,b,p,load_factor,cycles)
            y=w[cycles//2:,0]
            bad=np.flatnonzero(abs(y/b.target-1)>.01)
            idx=int(bad[-1]+1) if bad.size else 0
            r.update(final_error_pct=float(100*(y[-40:].mean()/b.target-1)),
                     peak_deviation_pct=float(100*max(abs(y/b.target-1))),
                     settling_1pct_s=idx/b.frequency if idx<=len(y)-40 else None)
        except ValueError as exc:
            r["transient_error"]=str(exc)
    return result
