from pydantic import validate_call
TOOLS={}

def tool(fn):
    TOOLS[fn.__name__]=validate_call(fn)
    return TOOLS[fn.__name__]

