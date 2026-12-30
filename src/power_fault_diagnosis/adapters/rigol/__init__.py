"""Explicit operator-only entry point. No direct USB commands."""
import json,subprocess,sys,socket,http.client
from pathlib import Path

def capture(folder, *, confirmed=False, transport="http", port=8000, python=sys.executable,
            method="POST",payload=None):
    if not confirmed:
        raise PermissionError("operator must confirm connections and exclusivity")
    if method not in ("GET","POST"):
        raise ValueError("method")
    folder=Path(folder).resolve()
    with (folder/".pefd-lock").open("x") as lock:
        try:
            if transport=="http":
                c=http.client.HTTPConnection("127.0.0.1",port,timeout=60)
                try:
                    c.request(method,"/api/package",payload,{"Content-Type":"application/json"})
                    response=c.getresponse()
                    if response.status == 409:
                        raise RuntimeError("no current frame available")
                    data=response.read(32000001)
                    if response.status!=200 or not data.startswith(b"PK") or len(data)>32000000:
                        raise ValueError("check package API method, response and size")
                    return data
                finally:
                    c.close()
            if transport!="cli":
                raise ValueError("transport")
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1",port))==0:
                    raise RuntimeError("web active, use HTTP")
            def run(*args):
                return json.loads(subprocess.check_output(
                    [python,"rigol_cli.py","--json",*args],cwd=folder,timeout=90))
            before=run("status","--chs","C1,C2")
            try:
                result=run("capture","--chs","C1,C2","--mode","raw","--points","12000","--no-report")
            finally:
                try:
                    after=run("status","--chs","C1,C2")
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    raise RuntimeError("cannot verify scope status after capture") from exc
                # The external CLI stamps each status query independently.
                for status in (before, after):
                    if not isinstance(status, dict):
                        raise RuntimeError("invalid scope status")
                    status.pop("timestamp", None)
                if before != after:
                    raise RuntimeError("scope status changed; verify restoration")
            if result.get("warnings"):
                raise RuntimeError("check status and restoration before continuing")
            return (folder/result["zip"]).read_bytes()
        finally:
            lock.close()
            (folder/".pefd-lock").unlink()
