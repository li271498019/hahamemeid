# HahaChain 可复现构建报告（2026-12-06）

> 状态：已完成，报告放本地，未推 GitHub（按 L 2026-12-06 08:36 的规矩：做完就停，等统一推送）。
> 目标文件（统一推送时放）：`hahachain/docs/repro-build-20261206.md`

## 结论：对不上，但原因已经查明

`cargo prove build --docker` 在生产服务器上跑通了，ELF 和 vkey 都算出来了，但**都和 B 记录的期望值不一样**。原因不是源码改了、也不是工具链不同，而是**构建会把 `$CARGO_HOME` 的绝对路径嵌进 ELF**（依赖的 panic 位置字符串）。换一个 `CARGO_HOME`，ELF 和 vkey 就跟着变。B 的值是他自己机器上、他自己的 `CARGO_HOME` 下编出来的，没有他的路径就复现不了。

反过来，docker 构建本身是可复现的：同样的 `CARGO_HOME` 下，docker 镜像编出来的和本地工具链编出来的 ELF **字节完全相同**。

## 核对结果

| | ELF sha256 | vkey | 与期望值比 |
|---|---|---|---|
| 期望值（B 记录，`HM20_NOTES.md` 第 31 行） | `5ab60156a9ca729bb5294685607a61365d2d2cd7d5e0cb21ecd44e2490f51ad4` | `0x00ac48dc18c9575ba3d959031f1ea6bf4097b0c1ed2de6b92fb41594c5d40826` | — |
| docker 构建 | `81c2a83d23485ae23730490599c7e85309a8a394b63538f9cd2385b9f6b37ed0` | `0x0092f0f324019d5a5253d66cdef0318d6066327fb000ea0008818caf0d350c4c` | 都对不上 |
| 本地工具链构建（无 docker） | `81c2a83d23485ae23730490599c7e85309a8a394b63538f9cd2385b9f6b37ed0`（与 docker 字节相同） | 未单独算（ELF 相同，vkey 必然相同） | 同上 |
| 换 `CARGO_HOME=/root/cargo-alt` 再编 | `9e9c90a807d71d6f0c15ae99ed744c60675322fb5b4428a1af2bf24adf98989c` | `0x00022e556a762e38480eff3ff546d1e9f2c80a7952f3eed0bc5923c859a1fa25` | 又变了 |

## 机器与资源限制

- 服务器：腾讯云东京 `VM-0-10-ubuntu`，Ubuntu 24.04.4，2 vCPU（AMD EPYC 9754）、内存 1.9 GiB、磁盘 40 GB（构建前剩余 31 GB，构建后剩余 18 GB）。
- 按 L 的要求只用 50%：docker 容器限 `--cpus=1 --memory=1g --memory-swap=2g`，正在跑的容器上实测验证过（NanoCpus=1000000000，Memory=1073741824，MemorySwap=2147483648）。本地工具链构建用 `systemd-run` 同样限 1 核 / 1 GiB 内存。
- 网站服务（nginx、haha-api、haha-indexer、haha-mcp、haha-sign-verify）全程没碰、没重启；构建前后及中间多次检查，索引器 API 都是 200，首页 301（正常跳转），没有受影响。

## 源码与工具链

- 源码：私密库 main 最新版 `a7ef93e00765d2ca444a6c37425ac0ff32285eb6`（PR #193 合并）。`hahachain/prover/` 24 个文本文件逐个按字节数核对无误；权重 `weights-int8.bin` 用本地 v6 文件，git blob SHA `3550aa25…` 与记录一致。
- docker 29.1.3（现装的，`docker.io`）；SP1 v6.1.0：`cargo-prove sp1 (d454975)`，rustc 1.93.0-dev（LLVM 21.1.8）；镜像 `ghcr.io/succinctlabs/sp1:v6.1.0`。
- 命令：`cargo prove build --docker --locked -p hahachain-program --output-directory <dir>`。注意：不加 `-p hahachain-program` 会失败（见下）。

## 构建过程

1. **第一次尝试失败**（290 秒，exit 101）：`cargo prove build --docker` 不加 `-p` 时，会把整个 workspace（包括 script/tools）都按 zkVM 目标编，`mio`（tokio 的依赖，没有操作系统网络接口）报 47 个错。改成 `-p hahachain-program` 只编 guest 就通了。
2. **docker 构建成功**：216 秒（3.6 分钟），exit 0，ELF 207,632 字节。
3. **本地工具链构建成功**（对照用，不加 `--docker`）：492 秒（8.2 分钟），exit 0，ELF 与 docker 构建**字节完全相同**（`cmp` 确认）。说明 docker 镜像不是差异来源。
4. **换 `CARGO_HOME` 再编**（对照用，`/root/cargo-alt`）：495 秒，exit 0，ELF 207,656 字节，sha256 变了，vkey 也变了。

## 为什么对不上：路径嵌进去了

证据（都在 ELF 里用 `strings` 直接看到的）：

- docker 构建的 ELF 里嵌着 `/root/.cargo/registry/src/index.crates.io-…/sp1-zkvm-6.1.0/src/…` 这样的依赖源码路径（panic 位置），项目自己的路径（`repro-build`）出现 0 次。
- 换 `CARGO_HOME` 后编出来的 ELF 里，同样位置变成 `/root/cargo-alt/registry/…`（8 处），`/root/.cargo` 出现 0 次。
- 两个 ELF 大小差正好 24 字节 = 8 处路径 × 3 字符（`/root/cargo-alt` 比 `/root/.cargo` 长 3 个字符）。差的就只是这几处路径，别处没有不同。
- vkey 也跟着变，说明 vkey 覆盖了含这些路径的 rodata，不只是代码段。

所以 B 的 `5ab60156…` / `0x00ac48dc…` 是在他自己机器、他自己的 `CARGO_HOME` 下编出来的。他的 `CARGO_HOME` 没记在任何地方，B 现在又不在，没法按原样复现。

## vkey 计算的内存需求

`cargo prove vkey --elf` 在这台 1.9 GiB 内存的机器上**第一次被 OOM killer 杀掉**（dmesg 确认：进程要约 3.5 GB，RSS 1.6 GB + swap 1.6 GB，内存+swap 耗尽）。加了一个临时的 4 GB swapfile 后才跑完，约 3.5 分钟。swapfile 已删，服务器恢复原状。结论：以后在这台机器上算 vkey 要留足 swap，或者去大内存机器上算。

## 建议（等 L 定）

1. **不要再以 B 的 `5ab60156…` / `0x00ac48dc…` 为准**，没有他的 `CARGO_HOME` 就复现不了。
2. **改以 docker 构建为准冻结**：容器内 `CARGO_HOME` 固定是 `/root/.cargo`，任何人在任何机器上跑 `cargo prove build --docker`（SP1 v6.1.0 镜像）都得到同一份 ELF/vkey，也就是这次的结果：ELF `81c2a83d…`、vkey `0x0092f0f3…`。要冻结就冻这一组，同时 `fixtures/h81.vkey`、h81 证明夹具、合约的 `PROGRAM_VKEY` 都要跟着换（部署前由 D/L 定）。
3. 另一个方向（没验证过）：给构建加 `--remap-path-prefix` 把嵌入路径规范化成固定值，再重新冻结，这样本地编和 docker 编就都不依赖机器路径了。

## 服务器上的东西（都在 `/root/repro-build/`，网站没动）

- `prover/`：构建用的源码树（main @ a7ef93e0）+ `target/`（构建产物）。
- `elf-out/`：docker 构建的 ELF；`elf-out-local/`：本地工具链构建的 ELF；`elf-out-alt/`：换 `CARGO_HOME` 构建的 ELF。
- `build.log` / `build-attempt1.log` / `build-local.log` / `build-alt.log` / `vkey.log` / `vkey-alt.log` / `sp1up.log`：各步完整日志。
- `bin/docker`：给 `docker run` 加资源限制的垫片（只在构建脚本里用，不在系统 PATH 上，不影响正常 docker 使用）。
- `DOWNLOAD-MANIFEST.txt`（在 `prover/` 里）：24 个源码文件的 sha256 清单。
- 临时 4 GB swapfile 已删；`/root/cargo-alt/`（926 MB 测试用拷贝）已删。
