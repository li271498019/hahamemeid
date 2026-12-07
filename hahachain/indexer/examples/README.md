# 样例输出

`sample-output.json`：页面要消费的索引数据形状（`api.py` 四个接口的
返回形状：`/v1/chain/blocks/1`、`/v1/chain/window`、
`/v1/chain/blocks/1/shares`、`/v1/vault`），同样由 `tests/fixtures.py`
的 lifecycle 场景（26 条合成日志）解码推导而来。顶部 `_meta` 注明
来源与注意事项：**样例数据，不是真实链上数据**；winner/share 的
handle 是 fixture 标签（alice/bob/carol），真实 handle 走 `handleOf`
解析；`gasUsed` / `effectiveGasPrice` 在样例里为 null（来自收据，
fixture 不带收据），同步后 API 给数字。

`sample-decoded-events.json`：用 `decoders.decode_log` 对 `tests/fixtures.py`
的 lifecycle 场景（26 条合成日志）逐条解码的结果，覆盖全部 12 种事件
（`WindowOpened`、`ShareSubmitted`、`GameProven`、`BlockSealed`、
`TargetRetargeted`、HAT `Transfer`、`Swapped`、`BatchSwapped`、
`DrawCommitted`、`PrizeAwarded`、`DrawSettled`、HAHA `Transfer`）。

生成方法（可复现）：

```bash
PYTHONPATH=. python3 /dev/stdin <<'EOF'
import sys, json
sys.path.insert(0, '.'); sys.path.insert(0, 'tests')
import fixtures
from decoders import decode_log
def js(v):
    if isinstance(v, (bytes, bytearray)):
        return '0x' + v.hex()
    raise TypeError(repr(v))
logs = fixtures.lifecycle_logs()
out = [decode_log(log, chain=fixtures.CHAIN.lower(),
                  vault=fixtures.VAULT.lower(),
                  haha=fixtures.HAHA.lower()) for log, _bt in logs]
json.dump(out, open('examples/sample-decoded-events.json', 'w'),
          indent=2, default=js, ensure_ascii=False)
EOF
```

说明：

- fixture 地址（`0x1111…` 合约、`0xaaaa…` alice 等）与哈希全是合成值，
  只为演示解码形状；不是真实链上数据，不含任何密钥。
- `sample-output.json` 还展示 `game.finalBodyPacked` /
  `game.actionsPacked`（来自 `fixtures.py`：`BODY_1` =
  `bytes(range(90))`，2*45 字节，对应 score 42；
  `ACTIONS_1_PACKED` 为 1001 个世界方向按 2 位大端打包，251 字节，
  与 `GameProven` 事件所带字节完全一致）、窗口的
  `effectiveTarget` / `extension` / `windowEnded` / `awaitingSeal` /
  `shareCount`（读时懒延期，§6.3；`awaitingSeal` 按有效 end 判断，
  #198），以及区块的 `proven` / `provenBlock` / `provenTime` +
  封块快照 `seed` / `sealShareTarget` / `sealExtensions` 与
  `windowStart` / `windowEnd` / `windowExtension` /
  `windowShareCount`（+ 封块时 effective 值）。
- 事件签名已按 D 已落地的合约核对：私密库 main `aca0d89`
  （#198 封块/证明拆分）的 `hahachain/contracts/src/HahaChain.sol` 与
  `hahachain/contracts/src/HahaChainVault.sol`，12 个签名与
  `abis.py` 逐字一致（2026-12-06 核对）。`BlockSealed` 不再带
  tags/score、`GameProven` 带 tags/firstTags、`WindowExtended`
  多了 `extensions`；样例日志顺序为先封块、后证明，HAT 铸造
  Transfer 在 prove 交易里。
- 真实链上数据须等 M2 部署后跑 `syncer.py`；本样例只证明解码器
  能正确处理每种事件的形状。
