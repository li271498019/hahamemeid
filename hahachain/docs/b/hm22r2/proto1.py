import os,shutil,subprocess,json,re
SRC='/workspace/hm22r2/p184r3/hahachain/contracts'
d='/workspace/hm22r2/exp_proto1'
if os.path.exists(d): shutil.rmtree(d)
os.makedirs(d+'/hahachain/contracts'); os.symlink('/workspace/hahameme/lib',d+'/lib')
shutil.copytree(SRC+'/src',d+'/hahachain/contracts/src'); shutil.copy(SRC+'/foundry.toml',d+'/hahachain/contracts/foundry.toml'); os.makedirs(d+'/hahachain/contracts/test')
p=d+'/hahachain/contracts/src/HahaChain.sol'
t=open(p).read()
a=t.index('    function finalize(uint256 height')
b=t.index('    // ================= Internal: sealing')
body=t[a:b]
# split out the common checks: from 'Window storage w' through gHash check
fin_start=body.index('        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats) =\n            HahaDecode.decodePublicValues(publicValues);')
checks_end=body.index('        // ---- Verify the proof')
checks=body[fin_start:checks_end]
new='''    function finalize(uint256 height, bytes calldata publicValues, bytes calldata proof) external nonReentrant {
        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats, bytes32 gHash) = _decodeAndCheck(height, publicValues);
        SP1_VERIFIER.verifyProof(PROGRAM_VKEY, publicValues, proof);
        _seal(height, gHash, pv, stats, T.MODE_ZK, msg.sender);
    }

    function finalizeFromRunner(uint256 height) external nonReentrant {
        if (RUNNER == address(0)) revert RunnerDisabled();
        bytes memory publicValues = IHahaChainRunner(RUNNER).resultBytes(height);
        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats, bytes32 gHash) = _decodeAndCheck(height, publicValues);
        _seal(height, gHash, pv, stats, T.MODE_RUNNER, msg.sender);
    }

    function _decodeAndCheck(uint256 height, bytes memory publicValues)
        internal
        view
        returns (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats, bytes32 gHash)
    {
        Window storage w = _window;
        if (height != w.height) revert WrongHeight();
        if (w.shareCount == 0) revert NoShares();
        (uint64 end,) = _effectiveWindow();
        if (block.number < end) revert WindowNotEnded();
        if (_headers[height].blockHash != bytes32(0)) revert AlreadySealed(height);
        (pv, stats) = HahaDecode.decodePublicValues(publicValues);
'''
checks2=checks.replace('        (HahaDecode.PublicValues memory pv, HahaDecode.ExtraStats memory stats) =\n            HahaDecode.decodePublicValues(publicValues);\n','')
checks2=checks2.replace('bytes32 gHash = _computeGameHash','gHash = _computeGameHash')
new+=checks2+'    }\n\n'
t=t[:a]+new+t[b:]
# interface: result -> resultBytes
i=t.index('function result(uint256 height)')
j=t.index(';',i)
t=t[:i]+'function resultBytes(uint256 height) external view returns (bytes memory)'+t[j:]
open(p,'w').write(t)
out=subprocess.run(['forge','build','--sizes','--json','--skip','test'],cwd=d+'/hahachain/contracts',capture_output=True,text=True,env={**os.environ,'PATH':os.environ['PATH']+':/home/box/.foundry/bin'})
try:
    j=json.loads(out.stdout); print('proto1 HahaChain',j['HahaChain']['runtime_size'])
except Exception: print(out.stdout[-500:], out.stderr[-1500:])
