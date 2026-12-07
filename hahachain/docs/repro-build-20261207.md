# HahaChain 可复现构建报告（2026-12-07，当前 guest）

> 状态：已完成，结果已出，**不冻结**——冻不冻等 L 确认。
> 跟进 PR #197：#197 的值是旧 guest（main @ a7ef93e0，2026-12-06）编的；这次按当前 main 重新编。#197 的 base 已落后 main，本报告走新 PR。

## 结论：可复现，两个独立构建字节完全相同

- 源码：私密库 main @ `e849bd723306d5d7cc3cf3868ad96bfc3eaa56f7`（下载时核对；构建后 main 未动）。
- 构建 A：tree `/root/repro-build-v2/prover`，host `CARGO_HOME=/root/.cargo`，docker，345 秒，exit 0，ELF 207,632 字节，sha256 `81c2a83d23485ae23730490599c7e85309a8a394b63538f9cd2385b9f6b37ed0`，vkey `0x0092f0f324019d5a5253d66cdef0318d6066327fb000ea0008818caf0d350c4c`（269 秒）。
- 构建 B：tree `/root/repro-build-v2/prover-b`（另一份拷贝，不同目录），host `CARGO_HOME=/root/cargo-alt`（`/root/.cargo` 的拷贝），docker，327 秒，exit 0，ELF 207,632 字节，sha256 `81c2a83d23485ae23730490599c7e85309a8a394b63538f9cd2385b9f6b37ed0`（与 A 字节完全相同，`cmp` 确认），vkey `0x0092f0f324019d5a5253d66cdef0318d6066327fb000ea0008818caf0d350c4c`（与 A 相同，283 秒）。
- strings 对比：A 与 B 的 strings 排序后完全相同；`/root/.cargo` 出现 8 次（容器内固定路径），`/root/cargo-alt` 出现 0 次，项目路径出现 0 次。

## 关键发现：当前 guest 的值与 12 月 6 日 docker 值相同

- 与 12 月 6 日 main @ a7ef93e0 的 24 文件构建集逐字节对比，只有一处不同：`lib/src/tags.rs` 头部多了 6 行注释（说明 tags 是 premium 前的参考、guest 不算 tags）。
- `tags` 模块在 `lib.rs` 里是 `#[cfg(not(target_os = "zkvm"))]`，guest（riscv32im-succinct-zkvm-elf）根本不编它；`pv.rs` / `game.rs` / `model.rs` / `main.rs` 里没有任何对 `tags` 模块的引用。
- 所以 guest 源码实质未变：新 ELF 与 12 月 6 日 docker ELF 字节完全相同（`81c2a83d…`），vkey 也相同（`0x0092f0f3…`）。**这是实测结果，不是沿用旧值**——两次构建都是重新编、重新算的。
- 补充：#198 的改动（seal/prove 拆分、PublicValues 去 `prevGameHash`、种子链 A′）在合约侧；guest 的 `pv.rs`（v1.2，已无 `prevGameHash`、已实现种子链 A′）在 12 月 6 日时已是这个样子，构建集里无变化。合约与 guest 的一致性由审计（C8）核对，不在这里定。

## 路径确定性：不需要 `--remap-path-prefix`

- 12 月 6 日的结论是构建把 `$CARGO_HOME` 绝对路径嵌进 ELF；这次验证：docker 构建嵌的是容器内固定路径 `/root/.cargo`（8 处），与 host 的 `CARGO_HOME` 无关——构建 B 用 `/root/cargo-alt` 作 host `CARGO_HOME`，ELF 里 `/root/cargo-alt` 出现 0 次；换 checkout 目录（`prover-b`）也不影响，项目路径出现 0 次。
- 所以 docker 构建本身已是路径无关的，不需要加 `--remap-path-prefix`（12 月 6 日报告的未验证方向，这次不用）。固定点就是容器镜像 `ghcr.io/succinctlabs/sp1:v6.1.0` 里的 `/root/.cargo`。
- 确定性保障（已写进 `hahachain/prover/repro-build.sh`）：`--docker`（镜像 v6.1.0，默认 tag）、`--locked`、`-p hahachain-program`；构建后核对 ELF sha256 + strings（不含 host 路径）+ vkey。

## 机器与资源限制

- 服务器：腾讯云东京 `VM-0-10-ubuntu`，2 vCPU、1.9 GiB 内存、40 GB 磁盘（构建后剩余 16 GB）。
- 只用 50%：docker 容器限 `--cpus=1 --memory=1g --memory-swap=2g`（垫片 `bin/docker`，与 12 月 6 日同一套）；构建 A 345 秒、B 327 秒。
- vkey 计算内存：单次要约 5 GB swap（实测 swap 用到 5.1–5.2 GB），本机 1.9 GB 内存 + 1.9 GB swap 不够——与 12 月 6 日一样，先加了一个临时 4 GB swapfile，算完已删；服务器恢复原状。结论不变：以后在这台机器上算 vkey 要先加 swap，或去大内存机器上算。
- 网站服务全程没碰、没重启；构建与 vkey 前后多次检查，索引器 API 200、首页 301，没有受影响。

## 源码与工具链

- 源码：main @ `e849bd723306d5d7cc3cf3868ad96bfc3eaa56f7`；24 个构建集文件逐个按字节数核对（见 `DOWNLOAD-MANIFEST.txt`）；权重 `weights-int8.bin` git blob SHA `3550aa25…` 与记录一致。
- docker 29.1.3；SP1 v6.1.0：`cargo-prove sp1 (d454975)`，镜像 `ghcr.io/succinctlabs/sp1:v6.1.0`；命令：`cargo prove build --docker --locked -p hahachain-program --output-directory <dir>`。没有跑 `cargo update`。
- 注意：不加 `-p hahachain-program` 会失败（12 月 6 日已验证：整个 workspace 按 zkVM 目标编，`mio` 报错）。

## 不冻结（等 L 确认）

- 这次只出结果：ELF `81c2a83d…`、vkey `0x0092f0f3…`。冻不冻、冻哪一组，等 L 确认。
- 不拿 B 本地的值（`5ab60156…` / `0x00ac48dc…`）当答案——那是 B 自己机器的 `CARGO_HOME` 下编的，复现不了；也不拿旧 docker 值当答案——这次是重新编、重新测的，恰好相同而已。
- 如果 L 定冻结，`fixtures/h81.vkey`、h81 证明夹具、合约的 `PROGRAM_VKEY` 都要跟着换（部署前由 A/L 定）。

## 服务器上的东西（都在 `/root/repro-build-v2/`，网站没动）

- `prover/`、`prover-b/`：构建用的源码树（main @ e849bd72）+ `target/`（构建产物）。
- `elf-out-A/`、`elf-out-B/`：两次 docker 构建的 ELF（字节相同）。
- `build-A.log` / `build-B.log` / `vkey-A.log` / `vkey-B.log`：各步完整日志。
- `bin/docker`：docker 资源限制垫片（与 12 月 6 日同一套）。
- `run-build-v2.sh` / `run-vkey-v2.sh`：本次用的构建与 vkey 脚本。
- 临时 4 GB swapfile 已删；`/root/cargo-alt/`（测试用拷贝）已删。12 月 6 日的 `/root/repro-build/` 原样保留。
