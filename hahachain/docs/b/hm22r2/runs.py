import os,shutil,subprocess,json,sys
SRC='/workspace/hm22r2/p184r3/hahachain/contracts'
for variant,runs in [('base',1),('base',20),('base',50),('base',1000),('p2',1),('p2',50),('p1',1)]:
    srcdir={'base':SRC,'p2':'/workspace/hm22r2/exp_p2/hahachain/contracts','p1':'/workspace/hm22r2/exp_proto1/hahachain/contracts'}[variant]
    dd=f'/workspace/hm22r2/exp_r_{variant}_{runs}'
    if os.path.exists(dd): shutil.rmtree(dd)
    os.makedirs(dd+'/hahachain/contracts'); os.symlink('/workspace/hahameme/lib',dd+'/lib')
    shutil.copytree(srcdir+'/src',dd+'/hahachain/contracts/src'); os.makedirs(dd+'/hahachain/contracts/test')
    f=open(SRC+'/foundry.toml').read().replace('optimizer_runs = 200',f'optimizer_runs = {runs}')
    open(dd+'/hahachain/contracts/foundry.toml','w').write(f)
    out=subprocess.run(['forge','build','--sizes','--json','--skip','test'],cwd=dd+'/hahachain/contracts',capture_output=True,text=True,env={**os.environ,'PATH':os.environ['PATH']+':/home/box/.foundry/bin'})
    try:
        j=json.loads(out.stdout); print(variant,runs,{k:v['runtime_size'] for k,v in j.items() if k in('HahaChain','HahaChainVault','HahaTags')})
    except Exception: print(variant,runs,'ERR',out.stderr[-500:])
