# 五段内补相邻原文与直接取七段

2026-11-30。英文检索基线仍缺证的两题有不同原因。next018 的数据清单紧接已经命中的跨页句子，在五段预算内就能补回。next001 所需的导入规则排第 7，前两名的相邻段均无此规则。直接取七段使这批开发题中全部 19 道语料支持题都有充分资料。

| 上下文 | 支持全部必要事实 | 所有必要组均有字符重叠 | 所有必要组均完整覆盖标注片段的非空白字符 | 21 题总输入 token |
|---|---:|---:|---:|---:|
| 英文 BM25 前五段 | 17/19 | 16/19 | 14/19 | 22,682 |
| 五段内补相邻块 | 18/19 | 17/19 | 16/19 | 22,889（+0.91%） |
| 英文 BM25 前七段 | 19/19 | 18/19 | 16/19 | 30,856（+36.04%） |

五段相邻方案保留检索前三名，再依次补第 1、2 名在同一文档版本内的后继块，重复或不足时按原排名回填。对 next018，第 2 段引出离线评估，第 5 段接上下一页的传感器读数、目标位置和未来驾驶轨迹。这题输入由 1,143 降至 1,107 token。对 next001，补入的两块原排第 25、114，仍缺三类导入的顺序和组间空行。七段方案分别在第 6、7 段找回上述完整清单。[逐题可见引文](../../results/selective/query-language-dev-v1/context-window/context-review.jsonl)

原先证据充分的 17 道题在两种新方案中全部保留。next022 的路由行为由第 1 段的等价解释支持，五段相邻方案还通过回填在第 5 段保留直接继承关系。两道语料无答案题仍无法确定部署区域或镜像摘要。三种方案的单题输入范围分别为 954–1,211、926–1,211 和 1,285–1,672 token，均在 4,096 上限内。[逐题覆盖与汇总](../../results/selective/query-language-dev-v1/context-window/assessment.json)

方案根据已暴露开发题的失败位置确定。新上下文由 AI 对照冻结必要事实逐题审阅，原始语料与字符坐标用于核对引文。两种新方案各自的 21 份消息均与原 Top-5 不同。本轮只度量证据与输入长度，未测新消息的生成质量、拒答率或门控风险。正式测试集未参与，新增生成调用为 0。[设计与适用范围](CONTEXT_WINDOW_DESIGN.md)

可在仓库根目录向新路径离线复算。第一条命令可加 `--tokenizer .venv/tokenizer-preflight/tokenizer.json` 复核输入计数。

```powershell
python scripts/compare_dev_context_windows.py --output-dir tmp/context-window-rebuild
python scripts/assess_dev_context_windows.py --packet-dir tmp/context-window-rebuild --reviews results/selective/query-language-dev-v1/context-window/context-review.jsonl --output tmp/context-window-assessment.json
```
