"""Train the 153→96→56→4 int8 net from random Kaiming weights.

No hand-set weights, thresholds, or frozen rule subnets. `main()` runs
DAgger (30 rounds, lr decay, loop-sample mining 5x, 200-game dev selection),
then a black-box int8 evolution strategy (ES) that perturbs the exported
integer weights directly (M fixed, zero gradients). QAT was deleted in v4: its hand-written
STE had three hard bugs (chain rule multiplied instead of dividing by sw,
gWq1 hard-clipped to [-5,5], M recomputed every forward) and crashed the
model twice (v2 24.56->8.80, v3 40.47->21.81). REINFORCE was also removed
(it never beat DAgger); ES replaces both as the post-DAgger stage.
v5: 2 new inputs break short-body symmetric oscillation — dry_steps_q
(min(127, steps since last food), 0 at start, reset on eat) and
last_rel_action (-127 left / 0 straight / +127 right, 0 at start).
Reward is food, not time: +1 eat, -1 death, a small manhattan
shaping term, and -1 when 120 steps pass with no food (training only;
the game itself has no starvation rule).

RNG seed is 20261130.
"""
from __future__ import annotations

import json
import math
import os
import time

import numpy as np

from expert import Expert
from infer_int import IntModel, pack_bytes
from rules import IN_DIM, PARAMS, apply, clone, encode, keccak256, new_game, play

RNG_SEED = 20261130
SH = 24
HALF = 1 << (SH - 1)
# Signed codes already sit in -127..127. The float net sees obs/127;
# s_in = 1/127 folds that scale into M and the biases.
S_IN0 = 1.0 / 127.0
TRAIN_TAG = b"haha-greedy-dog-train-v2"
DEV_TAG = b"haha-greedy-dog-dev-v1"
HERE = os.path.dirname(os.path.abspath(__file__))
WEIGHT_PATH = os.path.join(HERE, "weights", "weights-int8.json")
CURVE_PATH = os.path.join(HERE, "reports", "train-curve.json")
CKPT_DIR = os.path.join(HERE, "checkpoints")
AUDIT_PATH = os.path.join(HERE, "reports", "weight-audit.json")


def stream_seed(tag: bytes, i: int) -> bytes:
    return keccak256(tag + int(i).to_bytes(32, "big"))


def kaiming(rng: np.random.Generator, fan_in: int, shape: tuple) -> np.ndarray:
    return rng.normal(0.0, math.sqrt(2.0 / fan_in), size=shape)


def init_params(rng: np.random.Generator):
    return [
        kaiming(rng, 153, (96, 153)),
        np.zeros(96),
        kaiming(rng, 96, (56, 96)),
        np.zeros(56),
        kaiming(rng, 56, (4, 56)),
        np.zeros(4),
    ]


def fatal_mask(st) -> np.ndarray:
    out = np.zeros(4, np.float64)
    for a in range(4):
        trial = clone(st)
        if apply(trial, a):
            out[a] = 1.0
    return out


def local_food_action(st) -> int | None:
    """Safe step that most reduces manhattan distance to the food.

    Used only to select the subset of BFS labels that are locally consistent.
    The stored target is still the BFS action.
    """
    if st.food < 0:
        prefs = [0, 0, 0, 0]
    else:
        hx, hy = st.snake[0] & 31, st.snake[0] >> 5
        fx, fy = st.food & 31, st.food >> 5
        dx, dy = fx - hx, fy - hy
        prefs = [-dy, dx, dy, -dx]
    best = None
    best_key = None
    for a in range(4):
        ns = clone(st)
        if apply(ns, a):
            continue
        ate = ns.score > st.score
        key = (0 if ate else 1, -prefs[a], a)
        if best_key is None or key < best_key:
            best_key = key
            best = a
    return best


def _rot_xy(x: int, y: int, k: int) -> tuple[int, int]:
    for _ in range(k % 4):
        x, y = y, 31 - x
    return x, y


def _rot_state(st, k: int):
    """Rotate the board 90° CCW, k times. Tie-breaks are not equivariant, so callers re-label."""
    from rules import State, rebuild_grid

    n = State()
    n.seed = st.seed
    n.obst = bytearray(1024)
    n.grid = bytearray(1024)
    n.snake = []
    for c in st.snake:
        x, y = _rot_xy(c & 31, c >> 5, k)
        n.snake.append((y << 5) | x)
    if st.food >= 0:
        x, y = _rot_xy(st.food & 31, st.food >> 5, k)
        n.food = (y << 5) | x
    else:
        n.food = -1
    for i in range(1024):
        if st.obst[i]:
            x, y = _rot_xy(i & 31, i >> 5, k)
            n.obst[(y << 5) | x] = 1
    n.food_k = st.food_k
    n.score = st.score
    n.steps = st.steps
    n.outcome = 0
    n.fatal = 255
    n.fur = 0
    n.repeated = False
    # v5: rotation preserves the heading-frame memory (last_rel is relative
    # to heading, so it is rotation-invariant; dry_steps is a count).
    n.dry_steps = st.dry_steps
    n.last_rel = st.last_rel
    rebuild_grid(n)
    return n


def collect_game(seed: bytes, student: IntModel | None, beta: float, max_steps: int, salt: int, agree_only: bool = False, augment: bool = False):
    """Label every visited state with the BFS expert.

    The student is executed except when its action is immediately fatal
    (then the expert moves, so the episode can continue) or when the
    beta schedule says to follow the expert. A repeated state ends the
    rollout: that orbit is not a target.
    """
    exp = Expert()
    st = new_game(seed)
    obs = np.empty(IN_DIM, np.int64)
    xs, ys, ws, fs = [], [], [], []
    # v4 loop mining: token -> step index, so a repeat can be traced back to
    # the loop entry. step_xs_start[s] = xs index where step s starts.
    first_idx = {}
    step_xs_start = []
    loop_entry_step = None
    died = False
    while st.steps < max_steps and len(xs) < max_steps:
        token = (tuple(st.snake), st.food, st.score)
        if token in first_idx:
            loop_entry_step = first_idx[token]
            break
        first_idx[token] = len(step_xs_start)
        step_xs_start.append(len(xs))
        a_exp, _n = exp.action(st)
        if a_exp is None:
            break
        if agree_only and a_exp != local_food_action(st):
            if apply(st, a_exp):
                died = True
                break
            continue
        from rules import absolute_action, facing_of, relative_action

        heading = facing_of(st)
        encode(st, obs)
        fatal_abs = fatal_mask(st)
        a_rel = relative_action(heading, a_exp)
        fatal = [fatal_abs[absolute_action(heading, r)] for r in range(4)]
        if student is None:
            pred_rel = a_rel
            pred_abs = a_exp
        else:
            pred_rel = int(student.action(obs))
            pred_abs = absolute_action(heading, pred_rel)
        pred = pred_rel
        disagree = pred_rel != a_rel
        # Openings differ on every map and are where a cloned policy dies.
        # Later cruising steps would otherwise drown them out.
        early = 12.0 if st.steps < 8 else (3.0 if st.steps < 40 else 1.0)
        # The step toward the food is blocked: this is the turn the net must learn.
        if st.food < 0:
            primary = 0
        else:
            hx, hy = st.snake[0] & 31, st.snake[0] >> 5
            fx, fy = st.food & 31, st.food >> 5
            prefs = [-(fy - hy), fx - hx, fy - hy, -(fx - hx)]
            primary = max(range(4), key=lambda i: (prefs[i], -i))
        turn = 8.0 if fatal_abs[primary] > 0 and a_exp != primary else 1.0
        # v3: mid/late-game states (score >= 15) are where long snakes die.
        mid = 4.0 if st.score >= 15 else 1.0
        xs.append(obs.copy())
        ys.append(int(a_rel))
        ws.append(early * (2.0 if disagree else 1.0) * turn * mid)
        fs.append(fatal)
        if augment and student is None:
            # Left/right mirror only. A 90° board rotation on top of the
            # heading frame would rotate the same state twice.
            encode(st, obs, mirror=True)
            y_m = {1: 3, 3: 1}.get(a_rel, a_rel)
            fatal_m = [fatal[0], fatal[3], fatal[2], fatal[1]]
            xs.append(obs.copy())
            ys.append(int(y_m))
            ws.append(early * turn * mid)
            fs.append(fatal_m)
        follow_expert = student is None or fatal_abs[pred_abs] > 0 or ((st.steps + salt) % 10) < int(round(beta * 10))
        act = a_exp if follow_expert else pred_abs
        if apply(st, act):
            died = True
            break
    if died and len(ws) > 0:
        # v3: the last 10 steps before death, 4x.
        for j in range(max(0, len(ws) - 10), len(ws)):
            ws[j] *= 4.0
    # v5 loop mining: 20 steps before the loop + all in-loop steps, 5x weight
    # (was 10x in v4; 5x avoids over-distorting the main distribution).
    # The loop is steps [loop_entry_step, t) and the pre-loop window is
    # [loop_entry_step-20, loop_entry_step); both are expert-labelled already.
    looped = loop_entry_step is not None
    if looped:
        start_xs = step_xs_start[max(0, loop_entry_step - 20)]
        for j in range(start_xs, len(ws)):
            ws[j] *= 5.0
    if not xs:
        return None
    return (
        np.asarray(xs, np.int16),
        np.asarray(ys, np.int64),
        np.asarray(ws, np.float64),
        np.asarray(fs, np.float64),
        looped,
    )


def _job_expert(i: int):
    # Short prefixes: 11k parameters will memorize long cruises and miss the rule.
    res = collect_game(stream_seed(TRAIN_TAG, i), None, 1.0, 80, i, agree_only=True, augment=True)
    if res is None:
        return None
    xs, ys, ws, fs, _looped = res
    return (xs, ys, ws, fs)


def _job_dagger(payload):
    i, wdict, beta, salt = payload
    seed = stream_seed(TRAIN_TAG, salt)
    res = collect_game(seed, IntModel(wdict), beta, 220, salt)
    if res is None:
        return (None, False, seed)
    xs, ys, ws, fs, looped = res
    return ((xs, ys, ws, fs), looped, seed)


def stack(parts):
    parts = [p for p in parts if p is not None]
    if not parts:
        return None
    return tuple(np.concatenate([p[k] for p in parts]) for k in range(4))


def ce_grad(logits: np.ndarray, y: np.ndarray, sample_w: np.ndarray):
    z = logits - logits.max(axis=1, keepdims=True)
    z = np.clip(z, -40, 40)
    p = np.exp(z)
    p /= p.sum(axis=1, keepdims=True)
    idx = np.arange(len(y))
    loss = -np.log(p[idx, y] + 1e-12) * sample_w
    g = p
    g[idx, y] -= 1.0
    g *= sample_w[:, None]
    denom = float(sample_w.sum()) + 1e-8
    return float(loss.sum() / denom), g / denom


class Adam:
    def __init__(self, params, lr: float, wd: float):
        self.lr = lr
        self.wd = wd
        self.t = 0
        self.m = [np.zeros_like(p) for p in params]
        self.v = [np.zeros_like(p) for p in params]

    def step(self, params, grads):
        self.t += 1
        b1c = 1 - 0.9 ** self.t
        b2c = 1 - 0.999 ** self.t
        for p, g, m, v in zip(params, grads, self.m, self.v):
            if self.wd:
                g = g + self.wd * p
            np.clip(g, -20.0, 20.0, out=g)
            m *= 0.9
            m += 0.1 * g
            v *= 0.999
            v += 0.001 * (g * g)
            p -= self.lr * (m / b1c) / (np.sqrt(v / b2c) + 1e-8)


def cosine(step: int, total: int, lo: float, hi: float) -> float:
    if total <= 1:
        return hi
    t = min(step, total - 1) / (total - 1)
    return lo + 0.5 * (hi - lo) * (1.0 + math.cos(math.pi * t))


def forward_hidden(params, x_int):
    x = np.asarray(x_int, np.float64) * S_IN0
    W1, b1, W2, b2, W3, b3 = params
    z1 = x @ W1.T + b1
    h1 = np.maximum(z1, 0.0)
    z2 = h1 @ W2.T + b2
    h2 = np.maximum(z2, 0.0)
    return x, z1, h1, z2, h2, h2 @ W3.T + b3


def float_backward(params, x_int, y, w, fatal, drop_dir: np.ndarray | None, aux: bool = True):
    x, z1, h1, z2, h2, logits = forward_hidden(params, x_int)
    if drop_dir is not None and drop_dir.any():
        # Recompute with dx/dy removed so the global 8×8 must carry food.
        x_int = np.array(x_int, np.int64, copy=True)
        x_int[drop_dir, 145:147] = 0
        x, z1, h1, z2, h2, logits = forward_hidden(params, x_int)
    if aux:
        pred = logits.argmax(1)
        w = w * np.where(pred != y, 3.0, 1.0)
    loss, g3 = ce_grad(logits, y, w)
    # Small hinge: fatal actions stay below the expert logit. λ is low
    # so food-seeking cross-entropy remains the objective.
    idx = np.arange(len(y))
    correct = logits[idx, y][:, None]
    diff = logits - correct + 2.0
    active = (fatal > 0) & (diff > 0) if aux else np.zeros_like(fatal, dtype=bool)
    if aux:
        active[idx, y] = False
    if aux and active.any():
        denom = float(w.sum()) + 1e-8
        pen = np.maximum(diff, 0.0) * active * w[:, None]
        loss += 0.25 * float(pen.sum() / denom)
        gh = active.astype(np.float64) * w[:, None]
        gh[idx, y] -= gh.sum(axis=1)
        g3 = g3 + 0.25 * gh / denom
    W1, b1, W2, b2, W3, b3 = params
    gW3 = g3.T @ h2
    gb3 = g3.sum(0)
    gh2 = g3 @ W3
    gz2 = gh2 * (z2 > 0)
    gW2 = gz2.T @ h1
    gb2 = gz2.sum(0)
    gh1 = gz2 @ W2
    gz1 = gh1 * (z1 > 0)
    gW1 = gz1.T @ x
    gb1 = gz1.sum(0)
    return loss, [gW1, gb1, gW2, gb2, gW3, gb3]


def train_float(params, X, y, w, fatal, epochs, lr_hi, lr_lo, rng, wd=1e-4, aux=True, drop_p=0.05, opt=None):
    """Train float params. `opt` is a persistent Adam (created once by the
    caller and reused across rounds); if None, a fresh Adam is created.
    Returns (last_loss, opt) so the caller can persist the optimizer state.
    """
    if opt is None:
        opt = Adam(params, lr_hi, wd)
    n = len(y)
    batches = max(1, math.ceil(n / 2048))
    total_steps = epochs * batches
    step = 0
    last = 0.0
    for ep in range(epochs):
        perm = rng.permutation(n)
        total = 0.0
        seen = 0
        for s in range(0, n, 2048):
            opt.lr = cosine(step, total_steps, lr_lo, lr_hi)
            step += 1
            idx = perm[s:s + 2048]
            drop = rng.random(len(idx)) < drop_p if aux else None
            loss, grads = float_backward(params, X[idx], y[idx], w[idx], fatal[idx], drop, aux=aux)
            opt.step(params, grads)
            total += loss * len(idx)
            seen += len(idx)
        sl = perm[:4096]
        logits = forward_hidden(params, X[sl])[-1]
        acc = float((logits.argmax(1) == y[sl]).mean())
        hist = np.bincount(logits.argmax(1), minlength=4)
        last = total / max(1, seen)
        print(f"  ep {ep+1}/{epochs} loss {last:.4f} acc {acc:.3f} lr {opt.lr:.5f} pred {hist.tolist()}", flush=True)
    return last, opt


def calibrate(params, X, rng):
    idx = rng.choice(len(X), size=min(8192, len(X)), replace=False)
    _x, _z1, h1, _z2, h2, _y = forward_hidden(params, X[idx])

    def scale(h):
        pos = h[h > 1e-6]
        if len(pos) == 0:
            return 1.0
        return max(float(np.quantile(pos, 0.995)) / 127.0, 1e-3)

    return scale(h1), scale(h2)


def quant_matrices(W, b, s_in, s_out, relu: bool):
    s_w = max(float(np.max(np.abs(W))), 1e-8) / 127.0
    Wq = np.clip(np.rint(W / s_w), -127, 127).astype(np.int64)
    bq = np.rint(b / (s_in * s_w))
    bq = np.clip(bq, -2147483648, 2147483647).astype(np.int64)
    M = 0
    if relu:
        M = int(max(1, np.rint(s_in * s_w / s_out * (1 << SH))))
    return Wq, bq, M, s_w


def export_dict(params, s_outs, rng_seed: int) -> dict:
    s1, s2 = s_outs
    W1, b1, W2, b2, W3, b3 = params
    Wq1, bq1, M1, _ = quant_matrices(W1, b1, S_IN0, s1, True)
    Wq2, bq2, M2, _ = quant_matrices(W2, b2, s1, s2, True)
    Wq3, bq3, _, _ = quant_matrices(W3, b3, s2, 1.0, False)
    n_params = int(Wq1.size + bq1.size + Wq2.size + bq2.size + Wq3.size + bq3.size)
    if n_params != PARAMS:
        raise RuntimeError(f"param count {n_params} != {PARAMS}")
    return {
        "format": "haha-greedy-dog-int8-v1",
        "rng_seed": rng_seed,
        "init": "kaiming_relu",
        "SH": SH,
        "architecture": [153, 96, 56, 4],
        "params": PARAMS,
        "activation": "relu-requant",
        "s_in0": S_IN0,
        "input_contract": {
            "frame": "heading; negative y is straight ahead",
            "local": "9x9 cy=-4..4 ahead-to-back, cx=-4..4 left-to-right",
            "global": "head-centered 8x8, gx,gy in -4..3, 4x4 patches, OOB counts blocked",
            "food": "dx_q, dy_q = trunc(d*127/31) in the same frame",
            "flood": "147..149 reachable cells (left/straight/right, cap 64, count*127//64); 150 can-reach-tail (127/0)",
            "memory": "151 dry_steps_q = min(127, steps since last food), 0 at game start, reset to 0 immediately on eating; 152 last_rel_action (-127 left / 0 straight / +127 right, 0 at game start; negated under mirror)",
            "actions": "0 straight, 1 right, 2 back, 3 left; world = (heading + relative) & 3",
            "codes": {
                "empty": 0,
                "wall_or_obstacle": -112,
                "head_neck": -127,
                "near_tail": -48,
                "tail": 0,
                "food": 127,
                "global_food": 127,
                "global_blocked": "-int(blocked*127//16)",
            },
        },
        "s_out": [s1, s2],
        "layers": [
            {"W": Wq1.tolist(), "b": bq1.tolist(), "M": int(M1)},
            {"W": Wq2.tolist(), "b": bq2.tolist(), "M": int(M2)},
        ],
        "W_out": Wq3.tolist(),
        "b_out": bq3.tolist(),
    }


def dequantize_ckpt(d: dict):
    """Rebuild float params from an int8 checkpoint dict (for resume after a
    VM reboot). Layers 1-2 recover their exact weight scale from M; the
    output layer has no M, so its scale is set so the dequantized weights
    have a Kaiming-like magnitude (argmax is scale-invariant)."""
    s1, s2 = d["s_out"]
    L1, L2 = d["layers"]
    Wq1 = np.asarray(L1["W"], np.float64); bq1 = np.asarray(L1["b"], np.float64)
    Wq2 = np.asarray(L2["W"], np.float64); bq2 = np.asarray(L2["b"], np.float64)
    Wq3 = np.asarray(d["W_out"], np.float64); bq3 = np.asarray(d["b_out"], np.float64)
    sw1 = float(L1["M"]) * s1 / (S_IN0 * (1 << SH))
    sw2 = float(L2["M"]) * s2 / (s1 * (1 << SH))
    sw3 = 0.01
    W1 = Wq1 * sw1; b1 = bq1 * (S_IN0 * sw1)
    W2 = Wq2 * sw2; b2 = bq2 * (s1 * sw2)
    W3 = Wq3 * sw3; b3 = bq3 * (s2 * sw3)
    return [W1, b1, W2, b2, W3, b3], (s1, s2)


def save_resume_state(path, rnd, params, best_params, best_s, best_w, best_stats, loop_pool, curve, opt=None):
    """Save full float training state after a DAgger round (survives VM reboots).

    v5: also saves the Adam optimizer state (m, v, t) so a resume does not
    lose momentum. Never resume from an int8 dequantized checkpoint — v4
    round 19 did that and scattered the round-18 converged boundary.
    """
    import json as _json
    extra = {}
    if opt is not None:
        extra["adam_m"] = np.array([m for m in opt.m], dtype=object)
        extra["adam_v"] = np.array([v for v in opt.v], dtype=object)
        extra["adam_t"] = np.array([opt.t])
        extra["adam_lr"] = np.array([opt.lr])
        extra["adam_wd"] = np.array([opt.wd])
    np.savez(path,
             rnd=np.array([rnd]),
             params=np.array([p for p in params], dtype=object),
             best_params=np.array([p for p in best_params], dtype=object),
             best_s=np.array(best_s),
             loop_pool=np.array(loop_pool, dtype=object),
             best_stats=_json.dumps(best_stats),
             **extra)
    with open(path + ".curve.json", "w") as f:
        _json.dump(curve, f)
    # best int8 weights live in checkpoints/ already; keep a copy here too
    with open(path + ".best.json", "w") as f:
        _json.dump(best_w, f)


def load_resume_state(path):
    import json as _json
    z = np.load(path, allow_pickle=True)
    curve = _json.load(open(path + ".curve.json"))
    best_w = _json.load(open(path + ".best.json"))
    out = {
        "rnd": int(z["rnd"][0]),
        "params": [np.asarray(p, np.float64) for p in z["params"]],
        "best_params": [np.asarray(p, np.float64) for p in z["best_params"]],
        "best_s": tuple(float(x) for x in z["best_s"]),
        "loop_pool": list(z["loop_pool"]),
        "best_stats": _json.loads(str(z["best_stats"])),
        "curve": curve,
        "best_w": best_w,
    }
    if "adam_m" in z:
        out["adam_m"] = [np.asarray(m, np.float64) for m in z["adam_m"]]
        out["adam_v"] = [np.asarray(v, np.float64) for v in z["adam_v"]]
        out["adam_t"] = int(z["adam_t"][0])
        out["adam_lr"] = float(z["adam_lr"][0])
        out["adam_wd"] = float(z["adam_wd"][0])
    return out


def restore_adam(params, state, lr, wd):
    """Rebuild an Adam from saved (m, v, t); returns None if not saved."""
    if "adam_m" not in state:
        return None
    opt = Adam(params, lr, wd)
    opt.m = [m.copy() for m in state["adam_m"]]
    opt.v = [v.copy() for v in state["adam_v"]]
    opt.t = state["adam_t"]
    return opt


# v4: QAT deleted (3 hard bugs in qat_backward: STE multiplied by sw
# instead of dividing, gWq1 hard-clipped to [-5,5], M recomputed every
# forward). DAgger float exports int8 directly; ES fine-tunes it.




def _play_seed(payload):
    from rules import play

    seed, wdict, ablate = payload
    model = IntModel(wdict)

    def decide(st, obs):
        if ablate:
            obs = np.array(obs, copy=True)
            obs[81:145] = 0
        return model.decide(st, obs)

    r = play(seed, decide)
    return (r.score, r.steps, r.outcome, bool(r.repeated))


def summarize_rows(rows: list) -> dict:
    n = len(rows)
    scores = [r[0] for r in rows]
    steps = [r[1] for r in rows]
    caps = sum(1 for r in rows if r[2] == 4 or r[3])
    early = sum(1 for s in steps if s < 50)
    spf = [st / sc for sc, st, _o, rep in rows if sc > 0 and not rep]
    live = [s for s, rep in zip(steps, (r[3] for r in rows)) if not rep]
    ys = sorted(scores)
    return {
        "n": n,
        "mean_score": sum(scores) / n,
        "median_score": ys[len(ys) // 2],
        "mean_steps": sum(steps) / n,
        "mean_steps_live": (sum(live) / len(live)) if live else 0.0,
        "median_steps": sorted(steps)[len(steps) // 2],
        "cap_rate": caps / n,
        "early_rate": early / n,
        "spf": (sum(spf) / len(spf)) if spf else 999.0,
    }


def dev_eval(wdict, n=64, ablate=False) -> dict:
    from concurrent.futures import ProcessPoolExecutor

    payload = [(stream_seed(DEV_TAG, i), wdict, ablate) for i in range(n)]
    with ProcessPoolExecutor(max_workers=4) as ex:
        rows = list(ex.map(_play_seed, payload, chunksize=1))
    stats = summarize_rows(rows)
    tag = "ablate" if ablate else "dev"
    print(
        f"  {tag} n={n} score {stats['mean_score']:.2f} med {stats['median_score']} "
        f"steps {stats['mean_steps_live']:.0f} spf {stats['spf']:.1f} "
        f"cap {stats['cap_rate']:.3f} early {stats['early_rate']:.3f}",
        flush=True,
    )
    return stats


def better(a: dict | None, b: dict) -> bool:
    if a is None:
        return True
    # v4: cap penalty 100 (was 50). A higher score with a cap does not win.
    return (b["mean_score"] - 100.0 * b["cap_rate"]) > (a["mean_score"] - 100.0 * a["cap_rate"])


def passes(stats: dict) -> bool:
    return (
        stats["mean_score"] >= 25.0
        and stats["mean_steps_live"] >= 300.0
        and stats["cap_rate"] < 0.01
        and stats["spf"] < 80.0
    )


def audit_weights(w: dict) -> dict:
    W1 = np.asarray(w["layers"][0]["W"], np.int64)
    W2 = np.asarray(w["layers"][1]["W"], np.int64)
    W3 = np.asarray(w["W_out"], np.int64)
    b1 = np.asarray(w["layers"][0]["b"], np.int64)
    b2 = np.asarray(w["layers"][1]["b"], np.int64)
    b3 = np.asarray(w["b_out"], np.int64)

    def layer(name, arr):
        return {
            "name": name,
            "count": int(arr.size),
            "nonzero_pct": round(100.0 * float(np.count_nonzero(arr)) / arr.size, 2),
            "unique_values": int(len(np.unique(arr))),
            "min": int(arr.min()),
            "max": int(arr.max()),
        }

    # Column L2 of the float-scale int8 weights, split by input group.
    # local 0:81, global 81:145, food 145:147, flood 147:151, memory 151:153.
    def grp(sl):
        block = W1[:, sl].astype(np.float64)
        return round(float(np.linalg.norm(block)), 2)

    return {
        "rng_seed": w.get("rng_seed"),
        "init": w.get("init"),
        "layers": [layer("W1", W1), layer("W2", W2), layer("W3", W3)],
        "biases": [layer("b1", b1), layer("b2", b2), layer("b3", b3)],
        "W1_group_l2": {"local_9x9": grp(slice(0, 81)), "global_8x8": grp(slice(81, 145)), "food_dxdy": grp(slice(145, 147)), "flood": grp(slice(147, 151)), "memory": grp(slice(151, 153))},
    }


def save_checkpoint(wdict, name):
    """Persist a best-so-far weights dict to checkpoints/ (json + packed bin)."""
    os.makedirs(CKPT_DIR, exist_ok=True)
    with open(os.path.join(CKPT_DIR, name + ".json"), "w", encoding="utf-8") as f:
        json.dump(wdict, f)
    with open(os.path.join(CKPT_DIR, name + ".bin"), "wb") as f:
        f.write(pack_bytes(wdict))
    print(f"  checkpoint saved checkpoints/{name}", flush=True)


def save_weights(wdict):
    os.makedirs(os.path.dirname(WEIGHT_PATH), exist_ok=True)
    with open(WEIGHT_PATH, "w", encoding="utf-8") as f:
        json.dump(wdict, f)
    blob = pack_bytes(wdict)
    with open(os.path.join(HERE, "weights", "weights-int8.bin"), "wb") as f:
        f.write(blob)
    return blob


def mix_sets(expert, dagger_parts, rng, expert_cap=40000):
    Xe, ye, we, fe = expert
    if len(ye) > expert_cap:
        sel = rng.choice(len(ye), size=expert_cap, replace=False)
        Xe, ye, we, fe = Xe[sel], ye[sel], we[sel], fe[sel]
    if not dagger_parts:
        return Xe, ye, we, fe
    Xd, yd, wd, fd = stack(dagger_parts)
    if len(yd) > 70000:
        sel = rng.choice(len(yd), size=70000, replace=False)
        Xd, yd, wd, fd = Xd[sel], yd[sel], wd[sel], fd[sel]
    return (
        np.concatenate([Xe, Xd]),
        np.concatenate([ye, yd]),
        np.concatenate([we, wd]),
        np.concatenate([fe, fd]),
    )


# v4: REINFORCE deleted (never beat DAgger in v2/v3). ES replaces it.



# ---------------------------------------------------------------------------
# v4: int8 black-box evolution strategy (ES) + loop regression pool.
# ---------------------------------------------------------------------------
ES_TRAIN_BASE = 600000  # disjoint from DAgger salts (100000-135063) and dev/test


def _es_play(payload):
    seed, wdict = payload
    model = IntModel(wdict)
    r = play(seed, model.decide)
    return (r.score, r.steps, r.outcome, bool(r.repeated))


def _es_play_indexed(payload):
    """Module-level (picklable) ES game play with a candidate index.

    payload = (seed, wdict, cand_idx). Returns (cand_idx, row). Used by
    run_es to flatten all candidates x seeds into ONE ProcessPoolExecutor
    per generation — no nested pools (daemonic workers cannot have children)
    and no local closures (unpicklable).
    """
    seed, wdict, cand_idx = payload
    model = IntModel(wdict)
    r = play(seed, model.decide)
    return (cand_idx, (r.score, r.steps, r.outcome, bool(r.repeated)))


def loop_pool_caps(wdict, loop_pool) -> int:
    """Number of capped games (outcome==4 or repeated) in the loop pool."""
    from concurrent.futures import ProcessPoolExecutor

    if not loop_pool:
        return 0
    payload = [(s, wdict) for s in loop_pool]
    with ProcessPoolExecutor(max_workers=4) as ex:
        rows = list(ex.map(_es_play, payload, chunksize=1))
    return sum(1 for r in rows if r[2] == 4 or r[3])


def es_objective(wdict, n_train=128, loop_pool=None):
    """Objective on fixed train seeds + loop pool. Returns (obj, stats, pool_caps).

    v5: smooth stepped penalty — obj = mean_score - 100.0 * cap_rate
    - 8.0 * pool_caps. Each loop fixed in the pool is worth +8 immediately,
    so ES can climb 3 -> 2 -> 1 -> 0 instead of being blocked by a
    pool_caps == 0 hard gate (v4: all 10 generations rejected, 0 gain).
    """
    from concurrent.futures import ProcessPoolExecutor

    seeds = [stream_seed(TRAIN_TAG, ES_TRAIN_BASE + i) for i in range(n_train)]
    if loop_pool:
        seeds = seeds + list(loop_pool)
    payload = [(s, wdict) for s in seeds]
    with ProcessPoolExecutor(max_workers=4) as ex:
        rows = list(ex.map(_es_play, payload, chunksize=1))
    stats = summarize_rows(rows)
    pool_caps = 0
    if loop_pool:
        pool_rows = rows[n_train:]
        pool_caps = sum(1 for r in pool_rows if r[2] == 4 or r[3])
    obj = stats["mean_score"] - 100.0 * stats["cap_rate"] - 8.0 * pool_caps
    return obj, stats, pool_caps


def es_perturb(wdict, rng, n_coords=120):
    """Perturb a few int8 weight/bias coordinates by +-1 or +-2. M fixed."""
    import copy

    cand = copy.deepcopy(wdict)
    targets = []
    for li in range(2):
        targets.append(("W", cand["layers"][li]["W"]))
        targets.append(("b", cand["layers"][li]["b"]))
    targets.append(("W", cand["W_out"]))
    targets.append(("b", cand["b_out"]))
    for _ in range(n_coords):
        kind, arr = targets[int(rng.integers(0, len(targets)))]
        delta = int(rng.choice([-2, -1, 1, 2]))
        if kind == "W":
            r = int(rng.integers(0, len(arr)))
            c = int(rng.integers(0, len(arr[r])))
            v = int(arr[r][c]) + delta
            arr[r][c] = max(-128, min(127, v))
        else:
            idx = int(rng.integers(0, len(arr)))
            arr[idx] = int(arr[idx]) + delta
    return cand


def run_es(best_w, loop_pool, rng, generations=40, n_train=64, n_offspring=4, max_generations=50):
    """v5 (1+4)-ES on int8 weights, SINGLE flat ProcessPoolExecutor per
    generation. All offspring x (n_train + pool) games are flattened
    into one pool (module-level _es_play_indexed), so there is no nested
    pool and no unpicklable closure. Keeps the best offspring if it
    strictly improves the smooth objective (mean - 100*cap_rate - 8*pool_caps).
    No pool_caps == 0 hard gate. Early-stops if pool_caps is 0 and the
    objective has not improved for 10 consecutive generations (up to
    max_generations). Returns (best_w, best_obj, curve_rows). The caller
    re-checks the result on the 200-game dev set before adopting it.

    n_train=64, n_offspring=4 (not 16): measured ~1.2s CPU per game on this
    4-core box, so (1+16)x82 games is ~6.5min/generation (40 gens = 4.3h,
    infeasible); (1+4)x82 is ~98s per generation (40 gens ~= 65min).
    The final 200-game dev check absorbs the extra noise.
    """
    from concurrent.futures import ProcessPoolExecutor

    cur_w = best_w
    cur_obj, cur_stats, cur_pool = es_objective(cur_w, n_train, loop_pool)
    print(
        f"  es gen 0 obj {cur_obj:.2f} score {cur_stats['mean_score']:.2f} "
        f"cap {cur_stats['cap_rate']:.3f} pool_caps {cur_pool}",
        flush=True,
    )
    curve = []
    best_obj = cur_obj
    stale = 0
    seeds = [stream_seed(TRAIN_TAG, ES_TRAIN_BASE + i) for i in range(n_train)]
    if loop_pool:
        seeds = seeds + list(loop_pool)
    for gen in range(1, max_generations + 1):
        cands = [es_perturb(cur_w, rng) for _ in range(n_offspring)]
        # Flat: every (candidate, seed) pair in one pool, no nesting.
        payloads = []
        for ci, cand in enumerate(cands):
            for s in seeds:
                payloads.append((s, cand, ci))
        with ProcessPoolExecutor(max_workers=4) as ex:
            indexed = list(ex.map(_es_play_indexed, payloads, chunksize=1))
        # Group rows by candidate and score each one.
        per_cand = [[] for _ in range(n_offspring)]
        for ci, row in indexed:
            per_cand[ci].append(row)
        results = []
        for ci in range(n_offspring):
            rows = per_cand[ci]
            stats = summarize_rows(rows)
            pool_caps = 0
            if loop_pool:
                pool_rows = rows[n_train:]
                pool_caps = sum(1 for r in pool_rows if r[2] == 4 or r[3])
            obj = stats["mean_score"] - 100.0 * stats["cap_rate"] - 8.0 * pool_caps
            results.append((obj, stats, pool_caps))
        # Take the best offspring by smooth objective.
        best_i = max(range(len(results)), key=lambda i: results[i][0])
        obj, stats, pool_caps = results[best_i]
        accepted = obj > cur_obj
        if accepted:
            cur_w = cands[best_i]
            cur_obj = obj
            stale = 0
            print(
                f"  es gen {gen} ACCEPT obj {obj:.2f} score {stats['mean_score']:.2f} "
                f"cap {stats['cap_rate']:.3f} pool_caps {pool_caps}",
                flush=True,
            )
        else:
            stale += 1
            print(
                f"  es gen {gen} reject best-of-{n_offspring} obj {obj:.2f} pool_caps {pool_caps}",
                flush=True,
            )
        if obj > best_obj:
            best_obj = obj
        curve.append({
            "stage": f"es-{gen}",
            "loss": None,
            "mean_score": stats["mean_score"],
            "median_score": stats["median_score"],
            "mean_steps": stats["mean_steps"],
            "mean_steps_live": stats["mean_steps_live"],
            "median_steps": stats["median_steps"],
            "cap_rate": stats["cap_rate"],
            "early_rate": stats["early_rate"],
            "spf": stats["spf"],
            "es_obj": obj,
            "pool_caps": pool_caps,
            "accepted": bool(accepted),
        })
        if gen >= generations:
            # Target generations reached; only continue if still improving.
            if pool_caps == 0 and stale >= 10:
                print(f"  es early stop at gen {gen}: pool clean and obj stale {stale} gens", flush=True)
                break
            if gen >= max_generations:
                break
    return cur_w, cur_obj, curve


def main():
    import sys as _sys
    from concurrent.futures import ProcessPoolExecutor

    os.makedirs(os.path.join(HERE, "weights"), exist_ok=True)
    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    rng = np.random.default_rng(RNG_SEED)
    t0 = time.time()
    _args = _sys.argv[1:]
    resume_ckpt = None; resume_state = None; start_rnd = 0
    if "--resume-ckpt" in _args:
        resume_ckpt = _args[_args.index("--resume-ckpt") + 1]
    if "--resume" in _args:
        resume_state = _args[_args.index("--resume") + 1]
    if "--resume-round" in _args:
        start_rnd = int(_args[_args.index("--resume-round") + 1])
    print(f"kaiming init seed {RNG_SEED}", flush=True)
    curve = []
    loop_pool = []  # train-stream seeds (bytes) that looped during DAgger
    dagger_parts = []

    # Expert data is needed for mix_sets in every mode (deterministic).
    print("collect expert", flush=True)
    with ProcessPoolExecutor(max_workers=4) as ex:
        expert = stack(list(ex.map(_job_expert, range(800), chunksize=8)))
    print(f"  expert samples {len(expert[1])} ({time.time()-t0:.1f}s)", flush=True)

    if resume_state:
        st = load_resume_state(resume_state)
        params = st["params"]; best_params = st["best_params"]; best_s = st["best_s"]
        best_w = st["best_w"]; best_stats = st["best_stats"]; loop_pool = st["loop_pool"]
        curve = st["curve"]; start_rnd = st["rnd"] + 1
        rollout_w = best_w
        # v5: restore the full float state AND the Adam optimizer state.
        # Never resume from an int8 dequantized checkpoint (v4 round 19 did
        # that and scattered the round-18 converged boundary).
        opt = restore_adam(params, st, 8e-4, 1e-4)
        print(f"resumed full state: next round {start_rnd+1}, best {best_stats['mean_score']:.2f} pool {len(loop_pool)} adam {'restored' if opt is not None else 'fresh'}", flush=True)
    elif resume_ckpt:
        import json as _json
        print("WARNING: resuming from an int8 checkpoint (dequantized). Prefer --resume with a full float resume.npz.", flush=True)
        d = _json.load(open(resume_ckpt))
        params, s_outs = dequantize_ckpt(d)
        best_params = [p.copy() for p in params]; best_s = s_outs; best_w = d
        rollout_w = d
        opt = None
        # Re-verify the checkpoint on the 200-game dev set for an honest best_stats.
        stats200 = dev_eval(d, 200)
        best_stats = stats200
        curve.append({"stage": "resume-ckpt", **stats200})
        print(f"resumed from checkpoint {resume_ckpt}: next round {start_rnd+1}, best {best_stats['mean_score']:.2f}", flush=True)
    else:
        params = init_params(rng)
        X, y, w, fatal = expert
        loss, opt = train_float(params, X, y, w, fatal, epochs=12, lr_hi=1.5e-3, lr_lo=2e-4, rng=rng, wd=1e-4, aux=False, drop_p=0.0)
        s_outs = calibrate(params, X, rng)
        wdict = export_dict(params, s_outs, RNG_SEED)
        stats = dev_eval(wdict, 200)
        curve.append({"stage": "bc", "loss": loss, **stats})
        best_stats = stats
        best_params = [p.copy() for p in params]
        best_s = s_outs
        best_w = wdict
        rollout_w = wdict
        save_checkpoint(best_w, "bc")

    # v5: DAgger runs 30 rounds with lr decay (rounds 1-14 full lr, 15-22
    # x0.5, 23-30 x0.2) and a fixed 200-game dev set for selection. No early
    # exit. The v4 passes() early exit is gone (v3 was still climbing at
    # round 18 when 64-game passes() called it done, which also skipped RL
    # and hid the 1.5% tail cap).
    for rnd in range(start_rnd, 30):
        beta = max(0.0, 0.8 - 0.08 * rnd)
        # v5 lr decay: stabilize the late rounds (v4's fixed lr made the
        # weights oscillate 32-37 in rounds 19-35).
        if rnd < 14:
            lr_factor = 1.0
        elif rnd < 22:
            lr_factor = 0.5
        else:
            lr_factor = 0.2
        print(f"dagger {rnd+1} beta {beta:.2f} lr_x{lr_factor}", flush=True)
        salt0 = 100000 + rnd * 1000
        payload = [(j, rollout_w, beta, salt0 + j) for j in range(64)]
        with ProcessPoolExecutor(max_workers=4) as ex:
            got = list(ex.map(_job_dagger, payload, chunksize=1))
        parts = [g[0] for g in got if g[0] is not None]
        # v4: loop mining — collect seeds that looped into the regression pool.
        new_loops = [g[2] for g in got if g[1]]
        for s in new_loops:
            if s not in loop_pool:
                loop_pool.append(s)
        if len(loop_pool) > 50:
            loop_pool = loop_pool[-50:]
        print(f"  looped this round {len(new_loops)}, pool {len(loop_pool)}", flush=True)
        part = stack(parts)
        if part is None:
            continue
        print(f"  new samples {len(part[1])}", flush=True)
        dagger_parts.append(part)
        # v3 sliding window: keep only the last 10 DAgger rounds, dropping
        # the earliest low-score trajectories.
        if len(dagger_parts) > 10:
            dagger_parts = dagger_parts[-10:]
        # On-policy states dominate. Expert cruising data is a small anchor.
        X, y, w, fatal = mix_sets(expert, dagger_parts, rng, expert_cap=8000)
        loss, opt = train_float(params, X, y, w, fatal, epochs=6, lr_hi=8e-4 * lr_factor, lr_lo=1e-4 * lr_factor, rng=rng, wd=1e-4, aux=False, drop_p=0.0, opt=opt)
        s_outs = calibrate(params, X, rng)
        wdict = export_dict(params, s_outs, RNG_SEED)
        # Roll out the policy we just trained, not a frozen early checkpoint.
        rollout_w = wdict
        # v5: selection on the fixed 200-game dev set (the formal benchmark
        # from v5 on; no 64-game quick eval for final selection).
        stats = dev_eval(wdict, 200)
        curve.append({"stage": f"dagger-{rnd+1}", "beta": beta, "loss": loss, **stats})
        if better(best_stats, stats):
            pool_caps = loop_pool_caps(wdict, loop_pool) if loop_pool else 0
            print(
                f"  200-game: score {stats['mean_score']:.2f} "
                f"cap {stats['cap_rate']:.3f} pool_caps {pool_caps}",
                flush=True,
            )
            best_stats = stats
            best_params = [p.copy() for p in params]
            best_s = s_outs
            best_w = wdict
            save_checkpoint(best_w, f"dagger-{rnd+1}")
            print("  new best (200-game)", flush=True)
        # v5: persist full float state + Adam state every round so a reboot
        # resumes exactly (never from an int8 dequantized checkpoint).
        save_resume_state(os.path.join(HERE, "resume.npz"), rnd, params, best_params, best_s, best_w, best_stats, loop_pool, curve, opt=opt)

    # v5: ES on the best int8 weights (replaces QAT + REINFORCE).
    # (1+4) flat-parallel, smooth objective (mean - 100*cap_rate - 8*pool_caps),
    # no pool_caps == 0 hard gate. 40 target generations, up to 50.
    # n_train=64 (measured: 25s vs 48s at 128 on this 4-core box).
    # Offspring 4 (not 16): measured ~1.2s CPU per game, so (1+16)x82 games
    # is ~6.5min/generation (40 gens = 4.3h, infeasible); (1+4)x82 is ~98s
    # per generation (40 gens ~= 65min). The smooth penalty, not the
    # offspring count, is what lets ES climb pool_caps 9 -> 0 step by step.
    print(
        f"es: starting from best score {best_stats['mean_score']:.2f} "
        f"cap {best_stats['cap_rate']:.3f} pool {len(loop_pool)}",
        flush=True,
    )
    es_w, es_obj, es_curve = run_es(best_w, loop_pool, rng, generations=40, n_train=64, n_offspring=4, max_generations=50)
    curve.extend(es_curve)
    # Final 200-game dev eval of the ES-polished weights; adopt only if it
    # beats the DAgger best by the -100 objective. No pool gate (the smooth
    # ES objective already prices pool_caps at -8 each).
    final_stats = dev_eval(es_w, 200)
    pool_caps = loop_pool_caps(es_w, loop_pool) if loop_pool else 0
    print(
        f"es final 200-game: score {final_stats['mean_score']:.2f} "
        f"cap {final_stats['cap_rate']:.3f} pool_caps {pool_caps}",
        flush=True,
    )
    if better(best_stats, final_stats):
        best_stats = final_stats
        best_w = es_w
        save_checkpoint(best_w, "es-final")
        print("  es kept", flush=True)
    else:
        print("  es did not improve, keeping dagger best", flush=True)

    blob = save_weights(best_w)
    audit = audit_weights(best_w)
    audit["dev"] = best_stats
    audit["loop_pool_size"] = len(loop_pool)
    audit["es_obj"] = es_obj
    with open(CURVE_PATH, "w", encoding="utf-8") as f:
        json.dump(curve, f, indent=2)
    with open(AUDIT_PATH, "w", encoding="utf-8") as f:
        json.dump(audit, f, indent=2)
    print("saved", WEIGHT_PATH, "bytes", len(blob))
    print("audit", json.dumps(audit["layers"]), json.dumps(audit["W1_group_l2"]))
    print(f"done in {time.time()-t0:.0f}s best score {best_stats['mean_score']:.2f} cap {best_stats['cap_rate']:.3f}")


if __name__ == "__main__":
    main()
