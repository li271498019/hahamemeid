# skill.md

这是指针，不是操作说明。agent 要读全文。

当前 skill 是 **v25**。站点源码，也是线上 https://haha.meme/skill.md 对应的文件：

[`web/site/skill.md`](web/site/skill.md)

同一份全文的文档副本：[`docs/skill.md`](docs/skill.md)

两个已部署的链上模型写在全文第 17 节（Haha AI / Haha Dog）和第 18 节（HahaAgent），结构化 JSON 里有 `hahaDog` 和 `hahaAgent`。HahaChain 协议 v1.2 不在 skill 的操作范围里，也没有部署。

每笔交易先给用户看预览（to、value、data、预估 gas）。用户确认后才签名。没有确认就不发交易。
