import json,sys,os,subprocess,re
# usage: dl.py outroot listingfile...
out=sys.argv[1]
for f in sys.argv[2:]:
    t=open(f).read()
    i=t.index('['); j=t.rindex(']')
    for d in json.loads(t[i:j+1],strict=False):
        if d['type']!='file': continue
        p=os.path.join(out,d['path']); os.makedirs(os.path.dirname(p),exist_ok=True)
        r=subprocess.run(['curl','-sf','-o',p,d['download_url']])
        # verify blob sha
        h=subprocess.run(['git','hash-object',p],capture_output=True,text=True).stdout.strip()
        print('ok' if r.returncode==0 and h==d['sha'] else 'FAIL',d['path'])
