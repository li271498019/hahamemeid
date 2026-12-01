import numpy as np, time, sys
import rules
from rules import IN_DIM, PARAMS, apply, clone, encode, keccak256, new_game, idx_of, G_OBSTACLE, G_EMPTY, MAP

# 1. flood-fill discrimination: build a pocket
st = new_game(keccak256(b"smoke" + (0).to_bytes(32, "big")))
# clear all obstacles
for i in range(1024):
    if st.grid[i] == G_OBSTACLE:
        st.grid[i] = G_EMPTY
        st.obst[i] = 0
# head at (16,16), heading? put a wall of obstacles around three sides leaving one exit
# enclose a 3x3 pocket around head: block all but one direction
hx, hy = 16, 16
# block cells so that only moving up is open: wall off left/right/down neighbors' escape
for (x, y) in [(15,16),(17,16),(16,17)]:
    st.grid[idx_of(x,y)] = G_OBSTACLE
    st.obst[idx_of(x,y)] = 1
# also block the cells beyond so the pocket is small: ring at distance 2 except up
for (x, y) in [(14,16),(18,16),(15,17),(17,17),(16,18),(15,15),(17,15)]:
    st.grid[idx_of(x,y)] = G_OBSTACLE
    st.obst[idx_of(x,y)] = 1
obs = np.empty(IN_DIM, np.int64)
encode(st, obs)
print("pocket flood L/S/R/tail:", obs[147:151].tolist(), "(expect small for blocked dirs, up open)")
# open board for comparison
st2 = new_game(keccak256(b"smoke" + (1).to_bytes(32, "big")))
for i in range(1024):
    if st2.grid[i] == G_OBSTACLE:
        st2.grid[i] = G_EMPTY
        st2.obst[i] = 0
obs2 = np.empty(IN_DIM, np.int64)
encode(st2, obs2)
print("open flood L/S/R/tail:", obs2[147:151].tolist(), "(expect all 127)")

# 2. mirror: left/right swap
obs_m = np.empty(IN_DIM, np.int64)
encode(st, obs_m, mirror=True)
print("mirror pocket L/S/R:", obs_m[147:150].tolist(), "(L/R should swap vs non-mirror)")

# 3. export a fresh 153-dim model, check sizes
import train
rng = np.random.default_rng(20261130)
params = train.init_params(rng)
print("W1 shape:", params[0].shape, "params total:", sum(p.size for p in params))
X = np.zeros((4, IN_DIM), dtype=np.int64)
s_outs = train.calibrate(params, np.random.randint(-127, 128, size=(64, IN_DIM)).astype(np.int64), rng)
wdict = train.export_dict(params, s_outs, 20261130)
print("export arch:", wdict["architecture"], "params:", wdict["params"])
blob = train.save_weights(wdict)
print("packed bin bytes:", len(blob), "| contract est:", len(blob) + 3072, "| headroom:", 24576 - (len(blob) + 3072))

# 4. tiny dev_eval (n=2) on the random weights to verify eval path
t0 = time.time()
stats = train.dev_eval(wdict, 2)
print("dev_eval n=2 ok in %.1fs:" % (time.time() - t0), {k: stats[k] for k in ("mean_score", "cap_rate")})
print("SMOKE OK")
