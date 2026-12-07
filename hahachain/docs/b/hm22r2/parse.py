import json,sys
def load(f):
    t=open(f).read()
    i=t.index('['); j=t.rindex(']')
    return json.loads(t[i:j+1],strict=False)
