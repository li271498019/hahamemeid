D，HM-20 第二轮：L（t208u，12-05）决定「出块和证明拆开」。规范已更新到 v1.2（HAHA_CHAIN_SPEC.md，旧版在 tools/HAHA_CHAIN_SPEC.v1.1.md）。合约要改的地方如下（基于 main 0bcdc9d 和 PR #183 d6f7a7c2）。细节以 §4.1–4.4、§5.2–5.3、§6.1–6.5、§13.12 为准。

1. 拆成两个函数
- `finalize` / `finalizeFromRunner` 改名并拆开：`seal(k)`（只用 PoW，不读证明）、`prove(k, publicValues, proof)`、`proveFromRunner(k)`。
- `seal(k)`：任何人可调。要求 height==k、未封、block.number ≥ 有效 end、shareCount ≥ 1。流程：定赢家 → 算 blockHash_k → 写 SealedHeader → 调难 → 更新 recentWins/totalWins → 写 drawEntropy → `_openWindow(k+1)`（start = 本交易 block.number）。不 mint。事件：BlockSealed、TargetRetargeted、WindowOpened。
- `prove(k,…)`：任何人可调、任意顺序、没有截止时间。要求 k ≤ tip（NotSealed）、!proven（AlreadyProven）；校验 pv：chainId、chain、height==k、seed==sealedHeader[k].seed、modelHash、version、maxSteps；Groth16 verify；写 GameRecord；算 tags；先写完全部状态，最后 `_mint(sealedHeader[k].miner, k)`（赢家，不是 msg.sender）；加 nonReentrant；事件 GameProven + Transfer。`prove` 不改 tip、窗口、recentWins。
- `finalizeFromRunner` 当前缺的检查（#183 也没有）：version、chainId/chain、maxSteps、outcome 一致性，`proveFromRunner` 要补成与 zk 路径同一套检查。

2. 存储
- `_window` 仍是单个，但 `tip() = _window.height - 1` 保持：tip 现在是「已封块高度」，不是已证明高度。
- Header 拆成 SealedHeader（blockHash、prevBlockHash、seed、winningShareHash、miner+windowStart+shareCount、aiId、windowEnd+sealedAt、shareTarget、extensions、totalWinsAtSeal、handleBits、drawEntropy）和 GameRecord（gameHash、stateRoot、actionsHash、score/length/steps/outcome/fatal/finalFood/mode、provenAt、prover、tags、firstTags、bodyPointer）。字段见 §4.2。
- 新增 `proven[h]`、`provenCount`。`totalSupply == provenCount`。`ownerOf/tokenURI/bodyOf` 对未证明的 h 回滚。
- `headerOf(h)` 返回两段拼起来加 `proven`，证明部分未证明时为 0（Vault 现有的 `headerOf(h).drawEntropy` 和 `.score` 不用改；推荐 drawEntropy 改读 `sealedHeaderOf`，省 gas）。新增 `sealedHeaderOf`、`isProven`、`provenCount`。`currentWindow()` 增加 extended、extensions、awaitingSeal。

3. 种子和 blockHash（有改动，注意）
- `seed_1 = GENESIS_SEED`；`seed_k = keccak256(abi.encode(DOMAIN_SEED, seed_{k-1}, k))`。种子不再依赖 gameHash，也**不**含 winningShareHash（原因见 §8.5：混入 share 会让大户挑种子，约 log2(1/(1−p)) 位，等于 v1.0 否决的方案 C）。
- `blockHash_k = keccak(prevBlockHash, k, seed_k, miner, winningShareHash, 窗口参数)`，不含 gameHash、不含证明数据。`seedOf(h)` 在 h ≤ tip+1 可读。

4. 证明端（PublicValues / guest）
- PublicValues 删除 `prevGameHash`；其余字段与顺序不变。HahaDecode.decodePublicValues 与 struct 同步改（abi 偏移少一个 word）。
- Runner：`_prevGameHash` 删除；`result()` 不再填 prevGameHash；`start(k)` 允许任何「已封且未证明」的高度（v1.1 只允许 tip+1）；Runner 种子读 `seedOf(k)`。
- guest 的 GuestInput：prevGameHash 换成 seed。**vkey 会变**，我这边重新生成 vkey、fixtures、Groth16 夹具后再给你（约 30 分钟）；你的 PROGRAM_VKEY 先用占位，不要硬编码。

5. 空窗顺延（#183 修了公式，但还有两处）
- 只在 shareCount==0 且 block.number ≥ end 时顺延：ext = (bn−end)/W + 1；end' = end + ext·W。
- 溢出：循环里 `target*4` 在 target > 2^254 时会回绕（例如 2^232 的第 12 次顺延）。改成 `target = target > MAX_TARGET/4 ? MAX_TARGET : target*4`，先比较后乘。
- 持久化：第一笔成功的 submitShare 把 (end, shareTarget, extended, extensions) 写进存储并 emit WindowExtended（#183 里事件声明了但没 emit，`extended` 一直是 false，所以 P_LATE 是死的，调难也用的是未放宽的 target）。
- 有 share 的窗口到期后：submitShare 回滚 WindowClosed，等 seal。

6. 标签（§6.5.5）
- 封块顺序（seal 时快照）：P_DEBUT（totalWinsAtSeal）、P_LATE（extensions>0）、P_SOLO/P_CROWDED、handleBits、recentWins。
- 证明顺序（prove 时算）：S_RECORD、S_RECORD_TIE、T_RECORD_STEPS、firstTags。这一条（Q28）还要 L 确认，先按此实现，标签函数是纯函数，改起来很小。

7. 事件
BlockSealed（seal）、GameProven + ERC-721 Transfer（prove）、WindowOpened（seal 里开 k+1）、WindowExtended（首次提交）、TargetRetargeted（seal）。字段见 §6.1。

8. 测试
- 不变式 I1–I6 里 I5 改为只计已证明的 HAT；新增 P1–P7（§6.5.6）。handler 要含「只封块不证明」「乱序证明」「第三方证明」「晚到证明」。
- 新增 §13.12 七项：封 100 块不交证明；积压 10 块后乱序第三方补证；晚到 1000 BSC 块；重复/越界；未证明的可见性；种子独立性；seal 由第三方调用。
- 顺延测试加：跨 12、20 个窗口，target 在 2^254、MAX/4 附近饱和不回滚。
- 种子链前 100 个值与 Rust/Python 比对。fixtures 等我给新 vkey 后再换。
- gas 估计：seal 15–25 万，prove 45–65 万（verifier estimateGas 实测 265,277）。

确认点：Q26（种子链，没有用 winningShareHash）和 Q28（记录标签按证明顺序）都标了「请 L 确认」，实现不会受影响。
