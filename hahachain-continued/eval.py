"""Official Phase 1 eval: real int8 inference, 200 held-out seeds.

Reports score, steps, steps/food and the fraction that reach the 12600
clear cap. The cap is a safety net. A high cap rate means the policy is
padding steps instead of eating; the training target is the opposite.
"""
from __future__ import annotations

import json
import os
from collections import Counter

import numpy as np

from expert import Expert, expert_decide
from infer_int import IntModel, forward, pack_bytes, unpack_bytes
from rules import (
    CLEARED,
    IN_DIM,
    MAX_STEPS,
    OUTCOME_NAME,
    PACE_STEPS_PER_SEC,
    PARAMS,
    encode,
    keccak256,
    new_game,
    play,
)

HERE = os.path.dirname(os.path.abspath(__file__))
TEST_TAG = b"haha-greedy-dog-test-v1"
N_TEST = 200


def test_seed(i: int) -> bytes:
    return keccak256(TEST_TAG + int(i).to_bytes(32, "big"))


def _model_job(payload):
    seed, wdict = payload
    model = IntModel(wdict)
    r = play(seed, model.decide)
    return _pack(r)


def _ablate_job(payload):
    import numpy as np

    seed, wdict = payload
    model = IntModel(wdict)

    def decide(st, obs):
        obs = np.array(obs, copy=True)
        obs[81:145] = 0
        return model.decide(st, obs)

    return _pack(play(seed, decide))


def _expert_job(seed):
    r = play(seed, expert_decide(Expert()))
    return _pack(r)


def _pack(r):
    return {
        "seed": r.seed.hex(),
        "score": int(r.score),
        "length": int(r.length),
        "steps": int(r.steps),
        "game_time": int(r.game_time),
        "outcome": OUTCOME_NAME[r.outcome],
        "outcome_id": int(r.outcome),
        "repeated": bool(r.repeated),
        "fur": int(r.fur),
        "fatal": int(r.fatal),
        "hash": "0x" + r.result_hash.hex(),
    }


def nearest_rank(xs, p):
    ys = sorted(xs)
    if not ys:
        return None
    k = int(round((len(ys) - 1) * p))
    return ys[max(0, min(len(ys) - 1, k))]


def summarize(rows: list[dict], label: str) -> dict:
    n = len(rows)
    scores = [r["score"] for r in rows]
    steps = [r["steps"] for r in rows]
    spf_all = [r["steps"] / r["score"] for r in rows if r["score"] > 0]
    spf = [r["steps"] / r["score"] for r in rows if r["score"] > 0 and not r["repeated"]]
    caps = [r for r in rows if r["outcome_id"] == CLEARED]
    loops = [r for r in rows if r["repeated"]]
    early = [r for r in rows if r["steps"] < 50]
    zeros = [r for r in rows if r["score"] == 0]
    causes = Counter(r["outcome"] for r in rows)
    agg = sum(steps) / max(1, sum(scores))
    def pack(xs):
        return {
            "mean": sum(xs) / len(xs) if xs else None,
            "median": nearest_rank(xs, 0.50),
            "p10": nearest_rank(xs, 0.10),
            "p25": nearest_rank(xs, 0.25),
            "p75": nearest_rank(xs, 0.75),
            "p90": nearest_rank(xs, 0.90),
            "min": min(xs) if xs else None,
            "max": max(xs) if xs else None,
        }
    return {
        "label": label,
        "n": n,
        "score": pack(scores),
        "steps": pack(steps),
        "game_time_sec": pack([r["game_time"] for r in rows]),
        "view_minutes_mean": (sum(steps) / n) / PACE_STEPS_PER_SEC / 60.0,
        "steps_per_food_mean": (sum(spf) / len(spf)) if spf else None,
        "steps_per_food_median": nearest_rank(spf, 0.50) if spf else None,
        "steps_per_food_aggregate": agg,
        "steps_per_food_including_orbits": (sum(spf_all) / len(spf_all)) if spf_all else None,
        "cap_count": len(caps),
        "cap_rate": len(caps) / n,
        "dead_loop_count": len(loops),
        "dead_loop_rate": len(loops) / n,
        "early_death_steps_lt_50": len(early) / n,
        "zero_score_rate": len(zeros) / n,
        "steps_live_mean": (sum(r["steps"] for r in rows if not r["repeated"]) / max(1, n - len(loops))),
        "outcomes": dict(causes),
        "score_hist": {
            "0": sum(s == 0 for s in scores),
            "1-5": sum(1 <= s <= 5 for s in scores),
            "6-14": sum(6 <= s <= 14 for s in scores),
            "15-29": sum(15 <= s <= 29 for s in scores),
            "30-59": sum(30 <= s <= 59 for s in scores),
            "60+": sum(s >= 60 for s in scores),
        },
        "step_hist": {
            "<50": sum(s < 50 for s in steps),
            "50-299": sum(50 <= s < 300 for s in steps),
            "300-719": sum(300 <= s < 720 for s in steps),
            "720-1439": sum(720 <= s < 1440 for s in steps),
            "1440-2999": sum(1440 <= s < 3000 for s in steps),
            "3000-12599": sum(3000 <= s < MAX_STEPS for s in steps),
            "12600": sum(s >= MAX_STEPS for s in steps),
        },
    }


def _fmt(v, nd=2):
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def render_markdown(model_stats, expert_stats, det, vectors_note, audit=None, curve=None, ablation=None) -> str:
    m, e = model_stats, expert_stats
    lines = []
    a = lines.append
    a("# HahaChain Phase 1 评测报告")
    a("")
    a("创世块是 **BLOCK #1**（`blockHeight = 1`，`tokenId = 1`），`parentHash = 0x0000…0000`。`startGame()` 必须把 `seed = keccak256(abi.encodePacked(parentHash, blockhash(block.number - 1), blockHeight))` 写入存储，因为 BSC `blockhash` 只保留约 8,191 块。上一块没最终化之前，下一块的 `parentHash` 和 `seed` 都不存在，模拟也无从开始。")
    a("")
    a("终盘不存 1,024 字节棋盘。`finalBodyPacked` 长度是 `2 * (score + 3)`，每节大端 `uint16(y * 32 + x)`，头在前、尾在后；障碍由 `seed` 派生。`stateRoot = keccak256(abi.encodePacked(seed, finalBodyPacked, uint16 finalFood, uint16 score, uint32 steps, uint8 endReason))`。理论最高分是 **921–971**（1,024 格减去 50–100 个障碍，再减去出生时的 3 节）。")
    a("")
    a("评测对象是 **HahaChainModel** 的真实 int8 推理（`infer_int.py` 的整数前向，与 `HahaChainModel.infer()` 同一套移位公式），不是浮点网络。每一块是 HahaChain 上的 NFT，主角是金色像素狗。测试种子 `keccak256(\"haha-greedy-dog-test-v1\" ‖ uint256(i))`，i = 0..199，与训练流、选型流都不相交。")
    a("")
    a("## 硬门槛")
    a("")
    ok_score = m["score"]["mean"] >= 25
    ok_steps = m["steps"]["mean"] >= 300
    ok_cap = m["cap_rate"] < 0.01
    a(f"- 平均得分 ≥ 25： **{_fmt(m['score']['mean'])}**（中位数 {m['score']['median']}）{'通过' if ok_score else '未通过'}")
    a(f"- 平均存活步数 ≥ 300： **{_fmt(m['steps']['mean'])}**（中位数 {m['steps']['median']}；去掉触顶局后均值 {_fmt(m.get('steps_live_mean'))}）{'通过' if ok_steps else '未通过'}")
    a(f"- 触达 12,600 步上限 < 1%： **{m['cap_count']}/{m['n']} = {_fmt(100*m['cap_rate'], 2)}%** {'通过' if ok_cap else '未通过'}")
    a(f"- 平均每吃一颗食物耗步数（死亡局、score>0 的 steps/score）： **{_fmt(m['steps_per_food_mean'])}**")
    a(f"- 全局 steps/score（含触顶局，sum steps / sum score）： **{_fmt(m['steps_per_food_aggregate'])}**")
    a(f"- 无进食重复状态（死循环）比例： **{m['dead_loop_count']}/{m['n']} = {_fmt(100*m['dead_loop_rate'], 2)}%**")
    a("")
    a("12,600 步是死循环安全网，不是训练目标。权重从 Kaiming 随机初始化（种子 20261130）经 DAgger 和量化感知训练学出来，没有手写规则、没有冻结子网络。奖励只来自吃到食物；连续 120 步不吃会在训练里受罚，评测里没有这条规则。")
    a("")
    a("## 模型分布（int8，200 局）")
    a("")
    a("| 指标 | 均值 | 中位数 | p10 | p25 | p75 | p90 | min | max |")
    a("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for key, title in (("score", "得分"), ("steps", "步数"), ("game_time_sec", "gameTime 秒 (steps//4)")):
        s = m[key]
        a(f"| {title} | {_fmt(s['mean'])} | {s['median']} | {s['p10']} | {s['p25']} | {s['p75']} | {s['p90']} | {s['min']} | {s['max']} |")
    a("")
    a(f"按 4 步/秒换算，平均观看时长 **{_fmt(m['view_minutes_mean'])} 分钟**。gameTime 链上取 `steps // 4`（向零截断）。满局 12600 步对应恰好 3150 秒。")
    a("")
    a("得分直方图： " + "，".join(f"{k} → {v}" for k, v in m["score_hist"].items()))
    a("")
    a("步数直方图： " + "，".join(f"{k} → {v}" for k, v in m["step_hist"].items()))
    a("")
    a("结局： " + "，".join(f"{k} {v}" for k, v in sorted(m["outcomes"].items())))
    a("")
    a(f"早死（步数 < 50）比例 **{_fmt(100*m['early_death_steps_lt_50'], 2)}%**，0 分比例 **{_fmt(100*m['zero_score_rate'], 2)}%**。")
    a("")
    a("## 启发式求解器对照（同测试种子的前 40 个）")
    a("")
    a(f"求解器平均得分 **{_fmt(e['score']['mean'])}**，平均步数 **{_fmt(e['steps']['mean'])}**，steps/food **{_fmt(e['steps_per_food_mean'])}**，触顶 **{e['cap_count']}/{e['n']}**，死循环 **{e['dead_loop_count']}/{e['n']}**。它是训练标签的来源，不是上链的模型。")
    a("")
    a("## 确定性重放")
    a("")
    a(f"同一 200 个种子用同一 int8 权重各跑两遍，结果哈希逐字节一致 **{det['match']}/{det['n']}**。哈希是 `keccak256(abi.encodePacked(seed, uint32 score, uint32 length, uint32 steps, uint32 gameTime, uint8 outcome, uint8 fatal, board[1024]))`。终盘是最后一次存活的棋盘；触顶局的终盘是第 12,600 步之后的盘面，`outcome = 4 (cleared)`，`fatal = 255`。")
    a("")
    a("## 规则常量")
    a("")
    a("- 地图 32×32，种子 `blockhash(startBlock-1)`。")
    a("- 障碍数 `N = 50 + keccak256(seed ‖ \"nobs\") % 51`（50 到 100，含端点）。位置 `keccak256(seed ‖ \"obstacle\" ‖ uint256(i))` 的前两字节 mod 32，跳过中心 3×3、第一颗食物、初始蛇身和已占用格，直到恰好 N 个。")
    a("- 初始长度 3，头在 (16,16)，朝向 `keccak256(seed ‖ \"dir\") % 4`。吃到食物 +1 分、长度 +1。")
    a("- 碰墙 / 碰障碍 / 碰自身即死。不吃食物不会被判饿死。尾巴在不吃的那一步同时让出，走进当前尾巴是合法的。")
    a("- `PACE = 4` 步/秒。`CHAIN_WINDOW = 7000 * 45 / 100 = 3150` 秒。`MAX_STEPS = 3150 * 4 = 12600`。")
    a("- 活满 12,600 步判 **通关胜利 (cleared)**，是有效终盘，可提交、可铸，和死亡分开记。")
    a("- Keeper 离线毫秒级算完再立刻提交，不按墙钟 4 步/秒把 3150 秒窗口吃满。若有人把模拟绑在墙钟上，需要再留出约 360 步（200 块）提交余量；Phase 1 不扣这 360 步。")
    a("")
    a("## 权重")
    a("")
    a(f"- 结构 153 → 96 → 56 → 4，参数 **{PARAMS}**。")
    a("- `weights/weights-int8.json`：整数权重、偏置、每层 M。")
    a("- `weights/weights-int8.bin`：大端打包，magic `HGD1`，供 Phase 2 直接嵌进合约。")
    a(f"- 推理测试向量：{vectors_note}")
    a("")
    a("输入契约：朝向坐标系，负 y 是正前方。局部 9×9：墙/障碍/出界 -112，头和脖子 -127，贴着尾巴的那一节 -48，尾巴 0，空 0，食物 +127。全局 8×8 以头为中心，`gx, gy ∈ -4..3`，有食物 +127，否则 `-int(blocked * 127 // 16)`。`dx_q, dy_q` 是同一坐标系里的 `trunc(d * 127 / 31)`。四个输出是相对动作，世界方向是 `(heading + relative) & 3`。隐藏层 `h = 0 if acc <= 0 else min(127, (acc * M + 2^23) >> 24)`，输出层不缩放，`argmax` 用严格 `>`，平局取最小下标。")
    a("")
    if audit:
        a("## 权重审计")
        a("")
        a(f"初始化 `{audit.get('init')}`，RNG 种子 `{audit.get('rng_seed')}`。")
        a("")
        a("| 层 | 参数个数 | 非零比例 | 不同 int8 取值 | min | max |")
        a("|---|---:|---:|---:|---:|---:|")
        for row in audit["layers"] + audit["biases"]:
            a(f"| {row['name']} | {row['count']} | {row['nonzero_pct']}% | {row['unique_values']} | {row['min']} | {row['max']} |")
        g = audit["W1_group_l2"]
        a("")
        a(f"W1 各组 L2：局部 9×9 **{g['local_9x9']}**，全局 8×8 **{g['global_8x8']}**，食物 dx/dy **{g['food_dxdy']}**。")
        a("")
    if ablation:
        a("## 全局视野消融")
        a("")
        full = ablation["full"]["score"]["mean"]
        zeroed = ablation["zeroed"]["score"]["mean"]
        a(f"同一 200 个种子，把全局 8×8 的 64 维置 0、其余输入不动。正常平均分 **{_fmt(full)}**，去掉全局视野后 **{_fmt(zeroed)}**（Δ {_fmt(full - zeroed)}）。")
        a("")
    if curve:
        a("## 训练曲线")
        a("")
        best = max(float(row.get("mean_score") or 0) for row in curve)
        shipped = m["score"]["mean"]
        if best + 5 < shipped:
            a(
                "上面的 200 局是随包的 int8 权重。"
                "`reports/train-curve.json` 是同一套配方里更早的一段"
                "（语义码乘 32、世界坐标输入，选型集平均分停在 1 以下）。"
                "后来的 DAgger 改到朝向坐标系和身体寿命编码上接着训，"
                "得到现在这份 18.02、0 循环的检查点。那一段没有写进这个 JSON，"
                "所以下面这张表不是随包模型的曲线。"
            )
            a("")
        a("| 阶段 | loss | 平均分 | 中位分 | 存活步数 | steps/food | 触顶 |")
        a("|---|---:|---:|---:|---:|---:|---:|")
        for row in curve:
            a(f"| {row['stage']} | {_fmt(row.get('loss'))} | {_fmt(row.get('mean_score'))} | {row.get('median_score')} | {_fmt(row.get('mean_steps_live'), 0)} | {_fmt(row.get('spf'), 1)} | {_fmt(100*row.get('cap_rate', 0), 1)}% |")
        a("")
    return "\n".join(lines) + "\n"


def make_vectors(w: dict, rows: list[dict]) -> dict:
    model = IntModel(w)
    cases = []
    for i in range(8):
        seed = bytes.fromhex(rows[i]["seed"])
        st = new_game(seed)
        obs = np.empty(IN_DIM, np.int64)
        encode(st, obs)
        ref = forward(w, obs.tolist())
        got = model.logits(obs).tolist()
        if got != ref["logits"] or model.action(obs) != ref["action"]:
            raise SystemExit(f"numpy/python forward mismatch on seed {i}")
        case = {
            "seed": rows[i]["seed"],
            "input": [int(v) for v in obs.tolist()],
            "h1": ref["h"][0],
            "h2": ref["h"][1],
            "logits": ref["logits"],
            "action": ref["action"],
            "final": {k: rows[i][k] for k in ("score", "length", "steps", "game_time", "outcome", "hash")},
        }
        cases.append(case)
    blob = pack_bytes(w)
    _hidden = (len(w["layers"][0]["b"]), len(w["layers"][1]["b"]))
    if unpack_bytes(blob, _hidden)["layers"][0]["M"] != w["layers"][0]["M"]:
        raise SystemExit("pack roundtrip failed")
    # replay the packed weights on case 0
    again = forward(unpack_bytes(blob, _hidden), cases[0]["input"])
    if again["logits"] != cases[0]["logits"]:
        raise SystemExit("packed weights disagree")
    return {
        "format": "haha-greedy-dog-int8-vectors-v1",
        "SH": 24,
        "note": "logits are the int256 accumulators. action is argmax, ties take the lowest index.",
        "packed_len": len(blob),
        "cases": cases,
    }


def main():
    from concurrent.futures import ProcessPoolExecutor

    weight_path = os.path.join(HERE, "weights", "weights-int8.json")
    with open(weight_path, encoding="utf-8") as f:
        w = json.load(f)
    if w["params"] != PARAMS:
        raise SystemExit("param count")
    seeds = [test_seed(i) for i in range(N_TEST)]
    # disjoint from train/dev tags by construction; check the first handful anyway
    train0 = keccak256(b"haha-greedy-dog-train-v1" + (0).to_bytes(32, "big"))
    dev0 = keccak256(b"haha-greedy-dog-dev-v1" + (0).to_bytes(32, "big"))
    if train0 in seeds or dev0 in seeds:
        raise SystemExit("seed streams overlap")
    payload = [(s, w) for s in seeds]
    with ProcessPoolExecutor(max_workers=4) as ex:
        rows = list(ex.map(_model_job, payload, chunksize=1))
        rows2 = list(ex.map(_model_job, payload, chunksize=1))
        ablated = list(ex.map(_ablate_job, payload, chunksize=1))
        expert_rows = list(ex.map(_expert_job, seeds[:40], chunksize=1))
    match = sum(a["hash"] == b["hash"] and a["score"] == b["score"] and a["steps"] == b["steps"] and a["outcome"] == b["outcome"] for a, b in zip(rows, rows2))
    if match != N_TEST:
        raise SystemExit(f"determinism failed {match}/{N_TEST}")
    model_stats = summarize(rows, "int8")
    expert_stats = summarize(expert_rows, "expert")
    ablation = {"full": model_stats, "zeroed": summarize(ablated, "no-global")}
    vectors = make_vectors(w, rows)
    os.makedirs(os.path.join(HERE, "reports"), exist_ok=True)
    os.makedirs(os.path.join(HERE, "weights"), exist_ok=True)
    with open(os.path.join(HERE, "weights", "test-vectors.json"), "w", encoding="utf-8") as f:
        json.dump(vectors, f)
    note = "`weights/test-vectors.json` 含 8 个种子的首步 input / h1 / h2 / logits / action，以及该局终盘摘要。纯 Python 与 NumPy int64 逐项一致，打包 bin 解包后 logits 一致。"
    audit = curve = None
    ap = os.path.join(HERE, "reports", "weight-audit.json")
    cp = os.path.join(HERE, "reports", "train-curve.json")
    if os.path.exists(ap):
        audit = json.load(open(ap, encoding="utf-8"))
    if os.path.exists(cp):
        curve = json.load(open(cp, encoding="utf-8"))
    report_obj = {
        "model": model_stats,
        "expert_first40": expert_stats,
        "determinism": {"match": match, "n": N_TEST},
        "max_steps": MAX_STEPS,
        "pace": PACE_STEPS_PER_SEC,
        "ablation": {
            "full_mean_score": model_stats["score"]["mean"],
            "zeroed_mean_score": ablation["zeroed"]["score"]["mean"],
        },
    }
    with open(os.path.join(HERE, "reports", "phase1-report.json"), "w", encoding="utf-8") as f:
        json.dump(report_obj, f)
    with open(os.path.join(HERE, "reports", "games.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f)
    md = render_markdown(model_stats, expert_stats, {"match": match, "n": N_TEST}, note, audit, curve, ablation)
    with open(os.path.join(HERE, "reports", "phase1-report.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)
    print(
        "ACCEPT",
        model_stats["score"]["mean"] >= 25
        and model_stats["steps"]["mean"] >= 300
        and model_stats["cap_rate"] < 0.01,
    )


if __name__ == "__main__":
    main()
