import re,sys
SRC='/workspace/haha-chain/tools/HAHA_CHAIN_SPEC.v1.1.md'
class Doc:
    def __init__(s,path): s.t=open(path,encoding='utf-8').read().split('\n')
    def find(s,prefix):
        for i,l in enumerate(s.t):
            if l.startswith(prefix): return i
        raise KeyError(prefix)
    def end(s,i):
        lvl=len(re.match(r'#+',s.t[i]).group(0))
        for j in range(i+1,len(s.t)):
            m=re.match(r'(#+) ',s.t[j])
            if m and len(m.group(1))<=lvl: return j
        return len(s.t)
    def replace_section(s,prefix,new):
        i=s.find(prefix); j=s.end(i)
        s.t[i:j]=new.rstrip('\n').split('\n')+['']
    def insert_before(s,prefix,new):
        i=s.find(prefix); s.t[i:i]=new.rstrip('\n').split('\n')+['']
    def append_to_section(s,prefix,new):
        i=s.find(prefix); j=s.end(i)
        # strip trailing blank/--- lines
        k=j
        while k>i and s.t[k-1].strip() in ('','---'): k-=1
        s.t[k:k]=['']+new.rstrip('\n').split('\n')
    def sub(s,old,new,count=1):
        txt='\n'.join(s.t)
        assert old in txt, 'missing: '+old[:60]
        txt=txt.replace(old,new,count); s.t=txt.split('\n')
    def save(s,path): open(path,'w',encoding='utf-8').write('\n'.join(s.t))
