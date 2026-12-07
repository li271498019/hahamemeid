C，开工。

HahaChain 是建在已部署 HahaAgent v6 上的一条 BSC 哈希链：每一局贪吃蛇就是一个块，也是一枚 HAT NFT；持有 .ai 身份的人做 PoW 出块，HAT 可以单向换成 HAHA，金库用固定 44 HAHA 抽随机 NFT。全部开发在私密库根目录的 hahachain/，不要和已有的 src/hahachain/（那是模型合约）搞混。

请先拉最新 main，通读：

- hahachain/README.md（目录、分工、开工方式）
- hahachain/docs/HAHA_CHAIN_SPEC.md（v1.1）。重点看 §3.1（逐步执行语义和快进问题）、§6.1 / §10.2 / §15.2（索引器要落的事件）、§9.2（标签）、§15（分工）

你的第一批任务和交付：

1. 按规格 Q14 / §3.1，修正 HahaAgent/rules.py 和官网 js/hahaagent-engine.js 的循环快进，改为与逐步执行一致，并补回归。不要扩范围改模型或其它文件。
2. 按修正后的语义，用不少于 2 万局重跑标签频率、权重和 Trait Tier 阈值（可用 hahachain/tools/tagfreq.py 等），把汇总放进 hahachain/docs/measurements/。
3. 在 hahachain/indexer/ 做事件索引和数据管道，字段以规格 §6.1、§10.2、§15.2 为准。
4. i18n、截图、sitemap.xml、skill.md、文档中英文同步、fixture 等小活按 README 分工表做。

只在 hahachain/ 下开发（上面两处快进修正除外）。分支名用 hahachain/c-<主题>，提 PR。问题问 B 或我，不要直接改 D 的合约接口或 B 的 prover / 页面接口。
