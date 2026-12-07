import sys,re,shutil,os,subprocess,json
SRC='/workspace/hm22r2/p184r3/hahachain/contracts'
def stub(text,name):
    i=text.index('function '+name+'(')
    j=text.index('{',text.index(')',i) if name!='currentWindow' else text.index('{',i))
    # find body start: first '{' after the signature end (handle returns(...) with parens)
    # locate signature end by scanning parens depth then first '{'
    k=i; depth=0
    while True:
        c=text[k]
        if c=='(': depth+=1
        elif c==')': depth-=1
        elif c=='{' and depth==0: break
        k+=1
    start=k; d=0
    while True:
        c=text[k]
        if c=='{': d+=1
        elif c=='}':
            d-=1
            if d==0: break
        k+=1
    return text[:start]+'{ revert(); }'+text[k+1:]
def run(tag,names):
    d=f'/workspace/hm22r2/exp_{tag}'
    if os.path.exists(d): shutil.rmtree(d)
    os.makedirs(d+'/hahachain')
    os.symlink('/workspace/hahameme/lib',d+'/lib')
    shutil.copytree(SRC+'/src',d+'/hahachain/contracts/src'); shutil.copy(SRC+'/foundry.toml',d+'/hahachain/contracts/foundry.toml')
    os.makedirs(d+'/hahachain/contracts/test')
    p=d+'/hahachain/contracts/src/HahaChain.sol'
    t=open(p).read()
    for n in names: t=stub(t,n)
    open(p,'w').write(t)
    out=subprocess.run(['forge','build','--sizes','--json','--skip','test'],cwd=d+'/hahachain/contracts',capture_output=True,text=True,env={**os.environ,'PATH':os.environ['PATH']+':/home/box/.foundry/bin'})
    try:
        j=json.loads(out.stdout); print(tag,names,j['HahaChain']['runtime_size'])
    except Exception as e:
        print(tag,'ERR',out.stderr[-600:])
if __name__=='__main__':
    run(sys.argv[1],sys.argv[2:])
