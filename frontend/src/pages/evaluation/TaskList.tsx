import { useEffect, useState } from "react";
import {
  Alert,
  Button,
  Input,
  Popconfirm,
  Progress,
  Select,
  Space,
  Table,
} from "antd";
import {
  DeleteOutlined,
  PlayCircleOutlined,
  PlusOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAsync } from "../../hooks/useAsync";
import { useUrlState } from "../../hooks/useUrlState";
import {
  cancelEvaluationTask,
  deleteEvaluationTask,
  getAgentCatalog,
  listDatasets,
  listEvaluationTasks,
  pauseEvaluationTask,
  resumeEvaluationTask,
  startEvaluationTask,
} from "../../api/evaluation";
import {
  EmptyState,
  LoadingSkeleton,
  PageError,
} from "../../components/PageState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusTag";
import { TimeText } from "../../components/TimeText";
import { useI18n } from "../../i18n";
import type {
  AgentCatalogItem,
  DatasetSummary,
  EvaluationTaskSummary,
} from "../../types/evaluation";
import {
  AGENT_LABELS,
  agentLabel,
  taskStatusOptions,
} from "../../types/evaluation";
import { formatPercent, formatScore, scoreColor } from "./charts";
import { CreateTaskModal } from "./components/CreateTaskModal";

export default function EvaluationTaskList() {
  const navigate = useNavigate();
  const { t } = useI18n();
  const [searchParams, setSearchParams] = useSearchParams();
  const { update } = useUrlState();
  const statusOptions = taskStatusOptions();
  const requestedStatus = searchParams.get("status") ?? "";
  const status = statusOptions.some((item) => item.value === requestedStatus) ? requestedStatus : "";
  const datasetFilter = searchParams.get("dataset_id") || undefined;
  const agentFilter = searchParams.get("agent_kind") || undefined;
  const keyword = searchParams.get("q") ?? "";
  const [createOpen, setCreateOpen] = useState(searchParams.get("create") === "1");
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const {
    data: tasks,
    loading,
    refreshing,
    error,
    reload,
  } = useAsync(
    () =>
      listEvaluationTasks({
        status: status || undefined,
        dataset_id: datasetFilter,
        agent_kind: agentFilter,
        limit: 100,
      }),
    [status, datasetFilter, agentFilter]
  );
  const datasetsState = useAsync<DatasetSummary[]>(listDatasets);
  const agentsState = useAsync<AgentCatalogItem[]>(getAgentCatalog);
  const datasets = datasetsState.data ?? [];
  const agents = agentsState.data ?? [];
  const datasetNames = new Map(datasets.map((item) => [item.dataset_id, item.name]));

  useEffect(() => {
    if (searchParams.get("create") === "1") setCreateOpen(true);
  }, [searchParams]);

  useEffect(() => {
    const active = (tasks ?? []).some((task) =>
      ["queued", "running", "paused"].includes(task.status)
    );
    if (!active) return;
    const timer = window.setInterval(reload, 3000);
    return () => window.clearInterval(timer);
  }, [tasks, reload]);

  const closeCreate = () => {
    setCreateOpen(false);
    if (searchParams.has("create")) {
      const next = new URLSearchParams(searchParams);
      next.delete("create");
      setSearchParams(next, { replace: true });
    }
  };

  const runAction = async (taskId: string, action: () => Promise<unknown>) => {
    setActionError(null);
    setBusyId(taskId);
    try {
      await action();
      reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusyId(null);
    }
  };

  const filtered = (tasks ?? []).filter((task) => {
    const q = keyword.trim().toLowerCase();
    return (
      q === "" ||
      task.name.toLowerCase().includes(q) ||
      task.task_id.toLowerCase().includes(q)
    );
  });

  const columns = [
    {
      title: t("任务"),
      dataIndex: "name",
      key: "name",
      ellipsis: true,
      render: (value: string, record: EvaluationTaskSummary) => (
        <Link to={`/evaluation/tasks/${record.task_id}`}>{value}</Link>
      ),
    },
    {
      title: "Agent",
      key: "agent",
      width: 160,
      render: (_: unknown, record: EvaluationTaskSummary) => (
        <div>
          <div>{agentLabel(record.agent_kind)}</div>
          <div className="muted-inline">
            {record.agent_version} · {record.agent_model}
          </div>
        </div>
      ),
    },
    {
      title: t("数据集"),
      dataIndex: "dataset_id",
      key: "dataset_id",
      width: 120,
      ellipsis: true,
      render: (value: string) => datasetNames.get(value) ?? value,
    },
    {
      title: t("状态"),
      key: "status",
      width: 130,
      render: (_: unknown, record: EvaluationTaskSummary) => (
        <div>
          <StatusBadge status={record.status} />
          {(record.status === "running" || record.status === "queued") && (
            <Progress
              percent={Math.round(record.progress)}
              size="small"
              showInfo={false}
              trailColor="var(--at-track)"
              style={{ marginTop: 4 }}
            />
          )}
        </div>
      ),
    },
    {
      title: t("综合分"),
      dataIndex: "overall_score",
      key: "overall_score",
      width: 80,
      align: "right" as const,
      render: (value: number | null) => (
        <strong style={{ color: scoreColor(value), fontSize: 15 }}>
          {formatScore(value)}
        </strong>
      ),
    },
    {
      title: t("通过率"),
      dataIndex: "pass_rate",
      key: "pass_rate",
      width: 80,
      align: "right" as const,
      render: (value: number | null) => formatPercent(value),
    },
    {
      title: t("用例"),
      key: "cases",
      width: 80,
      align: "right" as const,
      render: (_: unknown, record: EvaluationTaskSummary) =>
        record.completed_cases
          ? `${record.passed_cases}/${record.total_cases}`
          : `0/${record.total_cases}`,
    },
    {
      title: t("创建时间"),
      dataIndex: "created_at",
      key: "created_at",
      width: 100,
      render: (value: string) => <TimeText value={value} />,
    },
    {
      title: t("操作"),
      key: "actions",
      width: 210,
      render: (_: unknown, record: EvaluationTaskSummary) => {
        const busy = busyId === record.task_id;
        return (
          <Space size={4} wrap>
            {["pending", "failed", "cancelled"].includes(record.status) && (
              <Button
                size="small"
                type="link"
                icon={<PlayCircleOutlined />}
                loading={busy}
                onClick={() =>
                  runAction(record.task_id, () =>
                    startEvaluationTask(record.task_id)
                  )
                }
              >
                {t("启动")}
              </Button>
            )}
            {["queued", "running"].includes(record.status) && (
              <Button
                size="small"
                type="link"
                loading={busy}
                onClick={() =>
                  runAction(record.task_id, () =>
                    pauseEvaluationTask(record.task_id)
                  )
                }
              >
                {t("暂停")}
              </Button>
            )}
            {record.status === "paused" && (
              <Button
                size="small"
                type="link"
                loading={busy}
                onClick={() =>
                  runAction(record.task_id, () =>
                    resumeEvaluationTask(record.task_id)
                  )
                }
              >
                {t("恢复")}
              </Button>
            )}
            {["queued", "running", "paused"].includes(record.status) && (
              <Button
                size="small"
                type="link"
                danger
                loading={busy}
                onClick={() =>
                  runAction(record.task_id, () =>
                    cancelEvaluationTask(record.task_id)
                  )
                }
              >
                {t("取消")}
              </Button>
            )}
            {record.status === "completed" && (
              <Button
                size="small"
                type="link"
                onClick={() =>
                  navigate(`/evaluation/tasks/${record.task_id}`)
                }
              >
                {t("报告")}
              </Button>
            )}
            <Popconfirm
              title={t("删除评测任务？")}
              description={t("会同时删除逐用例结果，Trace 证据保留。")}
              onConfirm={() =>
                runAction(record.task_id, () =>
                  deleteEvaluationTask(record.task_id)
                )
              }
            >
              <Button size="small" type="text" danger icon={<DeleteOutlined />} />
            </Popconfirm>
          </Space>
        );
      },
    },
  ];

  if (loading && !tasks) return <LoadingSkeleton preset="table" rows={7} />;
  if (error && !tasks) return <PageError message={error} onRetry={reload} />;

  return (
    <div>
      {error && tasks && <PageError message={error} onRetry={reload} />}
      <PageHeader
        title={t("评测任务")}
        description={t("运行中的任务每 3 秒自动刷新进度；所有操作都会真实调用后端接口。")}
        extra={
          <>
            <Button icon={<ReloadOutlined />} loading={loading || refreshing} onClick={reload}>
              {t("刷新")}
            </Button>
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => setCreateOpen(true)}
            >
              {t("新建评测")}
            </Button>
          </>
        }
      />
      <div className="page-canvas">
      {actionError && (
        <Alert
          type="error"
          showIcon
          message={actionError}
          closable
          onClose={() => setActionError(null)}
          style={{ marginBottom: 12 }}
        />
      )}
      {datasetsState.error && (
        <Alert
          type="warning"
          showIcon
          message={t("数据集列表加载失败")}
          description={datasetsState.error}
          style={{ marginBottom: 12 }}
        />
      )}
      <div className="explorer-toolbar">
        <Input
          allowClear
          placeholder={t("按任务名或 ID 搜索")}
          style={{ width: 240 }}
          value={keyword}
          onChange={(e) => update({ q: e.target.value || undefined })}
        />
        <Select
          style={{ width: 140 }}
          value={status}
          onChange={(value) => update({ status: value || undefined })}
          aria-label={t("任务状态筛选")}
          options={statusOptions}
        />
        <Select
          style={{ width: 190 }}
          allowClear
          placeholder={t("全部数据集")}
          value={datasetFilter}
          onChange={(value) => update({ dataset_id: value })}
          aria-label={t("任务数据集筛选")}
          options={datasets.map((dataset) => ({
            value: dataset.dataset_id,
            label: dataset.name,
          }))}
        />
        <Select
          style={{ width: 190 }}
          allowClear
          placeholder={t("全部 Agent")}
          value={agentFilter}
          onChange={(value) => update({ agent_kind: value })}
          aria-label={t("任务 Agent 筛选")}
          options={(agents.length
            ? agents
            : Object.keys(AGENT_LABELS).map((kind) => ({
                kind,
                label: agentLabel(kind),
                description: "",
                default_tools: [],
                supports_planning: false,
              }))
          ).map((agent) => ({ value: agent.kind, label: agent.label }))}
        />
        <span className="muted-inline tnum">{t("共 {count} 个任务", { count: filtered.length })}</span>
      </div>
      <Table<EvaluationTaskSummary>
        rowKey="task_id"
        columns={columns}
        dataSource={filtered}
        pagination={{
          pageSize: 20,
          showSizeChanger: true,
          showTotal: (total) => t("共 {total} 个任务", { total }),
        }}
        size="small"
        scroll={{ x: 1100 }}
        locale={{ emptyText: <EmptyState title={t("还没有评测任务")} /> }}
      />

      <CreateTaskModal
        open={createOpen}
        onClose={closeCreate}
        onCreated={(taskId) => navigate(`/evaluation/tasks/${taskId}`)}
        datasets={datasets}
        agents={agents}
      />
      </div>
    </div>
  );
}
