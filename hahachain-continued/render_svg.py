"""Gold sprite sheet and three chained HahaChain NFT cards, blocks 1–3."""
from __future__ import annotations

import json
import os
import re
import subprocess
import urllib.request

from art import card_svg, sheet_svg
from chain import build_block
from infer_int import IntModel, load
from rules import play

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "previews")
ART = "/opt/cursor/artifacts"
# A real BSC window behind the tip, so every anchor hash exists.
L1_START0 = 136519725
GAP = 40  # blocks between game starts; submission is inside this gap


def raster(svg: str, name: str) -> str:
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(ART, exist_ok=True)
    with open(os.path.join(OUT, name + ".svg"), "w", encoding="utf-8") as f:
        f.write(svg)
    html = os.path.join(OUT, name + ".html")
    with open(html, "w", encoding="utf-8") as f:
        f.write("<!doctype html><meta charset=utf-8><style>html,body{margin:0;background:#000}</style>" + svg)
    m = re.search(r'width="(\d+)" height="(\d+)"', svg)
    w, h = int(m.group(1)), int(m.group(2))
    shot = os.path.join(ART, name + ".png")
    subprocess.run(
        [
            "timeout", "--signal=KILL", "20",
            "google-chrome", "--headless=new", "--disable-gpu", "--hide-scrollbars",
            "--no-sandbox", "--disable-dev-shm-usage", "--virtual-time-budget=4000",
            "--force-device-scale-factor=1", f"--window-size={w},{h}",
            f"--screenshot={shot}", "file://" + html,
        ],
        check=False,
    )
    if os.path.exists(shot):
        subprocess.run(["cp", shot, os.path.join(OUT, name + ".png")], check=True)
    return shot


def bsc_hash(number: int) -> bytes:
    url = "https://bsc-dataseed.binance.org/"
    body = json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "eth_getBlockByNumber",
        "params": [hex(number), False],
    }).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        blk = json.load(resp)["result"]
    return bytes.fromhex(blk["hash"][2:])


def main():
    weights = os.path.join(HERE, "weights", "weights-int8.bin")
    model_bytes = open(weights, "rb").read()
    model = IntModel(load(os.path.join(HERE, "weights", "weights-int8.json")))
    raster(sheet_svg(), "hgd-sprite-sheet")
    parent = bytes(32)
    blocks = []
    for height in (1, 2, 3):
        start = L1_START0 + (height - 1) * GAP
        end = start + 24
        anchor = bsc_hash(start - 1)
        from chain import game_seed
        seed = game_seed(parent, anchor, height)
        result = play(seed, model.decide)
        blk = build_block(height, parent, anchor, start, end, model_bytes, result)
        blocks.append(blk)
        parent = blk["block_hash"]
        print(
            f"block {height} score {result.score} steps {result.steps} "
            f"hash {blk['block_hash'].hex()[:16]}"
        )
    if blocks[0]["parent"] != bytes(32):
        raise SystemExit("genesis parent must be zero")
    for i in range(1, 3):
        if blocks[i]["parent"] != blocks[i - 1]["block_hash"]:
            raise SystemExit("chain link broken")
    for blk in blocks:
        raster(card_svg(blk), f"hgd-block-{blk['height']}")
    meta = []
    for blk in blocks:
        meta.append({
            "height": blk["height"],
            "parent": "0x" + blk["parent"].hex(),
            "block_hash": "0x" + blk["block_hash"].hex(),
            "state_root": "0x" + blk["state_root"].hex(),
            "model_hash": "0x" + blk["model_hash"].hex(),
            "seed": "0x" + blk["seed"].hex(),
            "l1_anchor": "0x" + blk["l1_anchor"].hex(),
            "start_l1": blk["start_l1"],
            "end_l1": blk["end_l1"],
            "score": blk["result"].score,
            "steps": blk["result"].steps,
            "outcome": blk["result"].outcome,
        })
    with open(os.path.join(OUT, "chain.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    print("linked", meta[1]["parent"] == meta[0]["block_hash"], meta[2]["parent"] == meta[1]["block_hash"])


if __name__ == "__main__":
    main()
