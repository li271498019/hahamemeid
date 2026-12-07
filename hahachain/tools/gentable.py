import sys; sys.path.insert(0,'.')
from tagdefs import T,rows,N,pal,rep
fibs=set();a,b=1,2
while a<=10**6: fibs.add(a);a,b=b,a+b
meme={69,420,520,666,888,1024,1314,1337,2048,4096,8888,9999}
def asc(n):
    s=str(n); return len(s)>=3 and all(int(s[i+1])-int(s[i])==1 for i in range(len(s)-1))
def desc(n):
    s=str(n); return len(s)>=3 and all(int(s[i])-int(s[i+1])==1 for i in range(len(s)-1))
import math
hp={'H_GENESIS':lambda h:h==1,'H_FOUNDER':lambda h:h<=10,'H_EARLY_100':lambda h:h<=100,'H_EARLY_1000':lambda h:h<=1000,'H_ROUND_10':lambda h:h%10==0,'H_ROUND_100':lambda h:h%100==0,'H_ROUND_1000':lambda h:h%1000==0,'H_POW2':lambda h:h&(h-1)==0,'H_REPDIGIT':lambda h:rep(h),'H_PALINDROME':pal,'H_SEQ_ASC':asc,'H_SEQ_DESC':desc,'H_FIBONACCI':lambda h:h in fibs,'H_SQUARE':lambda h:math.isqrt(h)**2==h,'H_CUBE':lambda h:round(h**(1/3))**3==h,'H_MEME':lambda h:h in meme}
H=10000
out=['| bit | 标签 | 类 | 定义 | 实测/理论频率 |','|---|---|---|---|---|']
for b,(n,c,d,p,th) in enumerate(T):
    if p: f=f'{sum(1 for r in rows if p(r))}/{N} 局'
    elif n in hp: f=f'高度 1–{H} 内 {sum(1 for h in range(1,H+1) if hp[n](h))}/{H}'
    else: f=th or '—'
    out.append(f'| {b} | `{n}` | {c} | {d} | {f} |')
open('/workspace/haha-chain/tools/tags_table.md','w').write('\n'.join(out)+'\n')
print(len(T)); print('\n'.join(out[2:4]))
