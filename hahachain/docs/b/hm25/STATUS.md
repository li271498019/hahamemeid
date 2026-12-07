# HM-25：NFT 视觉评估（B，中断，部分完成）

状态：被 L 中途叫停（t218u），**只做了一半**。已有：
- `src/hat_v0.py`：HAT 视觉规格 v0 的 SVG 生成器。读一局的数据（seed、终盘蛇身、食物、得分、步数、结果、actionsPacked），输出 15–24 KB 的紧凑 SVG（适合 Solidity tokenURI）。金色像素狗头内联为 12×12 symbol，蛇身是一条圆角描边，障碍物和轨迹热力图是复合 path，空格用棋盘底纹。
- `out/*.svg` + `manifest.json`：7 个样例（Bronze/Silver/Gold/Platinum/Diamond 各分档），字节数 15.2–23.5 KB；`out/chain-1-score66-gold.png` 是其中一张的光栅预览。

对旧设计（main 的 `HahaAgent/previews/`，13 个文件）的初步判断：
- 旧 svg 约 1.6 MB，远超链上可用大小（tokenURI 要在 gas 能承受的范围，目标 ≤ 24 KB），不能直接用；可借用配色（黑底金色）和狗头 sprite 的思路。
- `hat_v0` 的画面配色和站点、浏览器页一致。

没做完 / 已知问题：
1. 路径写死 `/workspace/...`（读 fixtures、`hahachain-tags.js`、`HahaAgent/art.py`），要改成仓库相对路径。
2. 卡面还有 `PREV HASH` 一行：v1.2 已删除 `prevGameHash`，要去掉；`BLOCK HASH / MINER / WORK` 在封块后才有，当前样例里是 `—`。
3. 标签徽章用本地重算的标签，没有和 `HahaTags.sol` 逐个核对；Trait Tier 阈值要按冻结后的 §9.2 复核。
4. 没有做 Solidity 版 Renderer，也没有做大小/gas 实测。
5. 视觉规格文档（`HAT visual spec v0`）还没写，这个交给 C；Renderer 链上实现交给 D。

怎么接：C 以 `hat_v0.py` 为起点写视觉规格并固定输入字段；D 按规格在 `HahaChainRenderer` 里实现 SVG 生成，输出大小与 gas 要在 CI 里卡住。
