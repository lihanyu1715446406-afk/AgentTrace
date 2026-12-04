# Agent 流程优化与消融评测

本文记录 2026-12-04 AgentTrace 诊断链路整合。回归测试使用假模型；真实架构效果需要显式执行消融评测后再下结论。

## 一次诊断的执行流程

`POST /diagnose?project_id=...` 先通过项目 API Key 鉴权，再在该项目范围内执行。流程由 `DiagnosisService` 负责：

1. 可选预取知识文档和项目历史记忆，将引用作为上下文提供给专业分析角色。
2. Supervisor 抽取用户意图并分配 Trace、错误、成本分析角色。
3. 当前轮内相同只读工具调用合并为一次，多个分析角色共享真实取数结果。
4. Report Agent 汇总报告和证据 ID，明确部分失败与分页证据覆盖范围。
5. Reflector 检查分析结论及最终报告；缺证据时可按请求上限重新分析。
6. 请求 Token、模型调用、模型超时和总耗时均有配置上限；反思或重分析耗尽预算时保留已有报告并提示未复核。

RAG 和 Memory 是参考资料，不是当前 Trace 事实。复核提示要求当前事实必须由本次 Trace/Span/成本查询支撑。知识与历史召回为空或依赖不可用会产生显式警告。只有用户选择“复核通过后保存”，且所有声明均被支持、没有分析失败或不完整证据时，才写入项目情景记忆；原始报告不自动持久化。

诊断接口现在要求 `project_id` 和 `X-API-Key`。前端使用已选项目凭据；本地历史按项目分开，项目切换时会使未完成响应失效。

## 执行预算

配置项包括 `MAX_MODEL_CALLS`、`MAX_DIAGNOSIS_TOKENS`、`MODEL_MAX_OUTPUT_TOKENS`、`MODEL_TIMEOUT_SECONDS`、`MODEL_MAX_RETRIES`、`MAX_EXECUTION_SECONDS` 与 `MAX_REFLECTION_ROUNDS`。嵌套 Agent 共享一次请求的 `ExecutionBudget`。模型回调在并行请求前预留提示字节、最大输出和协议余量；模型完成后优先按供应商 token usage 结算。

Token 预算在供应商不报告用量时使用保守字节估算，因此是应用侧资源上限，不是供应商账单的精确保证。SDK 同步接口使用异步执行器；不要在已运行的 asyncio 事件循环中调用同步 `run()`。

## Planning 依赖和重规划

计划器提示使用当前注册工具及其参数 schema，拒绝超出配置步骤上限或重复步骤 ID 的计划。步骤参数可使用 JSON 路径引用前序成功步骤的输出，例如 `{"$ref":"1.traces.0.trace_id"}`。解析不使用 `eval`，引用限制在当前轮已成功步骤。

失败时重规划上下文包括失败步骤、所有已完成结果和原计划剩余步骤；重试耗尽后停止后续依赖步骤，避免用缺失前置数据继续取数。

## RAG 与 Memory 的可靠性

知识检索并行获取向量与 PostgreSQL 词面结果，向量低分会被拒绝，双路结果使用 RRF 合并。关键词检索基于实际命中的文档，逐个切分文档正文并按相关度保留片段，避免固定只查最新 200 篇或总是返回文首。`last_mode` 使用 ContextVar，避免并发请求读错检索模式。

知识发布为版本切换：先生成确定性版本 ID 并写完 Qdrant 新点，成功后才在 PostgreSQL 切换活动版本。检索只接纳与 PostgreSQL 活动版本一致的点；旧点清理失败不会污染可见结果，重试可幂等完成。`metadata._index_version`、切块大小与重叠量由系统维护。

长期记忆以 PostgreSQL 为正文真源。向量不可用或索引失败时，写入仍成功、召回回到关键词路径，并将状态标为 pending。依赖恢复后可调用 `MemoryManager.reindex(project_id)` 分页重建索引。过期或跨项目向量命中会重新核对当前 PostgreSQL 记录和内容哈希后丢弃。

## 架构消融

`scripts/eval_ablation.py` 默认只输出评测计划。用真实模型执行需先启动 PostgreSQL、Qdrant 并准备 demo 项目/知识和记忆，然后显式传 `--execute`。示例：

```powershell
uv run python scripts/eval_ablation.py --project demo-project --tags smoke --limit 4 --repeats 3 --seed 42 --execute --output-dir artifacts/ablation/run-001
```

脚本交错随机调度固定工作流、ReAct、Planning、Multi-Agent、接入 RAG/Memory 的诊断管线和带 Reflection 的管线，保存逐用例原始证据、模型调用/token/成本、各指标适用样本数、重复运行标准差、配对指标差值及输入源/实现指纹。`--no-judge` 可降低费用，但语义评分维度会显示不可用。

仅在相同 repeat 和 case 两边指标都适用时才计算配对差值；Planning/N/A 不能按 0 或满分处理。输入数据在开始和结束间变化时命令返回退出码 2。随机种子可复现调度顺序，但温度为 0 也不代表供应商推理完全确定。评测结果未运行前不得宣称 Multi-Agent 更好；小样本差值与模型供应商变更也需要谨慎解释。

## 仍需真实环境验证的项目

- 本轮没有实际调用线上 LLM、Embedding 或 Qdrant；关键词/版本一致性路径用隔离数据库和 Qdrant 内存客户端验证。
- 应运行至少三个交错重复批次，查看各架构的延迟/token/成本、错误率和同一批适用指标，再决定默认架构。
- Evaluation Runner 仍是单进程内存后台任务；服务重启会标记任务中断，不会从上次用例续跑。
- 知识索引发布使用 PostgreSQL advisory lock，但不同数据库与 Qdrant 没有分布式事务；活动版本筛选保障正确可见，遗留孤儿点仍需要后续维护清理。

## 验证

- 后端：完整 pytest、Ruff 和 mypy。
- 前端：`npx tsc --noEmit` 与 `npm run build`。
- 消融脚本：默认计划命令不调用外部模型。
