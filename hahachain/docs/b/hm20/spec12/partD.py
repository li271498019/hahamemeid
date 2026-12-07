from splice import *
def apply(d):
    d.sub('的标签。`finalize` 谁都能调，可以挑时机刷出特定时间标签。','的标签。`seal` 和 `prove` 谁都能调，可以挑时机刷出特定时间标签。')
    d.sub('谁提交 `finalize` 谁能选时机','谁提交 `seal`（或 `prove`）谁能选时机')
    d.sub('| 拖延 `finalize` | —— | 熵在窗口结束时已定，拖延不改变它 |','| 拖延 `seal` 或 `prove` | —— | 熵在窗口结束时已定、`seal` 时写入，拖延不改变它；`prove` 与熵无关 |')
    d.sub('窗口时间、`finalize` 的时机改变不会改变 `drawEntropy`','窗口时间、`seal` 与 `prove` 的时机改变不会改变 `drawEntropy`')
    d.sub('| P1 标签遍历的 gas、`finalize` / `swapBatch`','| P1 标签遍历的 gas、`seal` / `prove` / `swapBatch`')
    # fix G11 order: move after G10 row
    txt='\n'.join(d.t)
    lines=txt.split('\n')
    i=[k for k,l in enumerate(lines) if l.startswith('| G11 |')][0]
    g11=lines.pop(i)
    j=[k for k,l in enumerate(lines) if l.startswith('| G10 |')][0]
    lines.insert(j+1,g11)
    d.t=lines
