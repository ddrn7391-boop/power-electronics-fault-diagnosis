"""Regulated asynchronous Buck screening, SI units. No hardware I/O."""
import itertools
from typing import Literal
import numpy as np
from scipy import stats
from scipy.stats import qmc
from pydantic import BaseModel,ConfigDict,Field,model_validator

class Strict(BaseModel):
    model_config=ConfigDict(extra="forbid",allow_inf_nan=False)

class Distribution(Strict):
    kind: Literal["uniform","normal","truncnorm","lognormal","discrete","empirical","custom"]="uniform"
    low: float=0
    high: float=1
    loc: float=0
    sigma: float=Field(1,gt=0)
    values: list[float]=[]
    weights: list[float]=[]
    source: str="engineering assumption"

    @model_validator(mode="after")
    def check(self):
        if self.kind in ("uniform","truncnorm") and self.low>=self.high:
            raise ValueError("low must be below high")
        if self.kind in ("discrete","empirical","custom") and not self.values:
            raise ValueError("values required")
        if self.weights and (len(self.weights)!=len(self.values) or min(self.weights)<=0):
            raise ValueError("positive weights per value required")
        return self

    def transform(self,u):
        if self.kind=="uniform":
            return self.low+u*(self.high-self.low)
        if self.values and self.kind in ("discrete","custom","empirical"):
            weights=np.asarray(self.weights or [1]*len(self.values))
            return np.array(self.values)[np.searchsorted(np.cumsum(weights)/weights.sum(),u).clip(0,len(weights)-1)]
        q=np.clip(u,1e-12,1-1e-12)
        if self.kind=="truncnorm":
            return stats.truncnorm.ppf(q,(self.low-self.loc)/self.sigma,
                                       (self.high-self.loc)/self.sigma,self.loc,self.sigma)
        x=self.loc+self.sigma*stats.norm.ppf(q)
        return np.exp(x) if self.kind=="lognormal" else x

DEFAULT=dict(vin=24.,amps=3.,L=47e-6,C=220e-6,hz=1e5,esr=.02,dcr=.035,
             ron=.025,vf=.4,top=1.,bottom=1.,ref=1.,ambient=25.,alpha=0.,bias=1.,aging=1.)
RANGES={k:Distribution(low=a,high=b) for k,a,b in [
    ("vin",18,30),("amps",.1,3),("L",37.6e-6,56.4e-6),("C",176e-6,264e-6),
    ("top",.99,1.01),("bottom",.99,1.01)]}

class Design(Strict):
    target: float=Field(5,gt=1)
    tolerance: float=Field(.01,gt=0,lt=1)
    ripple_limit: float=Field(.05,gt=0)
    nominal: dict[str,float]={}
    distributions: dict[str,Distribution]=RANGES
    correlation: list[list[float]]|None=None
    ratings: dict[str,float]={}
    thermal_c_per_w: float|None=Field(None,gt=0)
    components: dict[str,dict]={}

    @model_validator(mode="after")
    def check(self):
        n=len(self.distributions)
        if not 1<=n<=16 or (set(self.distributions)|set(self.nominal))-DEFAULT.keys():
            raise ValueError("use 1-16 supported varying parameters")
        if self.correlation is not None:
            c=np.array(self.correlation)
            if c.shape!=(n,n) or not np.allclose(c,c.T) or not np.allclose(c.diagonal(),1):
                raise ValueError("correlation must be symmetric with unit diagonal")
            if np.linalg.eigvalsh(c).min()<=0:
                raise ValueError("positive definite matrix required")
        if any(v<=0 for v in self.ratings.values()):
            raise ValueError("ratings must be positive")
        return self

def transform(d,u):
    if d.correlation is not None:
        z=stats.norm.ppf(np.clip(u,1e-12,1-1e-12))
        u=stats.norm.cdf(z@np.linalg.cholesky(d.correlation).T)
    return {k:dist.transform(u[:,j]) for j,(k,dist) in enumerate(d.distributions.items())}

def sample(d,n,seed,method):
    m=len(d.distributions)
    if method=="random":
        u=np.random.default_rng(seed).random((n,m))
    elif method=="lhs":
        u=qmc.LatinHypercube(m,seed=seed).random(n)
    elif method=="sobol":
        u=qmc.Sobol(m,seed=seed).random_base2((n-1).bit_length())[:n]
    else:
        raise ValueError("unknown sampler")
    return transform(d,u)

def evaluate(d,x):
    n=len(next(iter(x.values())))
    a={k:np.broadcast_to(v,(n,)) for k,v in (DEFAULT|d.nominal|x).items()}
    ok=np.ones(n,bool)
    for k,v in a.items():
        if k not in ("alpha","ambient"):
            ok &= v>=0 if k in ("esr","dcr","ron","vf") else v>0
    with np.errstate(all="ignore"):
        v=a["ref"]*(1+(d.target-1)*a["top"]/a["bottom"])
        i=a["amps"]
        ron=a["ron"]*(1+a["alpha"]*(a["ambient"]-25))
        up=a["vin"]-v-i*(ron+a["dcr"])
        down=v+a["vf"]+i*a["dcr"]
        duty=down/(up+down)
        scale=a["L"]*a["hz"]
        di=up*duty/scale
        discontinuous=di>2*i
        peak=np.where(discontinuous,np.sqrt(2*i*di),i+di/2)
        span=np.where(discontinuous,peak,di)
        active=np.where(discontinuous,peak/di,1.)
        i2=np.where(discontinuous,peak**2*active/3,i*i+di**2/12)
        cap=a["C"]*a["bias"]*a["aging"]
        charge=np.where(discontinuous,.5*active*(peak-i)**2/peak,di/8)
        ripple=charge/(a["hz"]*cap)+span*a["esr"]
        mos=i2*duty*ron
        diode=i*(1-duty)*a["vf"]
        copper=i2*a["dcr"]
        loss=mos+diode+copper+np.maximum(0,i2-i*i)*a["esr"]
        error=abs(v/d.target-1)
        risk=np.maximum(error/d.tolerance,ripple/d.ripple_limit)
        metrics=dict(vout=v,ripple=ripple,peak=peak,duty=duty*active,dcm=discontinuous,
                     efficiency=v*i/(v*i+loss),mos_w=mos,diode_w=diode,copper_w=copper,
                     mos_v=a["vin"]+a["vf"],diode_v=a["vin"],cap_v=v+ripple,
                     cap_rms=np.sqrt(np.maximum(0,i2-i*i)),inductor_rms=np.sqrt(i2),
                     mos_rms=np.sqrt(i2*duty),diode_avg=i*(1-duty),risk=risk)
        if d.thermal_c_per_w:
            metrics["junction_c"]=a["ambient"]+mos*d.thermal_c_per_w
        ok &= (up>0)&(v>0)&(ron>=0)
        for value in metrics.values():
            ok &= np.isfinite(value)
    return metrics,ok

def row(x,j):
    return {k:float(v[j]) for k,v in x.items()}

def stress(d,m,ok):
    keys=set(d.ratings)|set("mos_v peak mos_rms diode_v diode_avg cap_v cap_rms inductor_rms junction_c soa".split())
    out={}
    for k in sorted(keys):
        if k not in d.ratings or k not in m or not ok.any() or k in ("risk","dcm","efficiency","duty"):
            out[k]="unverified"
        else:
            maximum=float(m[k][ok].max())
            out[k]=dict(maximum=maximum,limit=d.ratings[k],margin=d.ratings[k]-maximum)
    return out

def summary(d,x,iid=False):
    m,ok=evaluate(d,x)
    n=len(ok)
    passed=ok&(m["ripple"]<d.ripple_limit)&(np.abs(m["vout"]/d.target-1)<=d.tolerance+1e-14)
    count=int(passed.sum())
    result=dict(samples=n,invalid=int((~ok).sum()),passed=count,pass_fraction=count/n,
                stress=stress(d,m,ok),model="buck-static/1",dcm=int(m["dcm"][ok].sum()))
    if iid:
        result["wilson95"]=list(map(float,stats.binomtest(count,n).proportion_ci(method="wilson")))
    if ok.any():
        j=int(np.argmax(np.where(ok,m["risk"],-np.inf)))
        result.update(worst_input=row(x,j),worst_output=row(m,j),
                      ranges={k:[float(v[ok].min()),float(v[ok].max())] for k,v in m.items()},
                      ripple_fail=int((ok&(m["ripple"]>=d.ripple_limit)).sum()),
                      voltage_fail=int((ok&(abs(m["vout"]/d.target-1)>d.tolerance+1e-14)).sum()))
    return result

def corners(d):
    bounds=[]
    for dist in d.distributions.values():
        if dist.kind in ("normal","lognormal"):
            raise ValueError("unbounded distribution: specify engineering bounds via truncnorm")
        if dist.kind in ("uniform","truncnorm"):
            bounds.append((dist.low,dist.high))
        else:
            bounds.append((min(dist.values),max(dist.values)))
    return dict(zip(d.distributions,np.array(list(itertools.product(*bounds))).T))

def sensitivity(d,n,seed,metric,method):
    if d.correlation is not None:
        raise ValueError("independent inputs required for these sensitivity methods")
    rng=np.random.default_rng(seed)
    u=rng.random((n,len(d.distributions)))
    def response(z):
        m,ok=evaluate(d,transform(d,z))
        if not ok.all() or metric not in m:
            raise ValueError("invalid samples or unavailable metric")
        return m[metric].astype(float)
    result={}
    if method=="sobol":
        v=rng.random(u.shape)
        a,b=response(u),response(v)
        var=np.var(np.r_[a,b])
        if var<1e-30:
            raise ValueError("constant response")
        for j,k in enumerate(d.distributions):
            mixed=u.copy()
            mixed[:,j]=v[:,j]
            y=response(mixed)
            total=np.mean((a-y)**2)/(2*var)
            first=1-np.mean((b-y)**2)/(2*var)
            result[k]=dict(score=float(total),first=float(first),interaction_gap=float(total-first))
    else:
        if method=="local":
            u[:]=.49
            step=.02
        else:
            u*=.5
            step=.5
        for j,k in enumerate(d.distributions):
            mixed=u.copy()
            mixed[:,j]+=step
            effects=(response(mixed)-response(u))/step
            result[k]=dict(score=float(np.abs(effects).mean()),sigma=float(effects.std()))
    return dict(metric=metric,method=method,ranking=sorted(result,key=lambda k:-result[k]["score"]),indices=result)

def scaled(d,c_factor,esr_factor,precision):
    design=d.model_copy(deep=True)
    for k,factor in [("C",c_factor),("esr",esr_factor)]:
        if k in design.distributions:
            dist=design.distributions[k]
            if dist.kind=="lognormal":
                dist.loc+=float(np.log(factor))
            else:
                dist.loc*=factor
                dist.low*=factor
                dist.high*=factor
                dist.sigma*=factor
                dist.values=[v*factor for v in dist.values]
        else:
            design.nominal[k]=design.nominal.get(k,DEFAULT[k])*factor
    for k in ("top","bottom"):
        dist=design.distributions.get(k)
        if dist and dist.kind=="uniform" and precision<1:
            midpoint=(dist.low+dist.high)/2
            dist.low=midpoint+(dist.low-midpoint)*precision
            dist.high=midpoint+(dist.high-midpoint)*precision
    return design

def optimize(d,n,seed,penalty):
    trials=[]
    for c,e,g in itertools.product([1.,1.25,1.5,2.],[1.,.75,.5],[1.,.5]):
        design=scaled(d,c,e,g)
        s=summary(design,sample(design,n,seed,"lhs"))
        trials.append((1-s["pass_fraction"]+penalty*(c-1+1/e-1+1-g),c,e,g))
    _,c,e,g=min(trials)
    best=scaled(d,c,e,g)
    def validate(config):
        return summary(config,sample(config,n,seed+1,"random"),True)
    return dict(C_factor=c,esr_factor=e,feedback_uniform_width_factor=g,validation_seed=seed+1,before=validate(d),
                after=validate(best),proposal=best.model_dump(),trials=trials)
