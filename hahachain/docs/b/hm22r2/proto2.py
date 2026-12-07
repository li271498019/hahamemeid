import os,shutil,subprocess,json,sys
sys.path.insert(0,'/workspace/hm22r2')
import stub as S
d='/workspace/hm22r2/exp_proto1'
src=d+'/hahachain/contracts'
def build(tag,mod):
    dd=f'/workspace/hm22r2/exp_{tag}'
    if os.path.exists(dd): shutil.rmtree(dd)
    os.makedirs(dd+'/hahachain/contracts'); os.symlink('/workspace/hahameme/lib',dd+'/lib')
    shutil.copytree(src+'/src',dd+'/hahachain/contracts/src'); shutil.copy(src+'/foundry.toml',dd+'/hahachain/contracts/foundry.toml'); os.makedirs(dd+'/hahachain/contracts/test')
    p=dd+'/hahachain/contracts/src/HahaChain.sol'; t=open(p).read(); t=mod(t); open(p,'w').write(t)
    out=subprocess.run(['forge','build','--sizes','--json','--skip','test'],cwd=dd+'/hahachain/contracts',capture_output=True,text=True,env={**os.environ,'PATH':os.environ['PATH']+':/home/box/.foundry/bin'})
    try: print(tag,json.loads(out.stdout)['HahaChain']['runtime_size'])
    except Exception: print(tag,'ERR',out.stderr[-800:])
build('p1_norunner',lambda t:S.stub(t,'finalizeFromRunner'))
# proto2: single internal entry with mode flag
def p2(t):
    a=t.index('    function finalize(uint256 height'); b=t.index('    function _decodeAndCheck')
    new='''    function finalize(uint256 height, bytes calldata publicValues, bytes calldata proof) external nonReentrant {
        _finalize(height, publicValues, proof, T.MODE_ZK);
    }

    function finalizeFromRunner(uint256 height) external nonReentrant {
        if (RUNNER == address(0)) revert RunnerDisabled();
        _finalize(height, IHahaChainRunner(RUNNER).resultBytes(height), "", T.MODE_RUNNER);
    }

    function _finalize(uint256 height, bytes memory publicValues, bytes memory proof, uint8 mode) internal {
        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats, bytes32 gHash) = _decodeAndCheck(height, publicValues);
        if (mode == T.MODE_ZK) SP1_VERIFIER.verifyProof(PROGRAM_VKEY, publicValues, proof);
        _seal(height, gHash, pv, stats, mode, msg.sender);
    }

'''
    return t[:a]+new+t[b:]
build('p2',p2)
build('p2_norunner',lambda t:S.stub(p2(t),'finalizeFromRunner'))
