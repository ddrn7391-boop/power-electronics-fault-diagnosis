"""Offline Buck fixture. Discrete switched L-C model plus explicit symptom proxies."""
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Buck(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    vin: float = Field(24, gt=0)
    target: float = Field(5, gt=0)
    load: float = Field(5/3, gt=0)  # ohms
    hz: float = Field(100000, gt=0)
    L: float = Field(47e-6, gt=0)
    C: float = Field(220e-6, gt=0)
    esr: float = Field(.02, ge=0)
    dcr: float = Field(.035, ge=0)
    ron: float = Field(.025, ge=0)
    vf: float = Field(.4, ge=0)

    @model_validator(mode="after")
    def feasible(self):
        if self.vin+self.vf<=self.ron*self.target/self.load or not 0.04 < self.duty < .94:
            raise ValueError("Operating point outside fixture range")
        return self

    @property
    def duty(self):
        i = self.target/self.load
        return (self.target+self.vf+self.dcr*i)/(self.vin+self.vf-self.ron*i)

PHYSICAL = "cap_loss esr_high leakage L_low dcr_high saturation ron_high vf_high frequency duty".split()
PROXY = ("esl cap_open cap_short L_open mos_open mos_short diode_open diode_short "
         "gate speed coss recovery feedback compensation ctr delay deadtime "
         "trace_L trace_C trace_R bounce").split()
MEASURE = "probe noise bandwidth clip undersample offset_time".split()
ALL = PHYSICAL + PROXY + MEASURE
MODEL = "buck-synthetic/1"
STEP = 128

def simulate(b: Buck, faults: dict[str,float], seed=0):
    """Severity in (0,1]. No external device or simulator I/O."""
    if any(k not in ALL or not 0 < s <= 1 for k,s in faults.items()):
        raise ValueError("unknown fault or invalid severity")
    f = lambda k: faults.get(k,0.)
    rng = np.random.default_rng(seed)
    hz = b.hz*(1-.35*f("frequency"))
    duty = np.clip(b.duty*(1+.4*f("duty")-.35*f("feedback")+.3*f("ctr")
                    -.6*f("gate")-.25*f("delay")-.2*f("deadtime")), .01,.99)
    duty = float(duty*(1-f("mos_open")) + (1-duty)*f("mos_short"))
    cap = b.C*(1-.84*f("cap_loss"))*(1-.9*f("cap_open"))
    ind = b.L*(1-.65*f("L_low"))
    esr = b.esr*(1+6*f("esr_high"))
    r = b.dcr*(1+6*f("dcr_high"))+.15*f("trace_R")
    ron = b.ron*(1+12*f("ron_high"))
    vf = b.vf+.65*f("vf_high")
    load = b.load/(1+1.5*f("leakage")+24*f("cap_short"))
    dt = 1/(STEP*hz)
    if dt > .08*min((load+esr)*cap, np.sqrt(ind*cap),ind/(r+ron+esr+1e-10)):
        raise ValueError("time step too coarse for this model")
    vc = max(0.,(duty*b.vin-(1-duty)*vf)/(1+(r+ron*duty)/load))
    i = max(0.,vc/load-(b.vin-vc)*duty/(2*hz*ind))
    sat = f("saturation")
    rows = []
    for cycle in range(192):
        for j in range(STEP):
            # Split the switching interval to avoid quantizing DC duty to whole samples.
            w = min(1.,max(0.,duty*STEP-j))
            v = (vc+esr*i)/(1+esr/load)
            sw = w*(b.vin-i*ron)+(1-w)*(-vf if i>0 else v)
            if cycle >= 176:
                rows.append((v,i,sw))
            leff = ind*(1-.72*sat*min(1.,(i*load/b.target)**4))
            i = max(0., i+dt*(sw-v-r*i)/leff)
            vc += dt*(i-v/load)/cap
            if abs(vc)>100*b.vin or i>1e6:
                raise ValueError("divergent fixture")
    v,i,sw = np.array(rows).T
    t = np.arange(len(v))*dt
    period = t*hz
    phi = period%1
    ring = (f("coss")+f("recovery")+f("trace_L")+f("trace_C"))
    sw += b.vin*ring*.3*np.exp(-12*phi)*np.sin(2*np.pi*(19-5*f("trace_C")-4*f("coss"))*phi)
    sw -= b.vin*f("diode_open")*(phi>duty)
    lost = (1-f("L_open"))*(1-f("diode_short"))
    i *= lost
    v *= lost
    v += b.target*(.06*f("compensation")*np.sin(2*np.pi*period/5)
                   +.02*(f("bounce")+f("esl"))*np.gradient(sw)/b.vin)
    v *= 1+9*f("probe")
    v += rng.normal(0,b.target*(.00001+.01*f("noise")),len(v))
    for x,width in [(v,f("bandwidth")),(sw,f("speed")+f("bandwidth"))]:
        if width:
            x[:] = np.mean([np.roll(x,j) for j in range(1+int(12*width))],axis=0)
    if f("clip"):
        v = np.minimum(v,v.max()-np.ptp(v)*.8*f("clip"))
    step = 1+int(30*f("undersample"))
    return dict(zip(("time_s","vout","il","sw"), [x[::step].copy() for x in
                    (t+f("offset_time")/hz,v,i,sw)]))

PROFILES = {"buck": (Buck,simulate)}
