"""Only numerical channels enter this module. All units SI."""
import numpy as np
from scipy.signal import find_peaks

def features(w, hz, precise=True, rate=None):
    if set(w)-{"time_s","vout","il","sw"}:
        raise ValueError("unexpected field")
    t,v = w["time_s"],w["vout"]
    if len(t)<16 or any(x.shape!=t.shape or x.ndim!=1 or not np.isfinite(x).all() for x in w.values()):
        raise ValueError("invalid samples")
    d = np.diff(t)
    if d.min()<=0:
        raise ValueError("time must strictly increase")
    fs = 1/np.median(d)
    q = []
    if np.max(d)/np.min(d)>1.02:
        q.append("irregular")
    if min(fs,rate or fs)<20*hz:
        q.append("undersample")
    if (t[-1]-t[0])*hz<4:
        q.append("short")
    if not precise:
        q.append("display_or_unknown")
    if np.ptp(v)>0 and max(np.mean(v==v.max()),np.mean(v==v.min()))>.06:
        q.append("possible_clip")
    a = dict(mean_v=v.mean(), ripple_v=np.ptp(v), rms_v=np.sqrt(np.mean(v*v)),
             effective_hz=fs, quality=q, window_s=[float(t[0]),float(t[-1])])
    if "il" in w:
        i = w["il"]
        a.update(ipp=np.ptp(i),peak_a=i.max(),mean_a=i.mean())
    if q:
        return clean(a)
    spectrum = np.abs(np.fft.rfft((v-v.mean())*np.hanning(len(v))))
    bins = np.fft.rfftfreq(len(v),1/fs)
    limit = min(fs,rate or fs)/2
    spectrum[bins>limit] = 0
    if spectrum[1:].max()>0:
        a["dominant_hz"]=bins[1+np.argmax(spectrum[1:])]
    if "il" in w:
        a["slope_a_s"]=np.percentile(np.diff(i)/d,95)
        # Fit ripple against iC and integral(iC) with offset and drift terms.
        ac = i-i.mean()
        z = np.cumsum(ac)/fs
        coef = np.linalg.lstsq(np.column_stack([ac,z,t-t[0],np.ones_like(t)]),v,rcond=None)[0]
        if np.ptp(i)>.001 and coef[1]>0:
            a.update(esr_fit_ohm=coef[0],cap_fit_f=1/coef[1])
    if "sw" in w:
        x = w["sw"]
        low,high = np.percentile(x,[5,95])
        if high-low<.1:
            q.append("missing_switching")
            return clean(a)
        y = (x-low)/(high-low)
        on = y>.5
        rises = np.where(np.diff(on.astype(int))==1)[0]+1
        if len(rises)<3:
            q.append("unstable")
            return clean(a)
        periods = np.diff(t[rises])
        if np.std(periods)>.06*np.mean(periods):
            q.append("unstable")
            return clean(a)
        a.update(sw_low_v=low,sw_high_v=high,switch_hz=1/np.median(periods), duty=on[rises[0]:rises[-1]].mean(),
                 spike_v=max(0.,x.max()-high))
        for name,u in [("rise_s",y),("fall_s",1-y)]:
            crossings = np.where((u[:-1]<.1)&(u[1:]>=.1))[0]
            widths=[]
            for j in crossings:
                end = np.flatnonzero(u[j+1:j+1+int(fs/hz/2)]>=.9)
                if len(end) and end[0]>=2:
                    widths.append(t[j+1+end[0]]-t[j])
            if widths:
                a[name]=np.median(widths)
        peaks,_=find_peaks(x,height=high+.01*(high-low))
        peaks=peaks[(peaks>=rises[0])&(peaks<rises[1])]
        if len(peaks)>=3 and np.min(np.diff(peaks))>=3:
            slope=np.polyfit(t[peaks]-t[peaks[0]],np.log(x[peaks]-high),1)[0]
            if slope<0:
                a.update(ring_hz=1/np.median(np.diff(t[peaks])),decay_s=-1/slope)
    return clean(a)

def clean(a):
    return {k:v if isinstance(v,list) else float(v) for k,v in a.items()}

def transient(w,event_s,target,tolerance=.02):
    t,v=w["time_s"],w["vout"]
    if not t[0]<=event_s<t[-1]:
        raise ValueError("event outside capture")
    y=v[t>=event_s]
    bad=np.flatnonzero(abs(y-target)>target*tolerance)
    n=bad[-1]+1 if len(bad) else 0
    return dict(overshoot_v=float(max(0,y.max()-target)),dip_v=float(max(0,target-y.min())),
                settling_s=float(t[t>=event_s][n]-event_s) if n<len(y) else None)
