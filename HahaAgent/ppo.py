# ppo.py — PyTorch PPO fine-tuning for HahaChain v6.
"""PPO fine-tuning from v5 DAgger-18 float weights (153->96->56->4).

Why PPO (seed-data person): DAgger labels come from the BFS expert, which
only looks at the current board and never looks at dry_steps / last_rel.
In pure supervised DAgger those 2 dims carry ~0 mutual information with the
labels (W1 L2 on them is only 249.72), so the model can never learn a
symmetry-breaking policy from DAgger. Only RL — penalizing repeat states
and long dry spells directly — can make dry_steps work.

Reward: +1 per food, -1 on death, -3 and terminate immediately on a
no-eat repeat state, -0.02 per step after 80 consecutive dry steps,
-beta * KL(current || ref) per step (ref = frozen DAgger-18 policy).
PPO clip 0.1, GAE (gamma 0.99, lam 0.95), LR 1e-4 cosine annealing.
Sampling: N games/round via 4 workers (train-stream seeds + loop pool,
pool = 10%). Dev eval every 5 rounds on the fixed 200-game dev set
(real int8 inference); keep the best checkpoint.
"""
from __future__ import annotations

import json
import math
import os
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch
import torch.nn as nn

from rules import IN_DIM, MAX_STEPS, absolute_action, apply, encode, facing_of, new_game
from train import (DEV_TAG, RNG_SEED, TRAIN_TAG, better, calibrate, dev_eval,
                   export_dict, save_checkpoint, save_weights, stream_seed)

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(HERE, "train_ppo.log")
RESUME_PATH = os.path.join(HERE, "ppo_resume.npz")

# --- config ---
GAMMA = 0.99
LAM = 0.95
CLIP = 0.1
KL_BETA = 0.05
LR0 = 1e-4
ENT_COEF = 0.01
VF_COEF = 0.5
MAX_GRAD_NORM = 0.5
EPOCHS = 4
MINIBATCH = 8192
GAMES_PER_ROUND = 128
POOL_FRAC = 0.10
DRY_PENALTY_START = 80
DRY_PENALTY = 0.02
LOOP_PENALTY = 3.0
TOTAL_ROUNDS = 60
EVAL_EVERY = 5


def log(msg: str) -> None:
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


class PolicyNet(nn.Module):
    """153->96->56->4 policy + 56->1 value. Trunk + policy init from DAgger."""

    def __init__(self) -> None:
        super().__init__()
        self.fc1 = nn.Linear(153, 96)
        self.fc2 = nn.Linear(96, 56)
        self.policy_head = nn.Linear(56, 4)
        self.value_head = nn.Linear(56, 1)

    def forward(self, x):
        h = torch.relu(self.fc1(x))
        h = torch.relu(self.fc2(h))
        return self.policy_head(h), self.value_head(h).squeeze(-1)

    def load_np(self, params) -> None:
        W1, b1, W2, b2, W3, b3 = [np.asarray(p, np.float64) for p in params]
        with torch.no_grad():
            self.fc1.weight.copy_(torch.from_numpy(W1.astype(np.float32)))
            self.fc1.bias.copy_(torch.from_numpy(b1.astype(np.float32)))
            self.fc2.weight.copy_(torch.from_numpy(W2.astype(np.float32)))
            self.fc2.bias.copy_(torch.from_numpy(b2.astype(np.float32)))
            self.policy_head.weight.copy_(torch.from_numpy(W3.astype(np.float32)))
            self.policy_head.bias.copy_(torch.from_numpy(b3.astype(np.float32)))
            nn.init.normal_(self.value_head.weight, std=0.01)
            nn.init.zeros_(self.value_head.bias)

    def policy_np(self):
        return [
            self.fc1.weight.detach().numpy().astype(np.float64),
            self.fc1.bias.detach().numpy().astype(np.float64),
            self.fc2.weight.detach().numpy().astype(np.float64),
            self.fc2.bias.detach().numpy().astype(np.float64),
            self.policy_head.weight.detach().numpy().astype(np.float64),
            self.policy_head.bias.detach().numpy().astype(np.float64),
        ]


def _rollout_worker(payload):
    """Play games with the current policy; return trajectories.

    payload: (seeds, policy_params, ref_params, beta)
    Each trajectory is a dict of lists: obs, act, logp, val, rew, done, kl.
    Reward: +1 food, -1 death, -3 + terminate on no-eat repeat state,
    -0.02/step after 80 dry steps, -beta*KL(current||ref) per step.
    """
    torch.set_num_threads(1)
    seeds, pol_params, ref_params, beta = payload
    pol = PolicyNet()
    pol.load_np(pol_params)
    pol.eval()
    ref = PolicyNet()
    ref.load_np(ref_params)
    ref.eval()
    trajs = []
    obs_buf = np.empty(IN_DIM, np.int64)
    for seed in seeds:
        st = new_game(seed)
        seen = {(tuple(st.snake), st.food, st.score)}
        obs_l, act_l, logp_l, val_l, rew_l, kl_l = [], [], [], [], [], []
        done = False
        died = False
        looped = False
        while st.steps < MAX_STEPS and not done:
            encode(st, obs_buf)
            x = torch.from_numpy(obs_buf.astype(np.float32) / 127.0).unsqueeze(0)
            with torch.no_grad():
                logits, value = pol(x)
                ref_logits, _ = ref(x)
            dist = torch.distributions.Categorical(logits=logits)
            ref_dist = torch.distributions.Categorical(logits=ref_logits)
            action = int(dist.sample().item())
            logp = float(dist.log_prob(torch.tensor(action)).item())
            kl = float(torch.distributions.kl.kl_divergence(dist, ref_dist).item())
            heading = facing_of(st)
            absolute = absolute_action(heading, action)
            prev_score = st.score
            died = apply(st, absolute)
            rew = 0.0
            if st.score > prev_score:
                rew += 1.0
            if died:
                rew -= 1.0
                done = True
            else:
                if st.dry_steps > DRY_PENALTY_START:
                    rew -= DRY_PENALTY
                token = (tuple(st.snake), st.food, st.score)
                if token in seen:
                    rew -= LOOP_PENALTY
                    looped = True
                    done = True
                else:
                    seen.add(token)
            rew -= beta * kl
            obs_l.append(obs_buf.copy())
            act_l.append(action)
            logp_l.append(logp)
            val_l.append(float(value.item()))
            rew_l.append(rew)
            kl_l.append(kl)
        trajs.append({
            "obs": np.asarray(obs_l, np.int64),
            "act": np.asarray(act_l, np.int64),
            "logp": np.asarray(logp_l, np.float64),
            "val": np.asarray(val_l, np.float64),
            "rew": np.asarray(rew_l, np.float64),
            "kl": np.asarray(kl_l, np.float64),
            "score": st.score,
            "steps": st.steps,
            "looped": looped,
            "died": died,
        })
    return trajs


def compute_gae(trajs, gamma=GAMMA, lam=LAM):
    """Per-episode GAE. All episodes terminate (V=0 at the end)."""
    all_obs, all_act, all_logp, all_ret, all_adv = [], [], [], [], []
    for t in trajs:
        rew = t["rew"]
        val = t["val"]
        n = len(rew)
        adv = np.zeros(n, np.float64)
        last_gae = 0.0
        for i in range(n - 1, -1, -1):
            next_val = val[i + 1] if i + 1 < n else 0.0
            delta = rew[i] + gamma * next_val - val[i]
            last_gae = delta + gamma * lam * last_gae
            adv[i] = last_gae
        ret = adv + val
        all_obs.append(t["obs"])
        all_act.append(t["act"])
        all_logp.append(t["logp"])
        all_ret.append(ret)
        all_adv.append(adv)
    return (np.concatenate(all_obs), np.concatenate(all_act),
            np.concatenate(all_logp), np.concatenate(all_ret),
            np.concatenate(all_adv))


def ppo_update(policy, opt, obs, act, old_logp, ret, adv, epochs=EPOCHS):
    """Minibatch PPO update. Returns (policy_loss, value_loss, entropy, kl)."""
    adv = (adv - adv.mean()) / (adv.std() + 1e-8)
    x = torch.from_numpy(obs.astype(np.float32) / 127.0)
    a = torch.from_numpy(act.astype(np.int64))
    old_lp = torch.from_numpy(old_logp.astype(np.float32))
    ret_t = torch.from_numpy(ret.astype(np.float32))
    adv_t = torch.from_numpy(adv.astype(np.float32))
    old_val = None
    n = len(obs)
    tot_pl = tot_vl = tot_ent = tot_kl = 0.0
    nb = 0
    for _ in range(epochs):
        perm = torch.randperm(n)
        for s in range(0, n, MINIBATCH):
            idx = perm[s:s + MINIBATCH]
            logits, value = policy(x[idx])
            dist = torch.distributions.Categorical(logits=logits)
            logp = dist.log_prob(a[idx])
            ratio = torch.exp(logp - old_lp[idx])
            surr1 = ratio * adv_t[idx]
            surr2 = torch.clamp(ratio, 1 - CLIP, 1 + CLIP) * adv_t[idx]
            pl = -torch.min(surr1, surr2).mean()
            vl = ((value - ret_t[idx]) ** 2).mean()
            ent = dist.entropy().mean()
            loss = pl + VF_COEF * vl - ENT_COEF * ent
            opt.zero_grad()
            loss.backward()
            torch.nn.utils.clip_grad_norm_(policy.parameters(), MAX_GRAD_NORM)
            opt.step()
            with torch.no_grad():
                kl = (old_lp[idx] - logp).mean().item()
            tot_pl += float(pl.item())
            tot_vl += float(vl.item())
            tot_ent += float(ent.item())
            tot_kl += kl
            nb += 1
    return tot_pl / nb, tot_vl / nb, tot_ent / nb, tot_kl / nb


def save_ppo_resume(path, rnd, params, best_params, best_s, best_stats,
                    loop_pool, curve, opt_state=None):
    np.savez(path,
             rnd=np.array([rnd]),
             params=np.array(params, dtype=object),
             best_params=np.array(best_params, dtype=object),
             best_s=np.array(best_s),
             best_stats=json.dumps(best_stats),
             loop_pool=np.array(loop_pool, dtype=object),
             curve=json.dumps(curve))


def main():
    import sys
    global TOTAL_ROUNDS, GAMES_PER_ROUND
    resume = "--resume" in sys.argv
    argv = [a for a in sys.argv if a != "--resume"]
    if len(argv) > 1:
        TOTAL_ROUNDS = int(argv[1])
    if len(argv) > 2:
        GAMES_PER_ROUND = int(argv[2])
    total_rounds = TOTAL_ROUNDS
    torch.set_num_threads(4)
    t0 = time.time()
    # --- load v5 float weights (reference policy + KL anchor) ---
    z = np.load(os.path.join(HERE, "resume.npz"), allow_pickle=True)
    ref_params = [np.asarray(p, np.float64) for p in z["best_params"]]
    best_s = [float(v) for v in z["best_s"]]
    loop_pool = [bytes(s) for s in z["loop_pool"]]
    log(f"loaded best_params (dev {json.loads(str(z['best_stats']))['mean_score']:.2f}), "
        f"loop_pool {len(loop_pool)}, best_s {best_s}")
    rng = np.random.default_rng(20261130)
    if resume:
        # --- resume from ppo_resume.npz (round N state) ---
        rz = np.load(RESUME_PATH, allow_pickle=True)
        start_round = int(rz["rnd"][0])
        init_params = [np.asarray(p, np.float64) for p in rz["params"]]
        best_params = [np.asarray(p, np.float64) for p in rz["best_params"]]
        best_s = [float(v) for v in rz["best_s"]]
        best_stats = json.loads(str(rz["best_stats"]))
        loop_pool = [bytes(s) for s in rz["loop_pool"]]
        curve = json.loads(str(rz["curve"]))
        log(f"v6 PPO RESUME from round {start_round} "
            f"(best dev {best_stats['mean_score']:.2f} cap {best_stats['cap_rate']:.3f}), "
            f"rounds={TOTAL_ROUNDS} games/round={GAMES_PER_ROUND}")
    else:
        start_round = 0
        log(f"v6 PPO start (from v5 DAgger-18 float weights, dry_steps//2) "
            f"rounds={TOTAL_ROUNDS} games/round={GAMES_PER_ROUND}")
        init_params = ref_params
    policy = PolicyNet()
    policy.load_np(init_params)
    ref = PolicyNet()
    ref.load_np(ref_params)
    for p in ref.parameters():
        p.requires_grad = False
    opt = torch.optim.Adam(policy.parameters(), lr=LR0, weight_decay=1e-4)
    # LR is set explicitly each round (cosine over total_rounds); no scheduler.
    if not resume:
        # --- initial dev eval (quantized DAgger-18) ---
        log("calibrating int8 scales from a rollout batch...")
        seeds0 = [stream_seed(TRAIN_TAG, 700000 + i) for i in range(16)]
        w0 = [np.asarray(p, np.float64) for p in ref_params]
        with ProcessPoolExecutor(max_workers=4) as ex:
            trajs0 = list(ex.map(_rollout_worker,
                                 [(seeds0[i::4], w0, w0, KL_BETA) for i in range(4)],
                                 chunksize=1))
        trajs0 = [t for part in trajs0 for t in part]
        X0 = np.concatenate([t["obs"] for t in trajs0]) if trajs0 else np.zeros((1, IN_DIM), np.int64)
        s_outs = calibrate([np.asarray(p, np.float64) for p in ref_params], X0, rng)
        wdict0 = export_dict([np.asarray(p, np.float64) for p in ref_params], s_outs, RNG_SEED)
        best_stats = dev_eval(wdict0, n=200)
        best_params = [np.asarray(p, np.float64).copy() for p in ref_params]
        best_s = list(s_outs)
        log(f"round 0 (DAgger-18, int8): dev {best_stats['mean_score']:.2f} "
            f"cap {best_stats['cap_rate']:.3f}")
        curve = [{"round": 0, "dev_score": best_stats["mean_score"],
                  "dev_cap": best_stats["cap_rate"]}]
    # --- PPO rounds ---
    rnd = start_round
    for rnd in range(start_round + 1, total_rounds + 1):
        # sample seeds: 90% train stream, 10% loop pool
        n_pool = max(1, int(GAMES_PER_ROUND * POOL_FRAC))
        n_train = GAMES_PER_ROUND - n_pool
        base = 800000 + rnd * 1000
        seeds = [stream_seed(TRAIN_TAG, base + i) for i in range(n_train)]
        pool_seeds = [loop_pool[i % len(loop_pool)] for i in range(n_pool)] if loop_pool else []
        all_seeds = seeds + pool_seeds
        rng.shuffle(all_seeds)
        pol_np = policy.policy_np()
        chunks = [all_seeds[i::4] for i in range(4)]
        with ProcessPoolExecutor(max_workers=4) as ex:
            parts = list(ex.map(_rollout_worker,
                                [(c, pol_np, ref_params, KL_BETA) for c in chunks],
                                chunksize=1))
        trajs = [t for part in parts for t in part]
        scores = [t["score"] for t in trajs]
        steps = [t["steps"] for t in trajs]
        mean_rew = float(np.mean([t["rew"].sum() for t in trajs]))
        mean_kl = float(np.mean([t["kl"].mean() for t in trajs if len(t["kl"])]))
        obs, act, old_logp, ret, adv = compute_gae(trajs)
        # LR for this round (cosine annealing via scheduler, stepped per round)
        for g in opt.param_groups:
            g["lr"] = LR0 * 0.5 * (1 + math.cos(math.pi * (rnd - 1) / total_rounds))
        pl, vl, ent, kl = ppo_update(policy, opt, obs, act, old_logp, ret, adv)
        log(f"round {rnd}: games {len(trajs)} score {np.mean(scores):.2f} "
            f"med {np.median(scores):.0f} steps {np.mean(steps):.0f} "
            f"rew {mean_rew:.2f} kl {mean_kl:.4f} | ppo loss {pl:.3f} "
            f"vl {vl:.2f} ent {ent:.3f} upd_kl {kl:.4f} "
            f"lr {opt.param_groups[0]['lr']:.2e} ({time.time()-t0:.0f}s)")
        # dev eval every 5 rounds (real int8)
        if rnd % EVAL_EVERY == 0 or rnd == total_rounds:
            cur = policy.policy_np()
            Xc = obs[::max(1, len(obs) // 8192)][:8192]
            s_outs = calibrate(cur, Xc, rng)
            wdict = export_dict(cur, s_outs, RNG_SEED)
            stats = dev_eval(wdict, n=200)
            curve.append({"round": rnd, "dev_score": stats["mean_score"],
                          "dev_cap": stats["cap_rate"],
                          "train_score": float(np.mean(scores))})
            if better(best_stats, stats):
                best_stats = stats
                best_params = [np.asarray(p, np.float64).copy() for p in cur]
                best_s = list(s_outs)
                save_checkpoint(wdict, f"ppo-{rnd}")
                log(f"  NEW BEST round {rnd}: dev {stats['mean_score']:.2f} "
                    f"cap {stats['cap_rate']:.3f}")
        # save resume checkpoint every round (a restart loses at most 1 round)
        save_ppo_resume(RESUME_PATH, rnd, policy.policy_np(), best_params,
                        best_s, best_stats, loop_pool, curve)
    # --- export best ---
    log(f"PPO done in {time.time()-t0:.0f}s, best dev {best_stats['mean_score']:.2f} "
        f"cap {best_stats['cap_rate']:.3f}")
    wdict = export_dict(best_params, best_s, RNG_SEED)
    blob = save_weights(wdict)
    log(f"exported best int8 weights: {len(blob)} bytes -> weights/weights-int8.bin")
    with open(os.path.join(HERE, "reports", "ppo-curve.json"), "w", encoding="utf-8") as f:
        json.dump(curve, f, indent=1)
    save_ppo_resume(RESUME_PATH, rnd, policy.policy_np(), best_params,
                    best_s, best_stats, loop_pool, curve)


if __name__ == "__main__":
    main()
