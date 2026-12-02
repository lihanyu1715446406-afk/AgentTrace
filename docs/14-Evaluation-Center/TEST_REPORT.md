# Evaluation Center 测试报告

> 环境：Windows 11 · Python 3.12 · PostgreSQL 16（Docker）· Node 24 / Vite 5
> 日期：2026-11-30
> 数据原则：所有评分、Token、成本、Trace 均来自真实执行；测试用假执行器只存在于 `backend/tests/`，不进入 UI。

---

## 1. 回归命令与结果

| 命令 | 结果 |
|---|---|
| `uv run ruff check` | ✅ All checks passed |
| `uv run ruff format --check` | ✅ 173 files already formatted |
| `uv run mypy` | ✅ 0 errors（156 source files） |
| `uv run pytest -q` | ✅ **98 passed in 27.50s** |
| `tsc --noEmit -p frontend/tsconfig.json` | ✅ 通过 |
| `npm run build`（frontend） | ✅ 构建通过，built in 6.87s；页面级 chunk + vendor chunk |

> AntD / ECharts vendor chunk 仍超过 500 KB（当前构建 `antd` ≈1,004 KB → gzip 313 KB，`echarts` ≈537 KB → gzip 181 KB）；ECharts 已改为按需引入，页面按路由懒加载，Evaluation Center 自身页面 chunk 为 3~16 KB。

### 评测相关新增测试（17 项：`test_evaluation_center.py` 15 项 + `test_repositories.py` / `test_memory.py` 2 项）

1. 数据集 CRUD + JSON 导入 + CSV 导出
2. 异步 runner 完成 5 条用例，RAG/Memory 正确标记 N/A 并重新归一化
3. 评审模型缺失时语义指标 N/A、规则指标仍给出综合分（不是 0）
4. API 集成：数据集列表、任务详情、报告、逐用例结果
5. 版本对比要求同数据集，趋势接口返回历史点
6. 用例结果落库包含 dimensions / metrics / completed_at
7. 评审扁平分数（`correctness: 92`）正确转换为 `JudgeScore`
8. 暂停 / 取消：runner 在用例之间暂停，取消后状态为 cancelled
9. ReAct 无结构化计划时 Planning 维度正确 N/A，而不是被期望计划判成 0
10. 标准集 ≥ 50 条且覆盖 normal / abnormal / boundary、smoke 与 RAG/Memory
11. 事实同义写法（`超时|timeout`）与 ASCII 标识符边界匹配（`tr-demo-001` ≠ `tr-demo-0010`）
12. 评审 `fact_coverage` 能识别语义改写，替代子串匹配
13. 闲聊用例多调工具时 `tool_precision` / `tool_selection` 记 0 并产生扣分原因
14. 单个事实缺失时按综合分判定，不再因事实未全覆盖直接 fail
15. CI 用例筛选：`smoke` 标签子集与 `--rerun-failed` 失败回放
16. 业务 Trace 列表、项目成本与 Overview 聚合排除评测 Trace
17. 英文记忆查询通过中英同义词扩展召回中文记忆

---

## 2. 真实端到端评测

标准评测集：**65 条用例**（normal 43 / abnormal 12 / boundary 10；RAG/Memory 15 条，`smoke` 11 条）。历史 Planning v1/v2 运行于扩展前的 5 条版本，ReAct 运行使用 8 条版本，保留作为回归基准。
被测 Agent：Planning Agent / ReAct Agent；模型：`deepseek-chat`；评审模型：独立 `deepseek-chat` 客户端。

### 2.1 运行结果

| 任务 | Agent | 综合分 | 通过率 | 用例 | 平均 / P95 | Token | 成本 |
|---|---|---|---|---|---|---|---|
| planning-real-v1 | Planning | 90.71 | 100% | 5/5 | 8.52s / 13.54s | 48,879 | $0.02107 |
| planning-real-v2 | Planning | 89.84 | 100% | 5/5 | 7.88s / 13.40s | 34,778 | $0.01585 |
| react-rag-memory-v1 | ReAct | **92.31** | 100% | 8/8 | 3.34s / 5.04s | 49,747 | $0.02022 |
| planning-smoke-v3（CI） | Planning | 92.46 | 100% | 2/2 | 7.68s / 8.72s | 8,701 | $0.00433 |
| react-full-v1（优化前） | ReAct | 88.33 | 84.62% | 55/65 | 2.83s / 5.75s | 466,340 | $0.18526 |
| react-full-v2（首批优化后） | ReAct | 93.62 | 98.46% | 64/65 | 2.30s / 4.50s | 407,208 | $0.15982 |
| react-full-v3（最终） | ReAct | **93.82** | **100%** | 65/65 | 2.26s / 4.24s | 420,084 | $0.16663 |

> `planning-smoke-v3` 使用 `scripts/eval_ci.py --tags smoke --limit 2 --no-judge` 验证 CI 门禁；
> 新增 `tool_precision` 后报告正确暴露两例「多余工具调用」扣分，但综合分仍高于阈值。
> 评审模型关闭，因此 `answer_correctness` / `answer_completeness` 为 N/A，不当作 0 分。

### 2.1.1 完整 65 条：优化前后

首轮 10 条失败分为四类，逐项修复后复评：

| 类别 | 失败数 | 修复 |
|---|---|---|
| 评测 Trace 自污染 | 5 | `business_trace_filter()` 按 `metadata.source=evaluation` 排除；业务列表/项目成本/Overview 不再统计评测数据 |
| 工具选择 | 3 | ReAct 默认系统提示明确 `span_query` 用于错误分析；补齐两条缺 `trace_id` 的用例 |
| 跨语言记忆 | 1 | 关键词检索前做中英同义词扩展（`query_aliases.py`） |
| 身份回答 | 1 | 系统提示明确身份回答，并给用例增加 `AgentTrace` 期望事实 |

最终 `react-full-v3` 65/65 通过，综合分 **93.82**，用例均分 95.06 ± 6.16。七维得分：
任务完成 96.55、工具调用 94.06、RAG 77.81、记忆 97.22、性能与成本 92.91、稳定性 100、
规划推理 N/A（ReAct 不产出结构化计划）。

Planning 七维（v2，RAG/Memory 当时无证据）：

| 维度 | v2 | v1 |
|---|---|---|
| 任务完成能力 | 96.0 | 95.1 |
| 工具调用 | 75.0 | 81.3 |
| 规划推理 | 95.5 | 97.4 |
| RAG | N/A | N/A |
| 记忆 | N/A | N/A |
| 性能与成本 | 85.5 | 79.2 |
| 稳定性 | 100.0 | 100.0 |

ReAct + RAG/Memory（8 条）：

| 维度 | 分数 |
|---|---|
| 任务完成能力 | 96.70 |
| 工具调用 | 94.05 |
| 规划推理 | N/A（ReAct 不产出结构化计划） |
| RAG | 77.81 |
| 记忆 | 83.33 |
| 性能与成本 | 93.68 |
| 稳定性 | 100.00 |

- Planning v1/v2 的 RAG/Memory 无期望锚点，正确 N/A，综合分按剩余权重归一化。
- ReAct 8 条运行中 RAG/Memory 有真实证据；Planning N/A 被剔除，`renormalized=true`，综合分 92.31。
- 版本对比（Planning v1/v2）：`comparable=true`，`best_run_id=planning-real-v1`；同数据集、同权重、同阈值。
- 性能与成本对比：v2 比 v1 更快、更省 Token（34,778 vs 48,879）。

### 2.1.1 RAG / Memory 真实验证（ReAct）

| 用例 | 调用工具 | 证据 | 得分 | Trace |
|---|---|---|---|---|
| case-rag-timeout | `knowledge_search` ×2 | 1 条知识命中（kb-timeout / ops-manual） | 94.94 | `eval-bf63e09401e0446a81c1` |
| case-rag-cost | `knowledge_search` ×2 | 3 条知识命中（kb-cost / cost-guide） | 93.72 | `eval-60ea568d92f34e7eafe9` |
| case-memory-payment | `memory_search` ×2 + trace/span 查询 | 2 条记忆命中（含支付/超时） | 83.21 | `eval-8fb31d481f9243cc9c38` |

- RAG 工具返回 `retrieval_mode=keyword_fallback`：当前 SiliconFlow Key 已失效（401），向量检索不可用时回落到 PostgreSQL 真实知识文档的关键词检索（英文词 + 中文双字重叠），仍基于真实文档，不伪造上下文。
- Memory 评测使用关键词召回（整句 ILIKE 不命中时按词/双字重叠排序），记忆记录由 `scripts/seed_eval_memory.py` 写入 demo-project。
- 三个用例均通过 LLM 评审，没有 judge error。

### 2.2 逐用例（v2）

| 用例 | 状态 | 得分 | 判定 | 耗时 | Trace |
|---|---|---|---|---|---|
| case-cost-analysis | completed | 90.83 | 通过 | 5.8s | `eval-208843b64fba4b18884f` |
| case-trace-detail | completed | 90.37 | 通过 | 6.3s | `eval-25f0d92e2e49427f9c26` |
| case-error-analysis | completed | 89.21 | 通过 | 9.7s | `eval-03776052923140a5ae57` |
| case-general-chat | completed | 86.80 | 通过 | 3.1s | `eval-72448576f5db43b8acf4` |
| case-missing-trace | completed | 87.79 | 通过 | 14.3s | `eval-5911e2ebc06a42f09c3f` |

所有 Trace 均可在现有 `/traces/{trace_id}` 打开，包含 LLM/工具 Span 与 Token 用量。

**Trace 时长一致性校验**：另起一个临时单用例任务（已清理）：用例 `duration_ms=6681`，Trace 根 Span `duration_ms=6681`；Trace 内 Token 2,638（仅 Agent），用例 Token 6,366（Agent 2,638 + 评审 3,728）。证明评审调用不会混入被测 Agent 的 Trace 时长与 Token。

### 2.3 发现的真实缺陷与修复

- **v1 运行**：评审模型对 `case-missing-trace`、`case-error-analysis` 返回了扁平数字（如 `correctness: 92`）而不是嵌套对象，导致 `JudgeVerdict` 校验失败。
- **系统行为**：这两条用例的语义指标正确降级为 N/A（不是 0），规则指标继续计算，任务仍完成（90.71）。这正是任务书要求的容错行为。
- **修复**：评审 schema 改为扁平字段（score / confidence / reason 各自独立），代码再转换为内部 `JudgeScore`。
- **v2 运行**：5 条用例全部拿到完整语义评分，无 judge error；证明修复有效。
- **ReAct 规划维度**：首轮 8 条 ReAct 运行把 Planning 判为 0（数据集带期望计划，但 ReAct 不产出结构化计划）；修复为 ReAct 无计划时 Planning N/A，重跑综合分 78.34 → 92.31。

### 2.4 报告与建议

v2 报告由独立评审模型生成 5 条优化建议，包括：

- 针对 `tool_selection` 偏低（50 分）补充工具适用/不适用场景与正反例
- 压缩 Prompt 与工具输出，降低单例 Token
- 排查 P95 长尾，合并可并行的工具调用
- 在最终回答前增加自检，提升 completeness

建议来源标记为 `AI 生成`；若评审模型失败，自动回退为 `规则建议`。

ReAct 8 条运行的最薄弱维度为 RAG（77.81），评审模型生成 5 条建议，围绕知识库覆盖、检索召回与回答忠实度；Planning 维度因 ReAct 不产出结构化计划而 N/A，不参与综合分。

---

## 3. 界面验证

| 截图 | 内容 |
|---|---|
| ![总览](../images/eval-dashboard.png) | KPI、适用维度雷达、最近评测 |
| ![任务列表](../images/eval-tasks.png) | 真实任务、状态、分数、通过率 |
| ![评测报告](../images/eval-report.png) | 七维雷达/进度、统计、AI 建议、逐用例 Trace |
| ![数据集](../images/eval-datasets.png) | 数据集管理、标准集导入、导出 |
| ![用例编辑](../images/eval-dataset-detail.png) | 用例管理、场景/维度/工具/证据锚点（截图为扩展前 5 条版本） |
| ![版本对比](../images/eval-compare.png) | 分组柱状图、维度表、性能成本表、历史趋势（综合分/耗时/成本） |
| ![新建评测](../images/eval-create-task.png) | Agent/版本/模型/权重/评审配置 |
| ![用例编辑弹窗](../images/eval-case-editor.png) | 期望事实/计划/RAG/Memory 证据锚点 |

> 截图在功能验证阶段采集；并行进行的前端 UI/UX 主题升级可能改变最终视觉样式，但页面结构、数据与交互保持一致。

界面验证项：

- 加载 / 空状态 / 错误重试（PageState）
- 任务进度轮询（2.5s）
- N/A 维度在雷达中不绘制、在列表与注释中明确说明
- 图表动画结束后截图（避免把动画中间态误判为 0）
- 移动端沿用既有响应式布局（卡片/表格横向滚动）

---

## 4. 未覆盖 / 已知限制

- **暂停粒度**：用例之间生效，长 LLM 调用不会立即暂停；取消会直接取消 asyncio 任务。
- **RAG/Memory**：标准集已包含 15 条 RAG/Memory 用例；知识库需真实文档，记忆需运行 `scripts/seed_eval_memory.py`。embedding 不可用时知识检索自动回落 PostgreSQL 关键词检索；Memory 评测使用关键词召回。恢复有效 embedding 服务后可切回语义检索。
- **ReAct 规划维度**：ReAct 不暴露结构化计划，Planning 维度按 N/A 处理，不参与综合分。
- **评审模型依赖**：真实运行需要可用的 DeepSeek Key；评审失败会降级为 N/A，不会伪造分数。
- **价格估算**：按环境变量价格估算，未知模型沿用同一价格并标注为估算值。
- **评测 API 鉴权**：当前未接项目 API Key，生产需加登录/权限与项目隔离。
- **进程内 runner**：服务重启会中断进行中的任务并标记 failed；生产可替换为队列 worker。

---

## 5. 结论

- 任务书要求的核心闭环已打通：数据集 → 异步评测 → 规则指标 → 独立 LLM 评审 → 七维报告 → Trace 证据 → 版本对比。
- 所有展示数据来自真实执行；缺失证据严格 N/A，不伪造 0 分。
- 后端 90 项测试、ruff、mypy，前端 tsc、build 全部通过；RAG/Memory 已用真实知识库/记忆记录跑通。
