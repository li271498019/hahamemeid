# Historical 120-tag tier script. Premium thresholds are tools/premium_tiers.py.
import sys,os,json,math
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent))
import numpy as np
import tagdefs
from tagdefs import T,pal,rep
M=str(__import__('pathlib').Path(__file__).resolve().parents[1] / 'docs' / 'measurements') + '/'
_p = __import__('pathlib').Path
_md = _p(M)
if (_md/'tagfacts.json').exists():
    rows=json.load(open(_md/'tagfacts.json'))
else:
    rows=[]
    for _fn in ('tagfacts1000.json','tagfacts_1000_7000.json'):
        if (_md/_fn).exists():
            rows += json.load(open(_md/_fn))
if not rows:
    raise SystemExit('no tagfacts in docs/measurements/; run tools/tagfreq.py first')
N=len(rows); rng=np.random.default_rng(20261205)
sc=np.array([r['score'] for r in rows],float)
fibs=set();a,b=1,2
while a<=10**7: fibs.add(a);a,b=b,a+b
meme={69,420,520,666,888,1024,1314,1337,2048,4096,8888,9999}
def asc(n): s=str(n); return len(s)>=3 and all(int(s[i+1])-int(s[i])==1 for i in range(len(s)-1))
def desc(n): s=str(n); return len(s)>=3 and all(int(s[i])-int(s[i+1])==1 for i in range(len(s)-1))
HMAX=100000
hp={'H_GENESIS':lambda h:h==1,'H_FOUNDER':lambda h:h<=10,'H_EARLY_100':lambda h:h<=100,'H_EARLY_1000':lambda h:h<=1000,'H_ROUND_10':lambda h:h%10==0,'H_ROUND_100':lambda h:h%100==0,'H_ROUND_1000':lambda h:h%1000==0,'H_POW2':lambda h:h&(h-1)==0,'H_REPDIGIT':rep,'H_PALINDROME':pal,'H_SEQ_ASC':asc,'H_SEQ_DESC':desc,'H_FIBONACCI':lambda h:h in fibs,'H_SQUARE':lambda h:math.isqrt(h)**2==h,'H_CUBE':lambda h:round(h**(1/3))**3==h,'H_MEME':lambda h:h in meme}
heights=np.arange(1,HMAX+1)
Hind={n:np.array([f(int(h)) for h in heights]) for n,f in hp.items()}
def ds(h): return sum(int(c) for c in str(h))
Rf={'R_SCORE_EQ_HEIGHT':lambda s,h:s==h,'R_SCORE_EQ_H_SUFFIX':lambda s,h:h>=100 and s==h%100,'R_DIGITSUM':lambda s,h:s>0 and s==ds(h),'R_COMPLEMENT':lambda s,h:s+(h%100)==100,'R_STEPS_SUFFIX':None}
# simulated freq for R tags
R_p={}
hs=rng.integers(1,HMAX+1,200000); ss=rng.choice(sc.astype(int),200000)
for n,f in Rf.items():
    R_p[n]=(sum(1 for s,h in zip(ss,hs) if f(int(s),int(h)))/200000) if f else None
# V tags simulated
K=4_000_000
hb=rng.integers(0,256,(K,32),dtype=np.uint8)
V_p={'V_BLOCK_0X00':float((hb[:,0]==0).mean()),'V_BLOCK_0X0000':float(((hb[:,0]==0)&(hb[:,1]==0)).mean()),'V_BLOCK_TAIL_00':float((hb[:,31]==0).mean()),'V_BLOCK_TAIL_8888':float(((hb[:,30]==0x88)&(hb[:,31]==0x88)).mean()),'V_GAME_0X00':float((hb[:,5]==0).mean())}
V_th={'V_BLOCK_0X00':1/256,'V_BLOCK_0X0000':1/65536,'V_BLOCK_TAIL_00':1/256,'V_BLOCK_TAIL_8888':1/65536,'V_GAME_0X00':1/256}
# PoW luck simulated: m ~ Poisson(64) hashes below T, h_min=T*min(U)
Ks=1_000_000; m=rng.poisson(64,Ks); m=m[m>0]
mins=np.array([rng.random(int(k)).min() for k in m[:200000]])
luck=1/mins
P_p={f'P_LUCK_{b}':float((luck>=2**(b-1)).mean()) for b in (10,14,18,24)}  # bit_length>=b  <=> T/h >= 2^(b-1)
P_th={f'P_LUCK_{b}':min(1,64/2**(b-1)) for b in (10,14,18,24)}
SC_DEF=('S_','T_HUNGRY','T_GLUTTON','T_SLOW','D_CONQUEROR','D_PERFECT','G_COMPACT','R_')
out=[];info={}
for b,(n,c,d,p,th) in enumerate(T):
    rec=dict(bit=b,name=n,cls=c,desc=d)
    if p:
        ind=np.array([1.0 if p(r) else 0.0 for r in rows]); k=int(ind.sum()); pr=k/N
        r_=float(np.corrcoef(ind,sc)[0,1]) if 0<k<N else float('nan')
        rec.update(src='game',k=k,p=pr,corr=r_)
        defsc=any(n.startswith(x) for x in SC_DEF)
        rec['group']='SC' if defsc or (k>=20 and abs(r_)>=0.10) else 'SI'
    elif n in Hind:
        pr=float(Hind[n].mean()); rec.update(src=f'height1-{HMAX}',p=pr,corr=0.0,group='SI',k=int(Hind[n].sum()))
    elif n in R_p and R_p[n] is not None: rec.update(src='sim',p=R_p[n],corr=None,group='SC')
    elif n in V_p: rec.update(src='sim4M',p=V_p[n],corr=0.0,group='SI')
    elif n in P_p: rec.update(src='sim PoW',p=P_p[n],corr=0.0,group='SI')
    else: rec.update(src='n/a',p=None,corr=None,group='SC' if n.startswith('S_') or n.startswith('T_') and False else ('SI' if n[0] in 'PVHW' else 'SI'))
    out.append(rec)
# special groups
for r in out:
    if r['name'] in('S_RECORD','S_RECORD_TIE','T_RECORD_STEPS'): r['group']='SC' if r['name'].startswith('S_') else 'SI'
    if r['name']=='T_STEPS_EQ_HEIGHT': r['p']=None; r['src']='height-rel'; r['group']='SI'
    if r['name']=='R_STEPS_SUFFIX': r['group']='SI'
    if r['name'].startswith('P_LZ') or r['name'] in('P_SOLO','P_CROWDED','P_LATE','P_DEBUT','P_BACK_TO_BACK','P_SHORT_NAME','P_NUMERIC_NAME','P_PALINDROME_NAME'): r['group']='SI'
def w(r):
    if r['p'] is None: return None
    if r['src']=='game' and r['k']==0: return int(math.floor(math.log2(N/3)))
    return int(max(0,min(16,round(-math.log2(max(r['p'],1e-9))))))
for r in out: r['w']=w(r)
json.dump(dict(N=N,tags=out,R_p=R_p,V_p=V_p,P_p=P_p),open(M+'tag_analysis.json','w'),indent=1,default=float)
# Trait points simulation (SI tags only, excluding unknown-p and chain-state)
si=[r for r in out if r['group']=='SI' and r['w'] is not None and r['src'] in('game','sim4M','sim PoW') or (r['group']=='SI' and r['src'].startswith('height1'))]
game_si=[r for r in si if r['src']=='game']
pts_game=np.array([sum(r_['w'] for r_ in game_si if tagdefs.T[r_['bit']][3](row)) for row in rows])
H_si=[r for r in si if r['src'].startswith('height1')]
pts_h=np.zeros(HMAX)
for r in H_si: pts_h+=Hind[r['name']]*r['w']
S=2_000_000
g=rng.integers(0,N,S); h=rng.integers(0,HMAX,S)
pts=pts_game[g]+pts_h[h]
for r in si:
    if r['src']=='sim4M': pts=pts+(rng.random(S)<r['p'])*r['w']
# luck: use bits tiers cumulative
lk=rng.choice(luck,S)
pts=pts+sum((lk>=2**(b-1))*0 for b in (10,))  # luck tags handled below
for r in si:
    if r['src']=='sim PoW':
        b=int(r['name'].split('_')[-1]); pts=pts+(lk>=2**(b-1))*r['w']
qs=[60,90,99,99.9,99.99]; thr=[float(np.percentile(pts,q)) for q in qs]
corr_pts=float(np.corrcoef(pts_game,sc)[0,1])
tier=dict(thresholds=dict(zip(qs,thr)),mean=float(pts.mean()),max=float(pts.max()),corr_gamepoints_vs_score=corr_pts,n_si_tags=len(si))
# fraction of 44-token draws from a score-skewed vault (scores<=44) reaching each trait tier
low=np.where(sc<=44)[0]
gl=rng.choice(low,S); ptsl=pts_game[gl]+pts_h[h]
for r in si:
    if r['src']=='sim4M': ptsl=ptsl+(rng.random(S)<r['p'])*r['w']
for r in si:
    if r['src']=='sim PoW':
        b=int(r['name'].split('_')[-1]); ptsl=ptsl+(lk>=2**(b-1))*r['w']
tier['pct_low_vault_reaching']={str(q):float((ptsl>=t).mean()) for q,t in zip(qs,thr)}
json.dump(tier,open(M+'tier_analysis.json','w'),indent=1)
print(N,tier)
edges=[8,15,24,34,50]; names=['Common','Uncommon','Rare','Epic','Legendary','Mythic']
def frac(p):
    idx=np.searchsorted(edges,p,side='right'); return [float((idx==i).mean()) for i in range(6)]
tier['int_edges']=edges; tier['tier_names']=names; tier['frac_all']=frac(pts); tier['frac_lowvault_le44']=frac(ptsl)
hi=np.where(sc>44)[0]; gh=rng.choice(hi,S); ptsh=pts_game[gh]+pts_h[h]
for r in si:
    if r['src']=='sim4M': ptsh=ptsh+(rng.random(S)<r['p'])*r['w']
    if r['src']=='sim PoW':
        b=int(r['name'].split('_')[-1]); ptsh=ptsh+(lk>=2**(b-1))*r['w']
tier['frac_highscore_gt44']=frac(ptsh)
json.dump(tier,open(M+'tier_analysis.json','w'),indent=1)
print(tier['frac_all'],tier['frac_lowvault_le44'],tier['frac_highscore_gt44'])
