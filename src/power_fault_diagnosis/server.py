import json,sys,os,secrets
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse
from mcp.server.fastmcp import FastMCP
from .api import TOOLS

mcp=FastMCP("power-electronics-fault-diagnosis")
for fn in TOOLS.values():
    mcp.add_tool(fn,structured_output=True)

def manifest():
    return {t.name:dict(input=t.parameters,output=t.output_schema,description=t.description)
            for t in mcp._tool_manager.list_tools()}

def app(token):
    server=FastAPI()
    @server.middleware("http")
    async def auth(request:Request,call_next):
        if not token or request.headers.get("origin") or not secrets.compare_digest(
            request.headers.get("authorization","").encode(),("Bearer "+token).encode()):
            return JSONResponse({"error":"denied"},403)
        return await call_next(request)
    @server.get("/tools")
    def tools():
        return manifest()
    @server.post("/tools/{name}")
    def call(name:str,params:dict):
        try:
            return TOOLS[name](**params)
        except Exception as e:
            return JSONResponse({"error":str(e)},400)
    return server

def main():
    sys.stdout.reconfigure(encoding="utf-8")
    args=sys.argv[1:]
    name=args[0] if args else "tools"
    if name=="mcp":
        return mcp.run(transport="stdio")
    if name=="http":
        import uvicorn
        return uvicorn.run(app(os.environ["PEFD_TOKEN"]),host="127.0.0.1",port=8765)
    params=json.loads((sys.stdin.read() if args[1]=="-" else args[1])) if len(args)>1 else {}
    result=manifest() if name=="tools" else TOOLS[name](**params)
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))

if __name__=="__main__":
    main()
