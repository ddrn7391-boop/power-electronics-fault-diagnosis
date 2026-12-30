"""Persist each completed case. A terminal worker can resume an interrupted series."""
import uuid,threading
from .storage import root,folder,write,read,fixture
from .buck import Buck
import sqlite3
from contextlib import closing
from .blind import case_seed,generate,anonymous,score

_guard=threading.Lock()
_active={}

def worker(p):
    try:
        with closing(sqlite3.connect(p/"worker.lock",timeout=0)) as con:
            con.execute("BEGIN IMMEDIATE")
            _execute(p)
    except sqlite3.OperationalError as e:
        if "locked" not in str(e):
            raise
        return
    finally:
        with _guard:
            _active.pop(p, None)

def _execute(p):
    try:
        cfg=read(p/"config.json")
        if cfg.get("analysis")=="mc":
            from .reliability import execute
            return execute(p,cfg)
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
                    record=fixture(b,w,truth,case_seed(cfg["seed"],i,cfg["split"]))
                    write(p/f"private-{i}.json",dict(record=record,truth=truth))
                    write(path,result)
                else:
                    write(path,fixture(b,w,truth,case_seed(cfg["seed"],i,cfg["split"])))
            rows.append((read(p/f"private-{i}.json")["truth"],read(path))
                        if cfg["blind"] else read(path))
            write(p/"state.json",dict(status="running",done=i+1))
        result=score(rows) if cfg["blind"] else dict(ids=rows)
        write(p/"state.json",dict(status="completed",done=len(rows),result=result))
    except Exception as e:
        write(p/"state.json",dict(status="failed",error=str(e)))

def control(job_id,action="status"):
    p=folder("jobs",job_id)
    if action=="cancel":
        (p/"cancel").touch()
    elif action=="resume":
        with _guard:
            if p not in _active and read(p/"state.json")["status"]!="completed":
                (p/"cancel").unlink(missing_ok=True)
                thread = threading.Thread(target=worker, args=(p,), daemon=False)
                _active[p] = thread
                try:
                    thread.start()
                except RuntimeError:
                    del _active[p]
                    raise
    state = read(p/"state.json")
    if state["status"] in ("completed", "failed", "cancelled"):
        with _guard:
            thread = _active.get(p)
        # Wait briefly for the SQLite handle to close. A resumed job may still
        # have its previous terminal state on disk, so never wait indefinitely.
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=.1)
            state = read(p/"state.json")
    return dict(job_id=job_id, **state)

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
