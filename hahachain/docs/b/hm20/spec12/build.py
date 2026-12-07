import sys
sys.path.insert(0,'.')
from splice import *
import partA,partB,partC,partD
d=Doc(SRC)
for m in (partA,partB,partC,partD): m.apply(d)
d.save('/workspace/haha-chain/hm20/spec12/HAHA_CHAIN_SPEC.v1.2.md')
print('lines',len(d.t))
