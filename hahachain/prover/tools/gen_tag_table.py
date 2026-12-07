"""Generate lib/src/tag_table.rs from web/js/hahachain-tags.js (spec v1.2 §9.2, 20k-game freeze).
usage (from prover/): python tools/gen_tag_table.py ../web/js/hahachain-tags.js > lib/src/tag_table.rs"""
import json, re, sys
s = open(sys.argv[1]).read()
tags = json.loads(re.search(r'export const TAGS = (\[.*?\]);\n', s, re.S).group(1))
assert len(tags) == 120 and [t[0] for t in tags] == list(range(120))
print('// GENERATED from web/js/hahachain-tags.js (spec v1.2 §9.2, frozen on 20,000 games, L t210u 2026-12-05). bit = index. (name, is_SI, weight, provisional)')
print('pub const TAGS: [(&str, bool, u8, bool); 120] = [')
for t in tags:
    print('    ("%s", %s, %d, %s),' % (t[1], 'true' if t[2] == 'SI' else 'false', t[4], 'true' if t[5] else 'false'))
print('];')
