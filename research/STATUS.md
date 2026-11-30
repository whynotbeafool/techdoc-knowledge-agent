# 项目进度（2026-11-30）

2026-11-30 完成上下文打包对照。原 Top-5、五段内补相邻块、直接 Top-7 在 19 道语料支持题中分别有 17、18、19 道资料充分，总输入分别为 22,682、22,889、30,856 token。新增生成调用为 0。[逐题证据与成本](query-language-dev-v1/CONTEXT_WINDOW.md)

2026-11-30 检查了 C 的词项门控语言。固定阈值改用英文译文后，新增放行的 next019 答对、next020 答不全，next022 的正确回答被拦，两种门控都保留 15 道完整有效回答。按 14 个开发组轮流留出，中文门控覆盖 14/21、风险 0/14，英文门控覆盖 11/21、风险 1/11。保留原中文门控作为比较基线。[逐题变化与分组复核](query-language-dev-v1/GATE_LANGUAGE.md)

2026-11-30 完成两种检索条件的 A/B/C 离线回放。英文检索达到 50% 主覆盖目标，B 作答 11/21、风险 0/11、需放行 12 次，C 作答 15/21、风险 0/15、需放行 17 次。中文基线最多作答 9/21。本轮新增生成调用为 0，分析范围为开发集。[配对结果与逐题门控](query-language-dev-v1/REPLAY.md)

2026-11-30 完成冻结英文检索条件的 21 次 DeepSeek 真实生成。对照原中文检索条件，完整有效回答从 8/19 增至 16/19，纯拒答从 12/21 降至 4/21。驾驶题 next020 答出核心判断但遗漏基准真实感，next021 两问答全。[逐题结果与四题核查](query-language-dev-v1/GENERATION.md)

2026-11-30 完成 21 道开发题的中文与英文检索配对对照。19 道语料支持题的 Top-5 资料充分数从 8 增至 17。英文检索补齐两道驾驶题和 Kubernetes 双证据题，剩余驾驶题的数据清单位于第 6 名。本轮远程生成调用为 0。[跨语言检索结果与逐题证据](query-language-dev-v1/RESULTS.md)

2026-11-29 更新。冻结后的 21 道开发题已完成真实生成和 A/B/C 回放。主覆盖目标 50% 不可行，25% 次要目标下 B/C 均为 9/21 覆盖、1/9 风险，回放调用数分别为 17、15。详见 [本轮结果](REVIEWED_DEV_GENERATION.md)。下文关于未选阈值的旧 pilot 记录对应其原批次。


## 当前进度

已冻结 [24 题独立 AI 复核数据与组划分](reviewed-24-v1/README.md)，原判断和逐题裁决可追溯。22 题可答或可纠正、2 题资料不足，3 题需要两组证据。21 道开发题和 3 道测试题。执行 python scripts/check_reviewed_batch.py 可核验锁定文件、来源和组划分。

## 冻结前记录

11 月 29 日追加批次 v2 共 24 道 AI 候选。新增两道双证据题，两个必要组成部分分别锚定到不同原文区间，沿用父题事实组。新增两道语料无答案题，分别询问部署区域及镜像摘要，保存五份 active 语料的搜索计数、哈希及相邻段落判断。具体语料和判定限于该版本。暂分开发 21、测试 3，尚待独立复核。见 [校验快照](next-dataset-20261129-v2/validation.json)。前一提交 b9f4805 的两条远端 CI 因 pytest 无法导入 scripts 失败，本次在测试入口添加项目根目录。

## 上一批次

- 新候选已扩展为 20 题、五份文档各 4 题，带参考答案、必要事实、原文区间和逐题旧题重叠审阅。17 个候选相关组，暂分 dev 17/test 3；3 道新题保守连到旧组。仍为 AI 候选，缺多证据/已核实无答案类型及独立审阅，不构成正式测试集。见 [数据说明](next-dataset-20261129/README.md)。
- 新增候选校验入口：`python scripts/validate_candidate_batch.py --batch research/next-dataset-20261129`，核对 active 源哈希/区间、候选副本、完整旧题图和分组重算。审阅顺序预先记录，但不声称恢复旧 pilot 盲化。
- 已重放旧 pilot，与锁定 dev-replay JSON 完全一致；QA、累计复标、pilot 六份产物及生成前 LOCK 完整性通过，见 `results/audits/2026-11-29/integrity-and-replay.json`。本轮付费调用 0。
- 本地完整测试 295 passed，Ruff 通过；新增校验测试覆盖篡改引文、越界坐标、非 active 来源和候选缺失。远端 CI 状态需以本轮提交的运行记录为准。
- 补齐 [研究报告](REPORT.md)、[可用陈述](CLAIMS.md)、[交流说明](INTERVIEW_NOTES.md) 和 [相关工作入口](RELATED_WORK.md)。均区分实现、探索性观察及未完成验证，不宣称 C 优势或独立人工信度。
- 下一步按顺序：扩展新主问题文献核查；补多证据/无答案候选及完整语料检查；独立审阅并冻结新组清单；明确新批次配置/预算后生成，再在 dev 选阈值、heldout 原样评估和消融。投稿版式仍后置。旧 30 次调用额度已用完，不自动续用。

## 2026-10-04 完成记录

- 已追加 [范围审计与分组入口](SCOPE_AUDIT_20261004.md)：保留 q015/q026 等范围争议与原锁定标签，并明确随机呈现顺序缺少可核验记录。新增传递闭包防泄漏校验、4 道带原文证据的新题草稿（3 个暂定组）；尚不构成独立测试集，本轮新增付费调用为 0。
- 本轮本地全套 290 passed、Ruff 通过；4 道草稿证据区间和源文件哈希核对通过，pilot 六份锁定产物及生成前 LOCK 哈希保持不变。
- DeepSeek 30 题真实开发集 pilot 已完成：30 成功、0 重试、0 输出截断；输入 32,701 / 输出 2,487 token，保守费用估算 0.085298 元（非账单）。生成前审阅先在 `326cf8c` 锁定，答案审阅与回放已完成，详见 [DEEPSEEK_PILOT_20261004.md](DEEPSEEK_PILOT_20261004.md)。
- AI 探索性审阅：回答/纠正/部分回答/拒答为 12/6/3/9。q010、q021 未知项保留，B/C 阈值因 incomplete_annotations 不予选择；尚无独立测试集效果结论。当前本地全套 281 passed、Ruff 通过，冻结数据哈希不变。

## 2026-10-04 生成前阶段记录

- `0546bd9` 已推送；[远端 CI](https://github.com/whynotbeafool/techdoc-knowledge-agent/actions/runs/37180379845) 的 Python 3.11/3.13 均成功。继续完成 30 条请求的官方 V4.1 限定文本模板 token 预检：862–1,270/题，总计 32,701；结果位于 `results/selective/token-preflight-20261004/`。尚无新接口调用，生成前语义审阅仍待完成。
- token 预检阶段本地全套 280 passed、Ruff 通过；冻结 QA、复标与 LOCK 哈希复核不变。
- 用户指定 DeepSeek 并委托确定额度：本轮 30 题 pilot 采用人民币 1 元、最多 30 次请求、不自动重试；按 4,096 输入 / 512 输出 token 与官方高峰缓存未命中价格估算共 0.36864 元。预算及执行条件见 [GENERATION_COLLECTION_20261004.md](GENERATION_COLLECTION_20261004.md)。
- 响应收录器、DeepSeek 单次调用适配及回放模型身份核验已实现；本地全套 274 passed、Ruff 通过。尚未完成当前模型 token/消息封装预检与生成前语义审阅，实际调用数为 0。
- 冻结 QA、累计复标及复标 LOCK 的 SHA-256 保持原值，历史结果未修改。旧 manifest 继续对应其原提交，不代表当前代码哈希。
- 上轮修复提交 e0e1102 的远端 CI 已确认 Python 3.11/3.13 均成功：[Actions 记录](https://github.com/whynotbeafool/techdoc-knowledge-agent/actions/runs/37177810804)。本轮新增收录适配尚未验证远端 CI。

## 2026-10-04 CI 修复记录

- d4fb5de 的远端 CI 确认失败：Python 3.11/Linux 下 244 passed、4 failed；两个覆盖汇总比较失败、两个请求预检失败。此前 248 passed 仅代表本地环境。
- 已修复精确浮点比较：汇总测试仅对浮点 sum/mean 使用 rel/abs 1e-12；检索仅对有限 score 使用同等容差，顺序、文本、坐标及其他字段仍精确匹配。请求继续使用归档 score，保持提示词/上下文身份及阈值平局不变。
- 本地全套 256 passed、Ruff 通过；顺序累加复算也保持 30 题请求与旧归档完全相同。新增 Linux Python 3.11/3.13 CI 矩阵，远端修复验证以对应提交 Actions 为准。
- 历史结果与字节哈希记录不回填；9 月 30 日请求 manifest 的代码哈希仍对应当时源文件。无新生成或新标注。

## 2026-09-30 阶段记录

- 基线 `2b6e913` 已在本地提交，尚未推送。本轮准备了 30 题真实请求草稿与空白生成前审阅入口，详见 [REQUEST_PREPARATION_20260930.md](REQUEST_PREPARATION_20260930.md)。
- 请求包含完整提示词、原文区间与哈希；重建 Top-5 全部一致。全套 248 passed；调用数和新标注数仍为 0。
- 下一步核实模型/token/费用并落实预算、完成语义审阅和响应日志适配；当前并不具备正式实验结果。

## 2026-09-29 修复阶段

- 基线 `44888d4` 已推送；本轮完成已核实的 current-fixes 修复，详见 [CURRENT_FIXES_20260929.md](CURRENT_FIXES_20260929.md)。
- 离线回放、目标分层、确定性组切分及配对组重采样已实现；新版协议 v0.2，提交前复审全套 241 passed。规范化输入哈希在 LF 导出副本上复现；旧审计与冻结标注保留。
- 新生成/语义标注为 0，真实策略效果尚不可评估。下一步准备真实 cache/review、生成日志适配及独立组数据，并落实配置与预算。
- 累计修复整理为本地提交；本轮未推送，远端 CI 未验证。

## 2026-09-28 阶段记录（已在 44888d4 提交推送）

- `0188399` 已与远端同步，GitHub Actions 成功；本轮工作开始时工作区干净。
- 已完成覆盖指标操作规范 v1、可执行的非空白覆盖诊断，以及 FinBen/RAGAS/Self-RAG 当前引用论断的一手全文核查。
- 新诊断保留原 gold 与运行结果；confirmed answerable Top-5 的三种完整命中口径分别为 BM25 8/6/7、Dense 7/5/6、Hybrid 9/8/9（各 n=17）。不等同于语义充分率。
- 覆盖规范阶段验证 190 passed；继续实现选择性回答离线原型后，全套 206 passed、Ruff 通过；详见 [PROGRESS_20260928.md](PROGRESS_20260928.md) 与 [PROTOCOL_IMPLEMENTATION_20260928.md](PROTOCOL_IMPLEMENTATION_20260928.md)。该阶段已在 44888d4 提交推送；此前 CI 成功不能代替后续改动的验证。
- 当前直接依赖已固定版本；传递依赖与跨平台精确锁定仍不完整。下方 9 月 23 日数字与依赖状态是历史盘点，不能当作当前状态。
- A/B/C 开发协议 v0.1、语义判定规范、运行时门控与开发集阈值选择器已实现；30 题离线特征与历史 BM25 Top-5 排序一致。调用数、语义标注数均为 0，未选择阈值，尚未最终冻结实验协议。
- 下一步：补齐候选阈值回放与日志集成，再确定生成配置、标注安排、预算及独立分组测试集；投稿版式继续后置。

## 历史实证盘点（2026-09-23）

范围：审阅科研深化指南、核对现有项目、修复 14 题复标的隔离入口。全文主张的依据限于当前仓库与本次本地运行，不包含文献全文新核查或付费生成调用。

## 仓库与环境

- 仓库：`https://github.com/whynotbeafool/techdoc-knowledge-agent.git`。
- 原盘点起点：`48dc9cf1bd4942ab34ba5dcd783aa540227c1800`；该盘点及归档已在 `c29a0f4` 提交并推送。下文原盘点命令与结果保留作为历史记录。
- Windows / Python 3.13.5；Chroma 1.5.9、pypdf 6.14.2、OpenAI Python 2.44.0、pytest 9.1.1、ruff 0.15.22。
- 起始工作区不干净：上次留下 `data/eval/hesitations.md`、`docs/paper/discussion.md`、`docs/paper/manuscript.md` 修改及 `data/eval/blind-reannotation/` 新目录，本次保留。这些起始变化已随 `c29a0f4` 提交并推送。
- 未发现适用 AGENTS.md；沿用已读取的 CLAUDE.md 约束。CLAUDE.md 的“30 题 baseline 尚未运行”等状态已过时，应以本盘点和原始产物为准。
- `backend/requirements.txt` 未固定版本；本次证明当前环境可运行，不证明新环境可精确重建。

## 本次实际验证

运行结果存放 `results/audits/2026-09-23/`，未覆盖任何历史 run。

| 检查 | 结果 | 证据 |
|---|---|---|
| 冻结 QA | 30 题、全部 dev；SHA-256 保持 `21eb2747289309cb5c17fe0ea5b85744220b246a80f7b0314d430d72f847b975` | `saved-artifact-checks.json` |
| schema / 坐标 / 引文 | 0 errors / 0 warnings | `python scripts/validate_eval.py` |
| 预定新增题配额 | 25/25；0 errors / 0 warnings | `python scripts/check_annotation_plan.py` |
| 三检索器重新运行 | 379 chunks、90 条逐题记录；除 run_id 外与 `frozen-30-hybrid-rrf-v1` 逐字段完全相同 | `audit-2026-09-23.*`、`reproduction-comparison.json` |
| 旧检索汇总重算 | 完全一致 | `saved-artifact-checks.json` |
| 旧生成行为分数重算 | 30 条逐题 metrics 与原有主汇总 cells 完全一致 | `reproduction-comparison.json` |
| 生成 summary 版本 | 原文件 schema 1；当前代码 schema 2 增加 retrieval_conditioned_cells，因此整个 JSON 不同，不是旧主分数漂移 | `generation-recomputed-summary.json` |
| 测试 | 156 passed | 下列 pytest 命令 |
| 静态检查 | All checks passed | `python -m ruff check .` |

初次 pytest 默认临时目录/缓存无写权限，产生 42 个 setup errors（114 passed），不作代码失败结论。改用工作区独立 basetemp 并关闭 cache provider 后全部通过；未改测试以掩盖失败。

```powershell
python scripts/validate_eval.py
python scripts/check_annotation_plan.py
python -m pytest tests/ -q -p no:cacheprovider --basetemp tmp/pytest-audit-20260923-0927 --tb=short
python -m ruff check .
python scripts/evaluate_retrieval.py --run-id audit-2026-09-23 --results-dir results/audits/2026-09-23
```

复现时为新运行选择未占用的 run-id 和结果目录；pytest basetemp 也使用新的空目录，不指向需保留的数据。原结果文件有防覆盖检查。

## 已存在的能力及其边界

- 语料：`data/corpus/` 的五份 active 文档、revision 与 SHA-256；证据坐标为 canonical text 的 Unicode 码点区间。
- 检索：`backend/app/evaluation/retrieval.py`、`scripts/evaluate_retrieval.py`；BM25、Dense、RRF 同输入可复现。confirmed answerable n=17，Recall@5 分别 .6471/.5588/.6471，Complete Hit@5 为 8/17、7/17、9/17；Hybrid 较早排名并非普遍较好。
- 生成：`scripts/evaluate_generation.py`、`results/generation/frozen-30-bm25-deepseek-v1.*`；存在 30 条真实响应记录，配置标记 deepseek-v4-flash、0 system errors。此处是存档事实，不是对供应商当前模型身份的外部核验，也不是本次重新调用结果。
- 行为：`backend/app/evaluation/behavior.py` 按响应开头的拒答标记分类；原 refusal accuracy .7000、precision .4000、recall 1.0000。只说明该响应协议，不能等同内容正确率或无依据回答率。
- 生成器调用输入为 question 与复原 chunks；离线评分读取 QA。当前不存在指南所需 B/C 门控，也没有运行时充分性特征管线。
- 原始生成文件保存响应、检索坐标、分数及行为指标；没有逐条费用、token usage、延迟、语义支持标签。context 可由冻结文档与坐标恢复，但原 prompt 只存哈希、当前提示词已修改。
- `audit_evidence_coverage.py` 与论文 coverage-audit 提供字符区间敏感性分析；完整证据接触、字符覆盖和语义充分性不能互换。没有必要事实/equivalent evidence groups 的新标注。
- `ChromaRetriever.describe()` 已为新 run 记录距离、index、模型声明信息与单位范数探针。`model_sha256` 来自库中的模型包校验常量，不应冒充逐文件实测哈希；历史 run 不倒填。
- 9 月 18 日 Limitations 已加入 59/379 chunks 超过 256-token 上限及 l2/cosine 差异。本次新 run 记录实际 l2、cosine 声明与单位范数探针。截断未覆盖已标 gold 的结论不排除排序影响。

## 14 题复标：已完成隔离 AI 第二轮及锁定后对照

当前会话曾暴露首标与 baseline，初版独立包的规范也夹带历史汇总；两次尝试均排除。初版任务的未锁定产物不用作正式样本，事件保存在 `data/eval/blind-reannotation/incident-20260923-package-v1.md`。

用户授权的替代任务“14 题独立复标执行”（`01a0c9f4-2374-77c3-82ff-333f3f0c6ffe`）只读取 v2 纯规则包。账户额度中断后在同一隔离上下文恢复，未传入任何首标或比较信息。该任务由主助手亲自完成，不使用子代理或用户标注，2026-09-23 13:12:15 Australia/Sydney 锁定，声明无禁止信息暴露。

本任务在锁定后复验输入/输出哈希、原问题、坐标和 schema，随后追加 14 条原始记录到 `data/eval/reannotation.jsonl`；原 q016/q017 两行保留，现共 16 行。首标 `qa.jsonl` 哈希不变。累积文件校验 0 errors、1 warning（q013 的完整句为 305 字符，理由已记录）。第二轮原始状态为 13 confirmed / 1 needs_review（q021）。

结果：B 支持类别 14/14 一致；C 拓扑 12/14 一致（补充 κ=0.8056）；D 必要成分 10/11 可确认一致；E 选定证据集双向定位对应 9/11，三个拒答审计结论一致。A 没有独立首轮标签，不能倒推一致率。q010 的答案范围仍待明确，q013 的另一句充分证据支持 single_evidence，q021 保留问题质量疑问；不将裁决回写两轮记录来提高一致率。

有效批次、LOCK、五维理由、语义核对、接收凭据及可移植输入包见 `data/eval/reannotation-20260923/`；执行时原包位于 `D:/111求职准备/reannotation-blind-20260923-v2/`。`scripts/check_locked_reannotation.py` 可重复核对，拒绝未锁定或被改动的产物。完整报告见 [REANNOTATION_REPORT.md](REANNOTATION_REPORT.md)。`saved-artifact-checks.json` 是追加前的审计快照，其中原复标 ID 列表只有两项不是当前累计数量。

原计划名称为 intra-annotator temporal consistency，但首标 `self` 缺少身份/模型版本证据；新的 AI 上下文不能证明同一人跨时间判断。结果按 AI reannotation consistency 报告，不能声称独立人工双标或已验证的人类时间一致性。输入隔离依赖新任务和读取纪律，并非操作系统访问封锁。执行与接收已完成，身份及问题范围限制仍需在正式研究结论中披露。

## 最小后续路线

1. 已完成：隔离 AI 第二轮、锁定与逐维对照；必需后续：明确 q010/q021 的范围和标注身份，保留原 gold 与偏离记录。
2. 必需：随后完成覆盖指标规范、FinBen/RAGAS/Self-RAG 原文逐条核查；明确是否采用指南提出的新主问题。
3. 新研究阶段必需：冻结版本化 A/B/C 协议、语义判定及分母，再分组构建新数据；开发集调阈值、保留集单次验证；运行同条件对比与关键组件消融。
4. 可选：迁移第二检索器、更大数据量、证据冲突类别。投稿模板排在实证结果之后。

本次不新增付费调用，不扩数据，不调整检索参数，不把审阅指南当作整套实验的执行授权。指南审阅及方法学冲突详见 [GUIDE_REVIEW.md](GUIDE_REVIEW.md)。


## fix-report 核查修复

本次修复保留冻结 QA、原计划、全部原始运行和 LOCK 覆盖的文件。哈希异常是 7 个 CRLF 的 Git 规范化，不是标签内容差异；兼容两个确证字节身份。新审计见 `results/audits/2026-09-23-fixes/`，可用 `python scripts/rebuild_saved_audit.py --output-dir <新目录>` 重建。

原审计的 retrieval_conditioned_cells 全空，不能视为已完成条件分析。补关联原检索记录后为 15/9（全体）与 14/9（confirmed-only）；不改历史生成分数。复标 A 标签、分母、事后复核边界与 q017 敏感性已补报。完整修复范围和验证见 `research/FIX_REPORT_RESOLUTION.md`。
