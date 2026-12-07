# hahachain/tools

> English version of `README.md`. Keep the two files in sync.

Scripts to check and reproduce the numbers in the spec. Not contracts, not a live service.

| Script | What it does | Depends on |
|---|---|---|
| `retarget_sim.py` | Simulation of difficulty that moves both up and down, about one block per 10 minutes (spec §6.4.1) | Python 3 and numpy only |
| `tagfreq.py` | Step-by-step replay, producing per-game tag facts (default seeds 0–999) | The existing `HahaAgent/` in the private repo (`rules.py`, `infer_int.py`, `weights/weights-int8.json`), numpy, pycryptodome |
| `tagdefs.py` | Definitions of the 120 rarity tags (spec §9.2) | Imported by `tiers.py` |
| `tiers.py` | Tag frequencies, Pearson correlation with score, Trait Tier thresholds | numpy, plus the facts file produced by `tagfreq.py` (optional) |

Run from `hahachain/`:

```
python3 tools/retarget_sim.py
PYTHONPATH=../HahaAgent python3 tools/tagfreq.py 0 1000 docs/measurements/tagfacts.json
```

Never put private keys, RPC keys, or server IPs in the scripts or their output. This directory does not contain a copy of `HahaAgent/`.
