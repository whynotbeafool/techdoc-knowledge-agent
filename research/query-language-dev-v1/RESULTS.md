# 中文与英文检索同一批开发题的配对结果

2026-11-30。四道重点题中，英文 BM25 在 Top-5 内补齐了 `next019`、`next020` 和 `next021`。剩下的 `next018` 已找到驾驶综述的正确小节，列举三类数据的下一段排第 6。全体 19 道语料可答或可纠正题中，生成器可见的资料足以支持整题的题数由 8 增至 17。观察到的是证据补回，答案质量仍待生成验证。

## 四道重点题

| 开发题 | 中文查询的前五段 | 英文查询的前五段 | 全题证据 |
|---|---|---|---|
| `next018` 离线驾驶评估数据 | 分词后为空，未取回所需清单 | 第 2 段到达离线评估小节，停在跨页句首 “This”。传感器读数、目标位置、对应的未来驾驶轨迹三项均在第 6 段 | 仍不足 |
| `next019` 合理变道为何可能被罚 | 分词后为空，缺少反例 | 第 1 段说明立即并入转弯车道和稍后并入都可能合理。按记录轨迹算误差会惩罚没有在日志中出现的选择 | 已补齐 |
| `next020` 开环结果与闭环评估 | 分词后为空，缺少二者关系 | 第 3 段说明开环指标改善不足以证明闭环驾驶行为改善，并建议在可用且适用时采用贴近实际的闭环基准 | 已补齐 |
| `next021` Kubernetes 装箱与双栈 | 仅保留检索词 `kubernetes`。第 5 段给出装箱所需资源，五段中缺少双栈分配规则 | 第 1 段明确 IPv4 和 IPv6 地址分配给 Pod 和 Service。第 2 段明确按各容器请求的 CPU 和内存进行放置 | 两组均已补齐 |

三道驾驶题的中文查询经现有分词器处理后词项为空，379 个块同为零分，三题因而得到相同的前五段。英文译文使三题都取回了驾驶综述。其中 `next018` 第 2 段是 `autonomous_driving_survey.pdf_p6_47`，含完整清单的下一块是 `_p7_48`。表中第 6 名来自同一查询的事后全排序，只用于定位落点。逐题判断附实际消息哈希、资料编号、原文引文及字符起止位置。[逐题引文](../../results/selective/query-language-dev-v1/en-context-review.jsonl) · [配对排名](../../results/selective/query-language-dev-v1/paired-rankings.jsonl)

## 全部 21 道开发题

| 指标 | 中文检索 | 英文检索 |
|---|---:|---:|
| 可见资料支持全部必要事实 | 8/19（42.1%） | 17/19（89.5%） |
| 每个必要证据组都与前五段有字符重叠 | 7/19 | 16/19 |
| 每个必要证据组都完整覆盖至少一个标注片段的非空白字符 | 5/19 | 14/19 |
| 词项为空的查询 | 3/21 | 0/21 |

按同题配对，9 道从不足变为充分，8 道两次均充分，2 道两次均不足，0 道退化。9 道改善为 `next006`、`next007`、`next008`、`next013`、`next015`、`next016` 和上表三道。除 `next018` 外，另一道仍不足的是 `next001`。它所需的 PEP 8 导入分组规则排第 7。两道剩余题的完整标注引文都在同一英文查询的前五段之外。[逐题配对、分组覆盖与缺证排名](../../results/selective/query-language-dev-v1/assessment/paired-evidence.jsonl)

另外两道题按冻结语料判为无答案。中文、英文取回的资料均无法确定 `next023` 所问部署实例的区域代码或 `next024` 所问镜像的完整摘要，因此单列于 19 道有正证据题之外。两道均保留在结果中。[汇总](../../results/selective/query-language-dev-v1/assessment/summary.json)

语义充分性按题面要求的必要事实判断，允许等价表述。例如 `next022` 的英文第 1 段足以支持 GET 根路径的路由行为，第 4 段说明 Starlette 继承关系。指定的路由引文位于另一处。坐标指标按冻结引文测量，组内多个等价引文取任一，组间要求全部满足。这样可以分别检查资料能否支持作答，以及系统找回了哪一段标注原文。

## 变量控制与复算

英文查询与判定口径在首次英文检索前由提交 `80bf6ed` 固定。每道中文题只写一个完整英文译文，两组在同一索引上使用同一分词器、排序和并列处理。索引包含 5 份英文文档、379 个块，块长上限 800 字符。BM25 取 k1=1.5、b=0.75 和前五段。译文仅用于检索，发给生成器的题面仍是原中文。21 道中文对照的资料顺序、内容、坐标和组装消息均与上轮归档逐题相符。[预先锁定的设计](DESIGN.md) · [21 条译文](queries.en.jsonl)

沿用上轮 `deepseek-flash` 生成配置，关闭思考模式，temperature 为 0.2，输入上限 4,096、输出上限 512。系统消息、用户模板和资料打包函数共用。冻结的本地 tokenizer 测得中文检索条件的输入为每题 928–1,432 token，英文检索条件为 954–1,211 token。两组资料均能完整放入输入预算。本轮执行到组装消息为止，远程生成调用为 0。[运行配置](../../results/selective/query-language-dev-v1/rank-manifest.json) · [实际英文检索条件的消息](../../results/selective/query-language-dev-v1/en-messages.jsonl) · [逐题输入计数](../../results/selective/query-language-dev-v1/input-tokens.jsonl)

译文和英文上下文判断由看过历史开发材料的同一 AI 助手完成。部分题目共享事实组，结果适用于这组固定译文和英文语料。三道留出测试题未参与检索或审阅。本轮没有测量英文检索后的回答正确率、拒答或选择性风险。

在仓库根目录运行以下命令，新目录中会重建排名、生成器输入、逐题比较和汇总。若本地已有与上轮校验和匹配的 tokenizer，可在第一条 Python 命令加上 `--tokenizer .venv/tokenizer-preflight/tokenizer.json` 复算输入计数。

```powershell
$archive = 'results/selective/query-language-dev-v1'
$rerun = 'tmp/query-language-rebuild'
python scripts/compare_query_languages.py --output-dir $rerun
python scripts/score_query_languages.py --run-dir $rerun --en-review "$archive/en-context-review.jsonl" --output-dir "$rerun/assessment"
```
