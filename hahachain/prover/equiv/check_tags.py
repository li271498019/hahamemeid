"""Cross-check the Rust tag vectors against tools/tagdefs.py predicates (per-game facts from tagfacts1000.json)
and report per-tag coverage. usage (from prover/): check_tags.py fixtures/tag-vectors.json ../tools/tagdefs.py equiv/data/tagfacts1000.json
tagdefs.py defines the game-derived tags (predicate on per-game facts); chain/height/hash tags have no predicate there
(they are cross-checked Rust-vs-JS and by hand-computed tables in tags_ref_tables)."""
import json, sys
import types
src = open(sys.argv[2]).read()
import re
src = re.sub(r"json\.load\(open\('[^']*tagfacts1000\.json'\)\)", "json.load(open(%r))" % sys.argv[3], src)
tagdefs = types.ModuleType('tagdefs'); exec(compile(src, 'tagdefs', 'exec'), tagdefs.__dict__)
doc = json.load(open(sys.argv[1]))
names = doc['tags']
assert [t[0] for t in tagdefs.T] == names, 'tagdefs order != vectors'
rows = {r['i']: r for r in tagdefs.rows}
mism = 0; cmp = 0; tagsx = set()
for v in doc['vectors']:
    if not v['name'].startswith('game-'): continue
    i = int(v['name'][5:]); r = rows[i]; bm = int(v['expected'], 16)
    for b, (n, c, d, p, th) in enumerate(tagdefs.T):
        if p is None: continue
        tagsx.add(n); cmp += 1
        want = bool(p(r)); got = bool((bm >> b) & 1)
        if want != got:
            mism += 1
            if mism < 10: print('MISMATCH', v['name'], n, 'tagdefs', want, 'rust', got)
print(f'tagdefs.py vs Rust: {len(tagsx)} predicate tags x 1000 games = {cmp} comparisons, {mism} mismatches')
cov = [0] * 120
for v in doc['vectors']:
    bm = int(v['expected'], 16)
    for b in range(120): cov[b] += (bm >> b) & 1
never = [names[b] for b in range(120) if cov[b] == 0]
print('tags never set in 1600 vectors:', never)
print('tags without tagdefs predicate (JS/Rust cross-check only):', [t[0] for t in tagdefs.T if t[3] is None])
sys.exit(1 if mism else 0)
