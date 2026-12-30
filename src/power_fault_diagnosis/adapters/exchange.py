"""Data-only bridge. Archive contents are never extracted."""
import csv,io,json,zipfile
from pathlib import Path
import numpy as np

LIMIT=32_000_000

def read_packet(path,source,channels,amp_per_v=None):
    path=Path(path)
    if path.stat().st_size>LIMIT:
        raise ValueError("large input")
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            if sum(i.file_size for i in z.infolist())>LIMIT or len(z.infolist())>100:
                raise ValueError("package exceeds limit")
            files={}
            for i in z.infolist():
                name=Path(i.filename).name
                if name.endswith((".csv",".json")):
                    if name in files:
                        raise ValueError("ambiguous package")
                    files[name]=z.read(i).decode("utf-8-sig")
    else:
        files={path.name:path.read_text(encoding="utf-8-sig")}
    meta={k:json.loads(v) for k,v in files.items() if k.endswith(".json")}
    wave={}
    def add(role,t,y):
        if role not in ("vout","il","sw") or role in wave:
            raise ValueError("channel mapping")
        t=np.array(t,float)
        if "time_s" in wave and not np.array_equal(t,wave["time_s"]):
            raise ValueError("different time axes")
        wave["time_s"]=t
        if role=="il" and source=="rigol" and not amp_per_v:
            raise ValueError("require calibrated A/V")
        wave[role]=np.array(y,float)*(amp_per_v if role=="il" and source=="rigol" else 1)
    if source=="rigol":
        obj=meta.get("waveform_data.json",{})
        for ch,role in channels.items():
            if ch not in ("CH1","CH2"):
                raise ValueError("expected CH1 or CH2")
            data=files.get("waveform_"+ch+".csv")
            if data is not None:
                rows=list(csv.DictReader(io.StringIO(data)))
                add(role,[r["time_s"] for r in rows],[r["voltage_v"] for r in rows])
                if any(float(r.get("raw_code") or 128) in (0,255) for r in rows):
                    meta["adc_clip"]=True
            else:
                c=obj.get("channels",obj).get(ch)
                if not c:
                    raise ValueError("missing waveform, supply CSV")
                add(role,c.get("time_s",obj.get("time_s")),c["voltage_v"])
    else:
        rows=list(csv.DictReader(io.StringIO(files[path.name])))
        for col,role in channels.items():
            add(role,[r["time_s"] for r in rows],[r[col] for r in rows])
    if "vout" not in wave:
        raise ValueError("map output voltage")
    return wave,meta

def values(obj,key):
    if isinstance(obj,dict):
        for k,v in obj.items():
            if k==key:
                yield v
            elif isinstance(v,(dict,list)):
                yield from values(v,key)
    elif isinstance(obj,list):
        for v in obj:
            if isinstance(v,dict):
                yield from values(v,key)
