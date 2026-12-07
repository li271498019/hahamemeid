import json
M='/workspace/haha-chain/measurements/'
A=json.load(open(M+'tag_analysis.json')); N=A['N']
def row(r):
    p=r['p']; ps='—' if p is None else (f"{p*100:.3g}%" if p>=0.0001 else f"{p:.1e}")
    if r['src']=='game' and r['k']==0: ps=f"0/{N}（未观察到，<{3/N*100:.2g}%，95%上界）"
    elif r['src']=='game': ps=f"{r['k']}/{N} = {p*100:.3g}%"
    c=r.get('corr'); cs='—' if c is None or c!=c else f"{c:+.2f}"
    src={'game':'实测','sim':'模拟','sim4M':'模拟 4M 哈希','sim PoW':'模拟 PoW 窗口','height-rel':'随高度','n/a':'随链上数据'}.get(r['src'],r['src'].replace('height1-','按高度 1–').replace('00000','0万') if r['src'].startswith('height') else r['src'])
    if r['src'].startswith('height1-'): src='按高度 1–100000'
    w='—' if r['w'] is None else str(r['w'])
    return f"| {r['bit']} | `{r['name']}` | {r['cls']} | {r['desc']} | {ps} | {src} | {cs} | {w} |"
hdr='| bit | 标签 | 类 | 定义 | 频率 | 来源 | 与 score 相关系数 | 权重 w |\n|---|---|---|---|---|---|---|---|\n'
si=[r for r in A['tags'] if r['group']=='SI']; sc=[r for r in A['tags'] if r['group']=='SC']
open('table_si.md','w').write(hdr+'\n'.join(row(r) for r in si)+'\n')
open('table_sc.md','w').write(hdr+'\n'.join(row(r) for r in sc)+'\n')
print(len(si),len(sc))
