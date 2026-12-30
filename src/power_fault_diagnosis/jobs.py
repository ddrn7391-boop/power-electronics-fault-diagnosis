"""Persist each completed case. A terminal worker can resume an interrupted series."""
import uuid,threading
from .storage import root,folder,write,read,fixture
from .buck import Buck
from .blind import generate,anonymous,score

_guard=threading.Lock()
_active=set()

def worker(p):
    try:
        cfg=read(p/"config.json")
        b=Buck(**cfg["normal"])
        rows=[]
        for i in range(cfg["count"]):
            if (p/"cancel").exists():
                write(p/"state.json",dict(status="cancelled",done=i))
                return
            path=p/f"{i}.json"
            if not path.exists():
                truth,w=generate(b,cfg["seed"],i,cfg["split"])
                if cfg["blind"]:
                    result=anonymous(w,b)
                    write(path,[truth,result])
                else:
                    write(path,fixture(b,w,truth,cfg["seed"]+i))
            rows.append(read(path))
            write(p/"state.json",dict(status="running",done=i+1))
        result=score(rows) if cfg["blind"] else dict(ids=rows)
        write(p/"state.json",dict(status="completed",done=len(rows),result=result))
    except Exception as e:
        write(p/"state.json",dict(status="failed",error=str(e)))
    finally:
        with _guard:
            _active.discard(p)

def control(job_id,action="status"):
    p=folder("jobs",job_id)
    if action=="cancel":
        (p/"cancel").touch()
    elif action=="resume":
        with _guard:
            if p not in _active and read(p/"state.json")["status"]!="completed":
                (p/"cancel").unlink(missing_ok=True)
                _active.add(p)
                threading.Thread(target=worker,args=(p,),daemon=False).start()
    return dict(job_id=job_id,**read(p/"state.json"))

def start(b,seed,count,blind,background):
    p=root()/"jobs"/uuid.uuid4().hex
    p.mkdir()
    write(p/"config.json",dict(normal=b.model_dump(),count=count,blind=blind,seed=seed,
                                split="test" if blind else "train"))
    write(p/"state.json",dict(status="queued",done=0))
    if background:
        return control(p.name,"resume")
    worker(p)
    return control(p.name)
