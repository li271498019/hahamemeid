"""HahaChain retarget sim: accept all shares below T; ASERT-style T' = clamp(T*S/c, T/4, T*4);
empty period: ease T*=4 and extend by W. Clock = BSC blocks, W=1333, S=64, 0.45s."""
from __future__ import annotations
import json, math
from pathlib import Path
import numpy as np

W, S, CLAMP, DT = 1333, 64.0, 4.0, 0.45
MAX_T, MIN_T = 1.0, 2.0**-224  # T_rel = T/2^256
RNG = np.random.default_rng(20261205)

def retarget(T, c):
    if c <= 0:
        T2 = T * CLAMP
    else:
        T2 = T * (S / c)
    T2 = min(max(T2, T / CLAMP), T * CLAMP)
    return min(max(T2, MIN_T), MAX_T)

def one_period(h, T):
    """hashes h per BSC block, period of W blocks. Returns (count, any)."""
    lam = h * W * min(T, 1.0)
    if lam <= 0:
        return 0
    if lam > 1e6:
        n = int(RNG.normal(lam, math.sqrt(lam)))
        return max(0, n)
    return int(RNG.poisson(lam))

def run_window(h, T, max_ext=32):
    ext = 0
    blocks = 0
    total_c = 0
    while True:
        c = one_period(h, T)
        blocks += W
        total_c += c
        if c > 0:
            return dict(sealed=True, blocks=blocks, extensions=ext, shares=c,
                        shares_total=total_c, T_used=T, T_next=retarget(T, c))
        T = retarget(T, 0)  # ×4 ease, clamped
        ext += 1
        if ext >= max_ext:
            return dict(sealed=False, blocks=blocks, extensions=ext, shares=0,
                        shares_total=0, T_used=T, T_next=T)

def simulate(schedule, T0):
    T, rec = T0, []
    for n, h in schedule:
        for _ in range(n):
            r = run_window(h, T)
            rec.append(dict(h=h, T_before=T, **r))
            T = r['T_next']
    return rec

def summ(rec, label):
    sealed = [r for r in rec if r['sealed']]
    iv = np.array([r['blocks'] for r in sealed], float)
    up = sum(1 for r in rec if r['T_next'] > r['T_before']*1.0000001)
    down = sum(1 for r in rec if r['T_next'] < r['T_before']*0.9999999)
    sh = np.array([r['shares'] for r in sealed], float)
    out = dict(
        label=label, n=len(rec), sealed=len(sealed),
        mean_interval_blocks=float(iv.mean()), median_interval_blocks=float(np.median(iv)),
        p_exact_W=float((iv==W).mean()), p_2W=float((iv==2*W).mean()),
        p_ge_3W=float((iv>=3*W).mean()), max_interval_blocks=int(iv.max()),
        mean_interval_min=float(iv.mean()*DT/60), max_interval_min=float(iv.max()*DT/60),
        p50_min=float(np.percentile(iv,50)*DT/60), p90_min=float(np.percentile(iv,90)*DT/60),
        p99_min=float(np.percentile(iv,99)*DT/60),
        windows_with_extension=int(sum(r['extensions']>0 for r in rec)),
        max_extensions=int(max(r['extensions'] for r in rec)),
        retarget_up=up, retarget_down=down, retarget_same=len(rec)-up-down,
        both_directions=up>0 and down>0, stalled=any(not r['sealed'] for r in rec),
        mean_shares=float(sh.mean()), median_shares=float(np.median(sh)),
        T_final_over_init=float(rec[-1]['T_next']/rec[0]['T_before']),
    )
    return out, iv

def conv_blocks(rec, start, end, factor):
    T_base = float(np.median([r['T_before'] for r in rec[start-200:start]]))
    target = T_base * factor
    series = [r['T_before'] for r in rec[start:end]]
    for i,t in enumerate(series):
        if abs(math.log(t/target)) < math.log(1.2):
            return i
    return None

def main():
    T0 = 2.0**-40
    h1 = S / (W * T0)  # calibrated 1x
    sc = {
        'steady_1x': simulate([(2000, h1)], T0),
        'step_up_10x': simulate([(400, h1),(400, 10*h1),(400, h1)], T0),
        'step_down_10x': simulate([(400, h1),(400, 0.1*h1),(400, h1)], T0),
        'miners_leave_1pct': simulate([(200, h1),(200, 0.01*h1),(200, h1)], T0),
    }
    summaries = {}
    for k, rec in sc.items():
        sm, iv = summ(rec, k)
        summaries[k] = sm
        print(k, {x: sm[x] for x in sm if x not in ('label',)})

    summaries['step_up_10x']['blocks_to_within_20pct_of_new_eq'] = conv_blocks(sc['step_up_10x'], 400, 800, 0.1)
    summaries['step_down_10x']['blocks_to_within_20pct_of_new_eq'] = conv_blocks(sc['step_down_10x'], 400, 800, 10)
    recm = sc['miners_leave_1pct']
    ext = np.array([r['extensions'] for r in recm[200:400]])
    summaries['miners_leave_1pct']['extensions_during_low'] = dict(
        mean=float(ext.mean()), max=int(ext.max()),
        p_zero=float((ext==0).mean()), p_ge1=float((ext>=1).mean()), p_ge2=float((ext>=2).mean()),
        p_ge3=float((ext>=3).mean()),
    )
    # post-return intervals (last 200)
    ivr = np.array([r['blocks'] for r in recm[400:]], float)
    summaries['miners_leave_1pct']['after_return_p_exact_W'] = float((ivr==W).mean())
    summaries['miners_leave_1pct']['after_return_mean_min'] = float(ivr.mean()*DT/60)

    # complete departure for 20 windows of BSC time, then return
    T = T0
    rec = [run_window(h1, T) for _ in range(100)]
    for r in rec: T=r['T_next']
    T_before_gap = T
    for _ in range(20):
        T = retarget(T, 0)
    T_after_gap = T
    first = run_window(h1, T)
    after = [first]
    T = first['T_next']
    for _ in range(99):
        r = run_window(h1, T); after.append(r); T=r['T_next']
    iva = np.array([r['blocks'] for r in after if r['sealed']], float)
    summaries['miners_gone_20W_then_return'] = dict(
        eases_during_gap=20,
        T_after_gap_over_before=float(T_after_gap/T_before_gap),
        first_sealed=first['sealed'], first_extensions=first['extensions'],
        first_interval_min=first['blocks']*DT/60,
        after_mean_min=float(iva.mean()*DT/60), after_p_exact_W=float((iva==W).mean()),
        stalled=not first['sealed'],
    )
    print('conv', summaries['step_up_10x']['blocks_to_within_20pct_of_new_eq'],
          summaries['step_down_10x']['blocks_to_within_20pct_of_new_eq'])
    print('leave', summaries['miners_leave_1pct']['extensions_during_low'])
    print('gone', summaries['miners_gone_20W_then_return'])
    (Path(__file__).resolve().parents[1] / 'docs' / 'measurements' / 'retarget_sim.json').write_text(
        json.dumps(dict(W=W,S=S,CLAMP=CLAMP,DT=DT,window_min=W*DT/60,
                        T0_rel=T0,h1_per_bsc_block=h1,summaries=summaries), indent=2))
    print('saved', {k: summaries[k].get('mean_interval_min') for k in summaries})

if __name__=='__main__':
    main()
