import json,hashlib,os,re,io,uuid,zipfile
from pathlib import Path
import threading
import time
import numpy as np
from .buck import MODEL
from .analysis.features import features

def root():
    p=Path(os.getenv("PEFD_HOME",Path.home()/".pefd"))
    for name in ("inbox","records","jobs","lessons"):
        (p/name).mkdir(exist_ok=True,parents=True)
    return p

def folder(kind,id):
    if not re.fullmatch("[0-9a-f]{32}",id):
        raise ValueError("invalid ID")
    return root()/kind/id

_json_lock = threading.Lock()


def _file_access(operation, *args, **kwargs):
    # Windows readers can briefly block atomic replacement, even across processes.
    for delay in (0.002, 0.005, 0.01, 0.02, 0.04, None):
        try:
            with _json_lock:
                return operation(*args, **kwargs)
        except PermissionError:
            if os.name != "nt" or delay is None:
                raise
            time.sleep(delay)


def write(path,obj):
    tmp=path.with_name(uuid.uuid4().hex)
    try:
        tmp.write_text(json.dumps(obj,allow_nan=False,ensure_ascii=False),encoding="utf8")
        _file_access(tmp.replace, path)
    finally:
        tmp.unlink(missing_ok=True)

def read(p):
    return json.loads(_file_access(p.read_text, encoding="utf8"))

def save(b,w,meta):
    buf=io.StringIO()
    np.savetxt(buf,np.column_stack(list(w.values())),delimiter=",",header=",".join(w),comments="")
    raw=buf.getvalue()
    info=dict(topology="buck",normal=b.model_dump(),**meta)
    id=hashlib.sha256((json.dumps(info,sort_keys=True)+raw).encode()).hexdigest()[:32]
    p=folder("records",id)
    p.mkdir(exist_ok=True)
    if not (p/"record.json").exists():
        (p/"samples.csv").write_text(raw,encoding="utf8")
        info["features"]=features(w,b.hz,info.get("precise",True),info.get("rate"))
        write(p/"record.json",info)
    return id

def fixture(b,w,faults,seed):
    return save(b,w,dict(source="synthetic",model=MODEL,solver="Euler 128/cycle 192 cycles",
                         seed=seed,faults=faults))

def load(id):
    p=folder("records",id)
    a=np.genfromtxt(p/"samples.csv",delimiter=",",names=True)
    return {n:a[n] for n in a.dtype.names},read(p/"record.json")

def report(id):
    p=folder("records",id)
    data=read(p/"diagnosis.json")
    data["source"]=read(p/"record.json")["source"]
    with zipfile.ZipFile(p/"analysis.zip","w",zipfile.ZIP_DEFLATED) as z:
        z.writestr("analysis.json",json.dumps(data,ensure_ascii=False,indent=2))
        z.writestr("report.md","# Buck · "+data["source"]+"\n\n"+data["status"]+" · "+data["next"])
        z.write(p/"samples.csv","samples.csv")
    return str(p/"analysis.zip")
