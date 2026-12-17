import { SoftTag as Tag } from "../../components/SoftTag";
import { PageHeader } from "../../components/PageHeader";
import { useState } from "react";
import {
  Alert,
  Button,
  Col,
  Input,
  Modal,
  Popconfirm,
  Row,
  Select,
  Space,
  Table,
} from "antd";
import {
  ArrowLeftOutlined,
  DeleteOutlined,
  DownloadOutlined,
  ImportOutlined,
  PlusOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import { useNavigate, useParams } from "react-router-dom";
import { useAsync } from "../../hooks/useAsync";
import {
  deleteCase,
  deleteDataset,
  exportDataset,
  getDataset,
  importCases,
} from "../../api/evaluation";
import {
  EmptyState,
  LoadingSkeleton,
  PageError,
} from "../../components/PageState";
import { useI18n } from "../../i18n";
import type {
  DatasetImportResult,
  EvaluationCase,
} from "../../types/evaluation";
import {
  dimensionLabel,
  scenarioLabel,
} from "../../types/evaluation";
import { CaseEditorModal } from "./components/CaseEditorModal";

const JSON_EXAMPLE = `[
  {
    "case_id": "case-trace-001",
    "query": "__QUERY__",
    "expected_task_type": "trace_analysis",
    "expected_tool_names": ["trace_query"],
    "expected_facts": ["tr-demo-001"],
    "scenario_type": "normal"
  }
]`;

export default function EvaluationDatasetDetail() {
  const { datasetId = "" } = useParams();
  const navigate = useNavigate();
  const { t } = useI18n();
  const jsonExample = JSON_EXAMPLE.replace(
    "__QUERY__",
    t("查询 trace tr-demo-001 的详情")
  );
  const { data, loading, refreshing, error, reload } = useAsync(
    () => getDataset(datasetId),
    [datasetId]
  );
  const [caseOpen, setCaseOpen] = useState(false);
  const [editingCase, setEditingCase] = useState<EvaluationCase | null>(null);
  const [keyword, setKeyword] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);
  const [importOpen, setImportOpen] = useState(false);
  const [importFormat, setImportFormat] = useState<"json" | "csv">("json");
  const [importContent, setImportContent] = useState("");
  const [importMode, setImportMode] = useState<"upsert" | "append">("upsert");
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<DatasetImportResult | null>(null);

  if (loading && !data) return <LoadingSkeleton preset="detail" rows={8} />;
  if (error && !data) return <PageError message={error} onRetry={reload} />;
  if (!data) return null;

  const filteredCases = data.cases.filter((item) => {
    const q = keyword.trim().toLowerCase();
    return (
      q === "" ||
      item.case_id.toLowerCase().includes(q) ||
      item.query.toLowerCase().includes(q)
    );
  });

  const openCreateCase = () => {
    setEditingCase(null);
    setCaseOpen(true);
  };

  const openEditCase = (caseData: EvaluationCase) => {
    setEditingCase(caseData);
    setCaseOpen(true);
  };

  const removeCase = async (caseId: string) => {
    setActionError(null);
    try {
      await deleteCase(datasetId, caseId);
      reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  };

  const runImport = async () => {
    if (!importContent.trim()) return;
    setImporting(true);
    setImportResult(null);
    setActionError(null);
    try {
      const result = await importCases(datasetId, {
        format: importFormat,
        content: importContent,
        mode: importMode,
      });
      setImportResult(result);
      reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setImporting(false);
    }
  };

  const removeDataset = async () => {
    setActionError(null);
    try {
      await deleteDataset(datasetId);
      navigate("/evaluation/datasets");
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  };

  const caseColumns = [
    {
      title: t("用例 ID"),
      dataIndex: "case_id",
      key: "case_id",
      width: 170,
      ellipsis: true,
    },
    {
      title: t("输入"),
      dataIndex: "query",
      key: "query",
      ellipsis: true,
    },
    {
      title: t("场景"),
      dataIndex: "scenario_type",
      key: "scenario_type",
      width: 100,
      render: (value: string) => (
        <Tag color={value === "abnormal" ? "red" : value === "boundary" ? "gold" : "green"}>
          {scenarioLabel(value)}
        </Tag>
      ),
    },
    {
      title: t("评测维度"),
      dataIndex: "dimension_tags",
      key: "dimension_tags",
      width: 200,
      render: (values: string[]) =>
        values.length
          ? values.map((value) => (
              <Tag key={value}>
                {dimensionLabel(value)}
              </Tag>
            ))
          : "-",
    },
    {
      title: t("期望工具"),
      dataIndex: "expected_tool_names",
      key: "expected_tool_names",
      width: 180,
      render: (values: string[]) =>
        values.length
          ? values.map((value) => <Tag key={value}>{value}</Tag>)
          : "-",
    },
    {
      title: t("启用"),
      dataIndex: "enabled",
      key: "enabled",
      width: 70,
      render: (value: boolean) => (
        <Tag color={value ? "green" : "default"}>{value ? t("是") : t("否")}</Tag>
      ),
    },
    {
      title: t("操作"),
      key: "actions",
      width: 120,
      render: (_: unknown, record: EvaluationCase) => (
        <Space size={0}>
          <Button size="small" type="link" onClick={() => openEditCase(record)}>
            {t("编辑")}
          </Button>
          <Popconfirm
            title={t("删除该用例？")}
            onConfirm={() => removeCase(record.case_id)}
          >
            <Button size="small" type="text" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  return (
    <div className="page-canvas">
      {error && data && <PageError message={error} onRetry={reload} />}
      <PageHeader
        title={
          <Space wrap>
            <Button
              size="small"
              type="text"
              icon={<ArrowLeftOutlined />}
              onClick={() => navigate("/evaluation/datasets")}
            >
              {t("返回")}
            </Button>
            <span>{data.dataset.name}</span>
            <Tag>{t("{count} 条用例", { count: data.dataset.case_count })}</Tag>
          </Space>
        }
        extra={
          <Space wrap>
            <Button
              icon={<ReloadOutlined />}
              loading={loading || refreshing}
              onClick={reload}
            >
              {t("刷新")}
            </Button>
            <Button
              icon={<ImportOutlined />}
              onClick={() => setImportOpen(true)}
            >
              {t("导入")}
            </Button>
            <Button
              icon={<DownloadOutlined />}
              onClick={() =>
                void exportDataset(datasetId, "json")
              }
            >
              JSON
            </Button>
            <Button
              icon={<DownloadOutlined />}
              onClick={() =>
                void exportDataset(datasetId, "csv")
              }
            >
              CSV
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreateCase}>
              {t("新增用例")}
            </Button>
            <Popconfirm
              title={t("删除整个数据集？")}
              description={t("会删除全部用例；已完成的评测结果保留。")}
              onConfirm={removeDataset}
            >
              <Button danger type="text" icon={<DeleteOutlined />} />
            </Popconfirm>
          </Space>
        }
      />
        <p className="muted-inline" style={{ marginTop: 0 }}>
          {data.dataset.description || t("暂无说明")}
        </p>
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
        <div className="explorer-toolbar">
          <Input
            allowClear
            placeholder={t("按用例 ID 或输入搜索")}
            style={{ width: 280 }}
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
          />
          <span className="muted-inline tnum">{t("共 {count} 条用例", { count: filteredCases.length })}</span>
        </div>
        <Table<EvaluationCase>
          rowKey="case_id"
          columns={caseColumns}
          dataSource={filteredCases}
          pagination={{ pageSize: 20 }}
          size="small"
          scroll={{ x: 1000 }}
          locale={{
            emptyText: (
              <EmptyState
                title={t("还没有用例")}
                description={t("手动新增用例，或通过「导入」批量粘贴 JSON / CSV。")}
                action={
                  <Space>
                    <Button type="primary" icon={<PlusOutlined />} onClick={openCreateCase}>
                      {t("新增用例")}
                    </Button>
                    <Button
                      icon={<ImportOutlined />}
                      onClick={() => setImportOpen(true)}
                    >
                      {t("导入用例")}
                    </Button>
                  </Space>
                }
              />
            ),
          }}
        />


      <CaseEditorModal
        open={caseOpen}
        datasetId={datasetId}
        caseData={editingCase}
        onClose={() => setCaseOpen(false)}
        onSaved={reload}
      />

      <Modal
        open={importOpen}
        title={t("导入用例")}
        width={720}
        onCancel={() => setImportOpen(false)}
        onOk={runImport}
        okText={t("开始导入")}
        confirmLoading={importing}
      >
        {actionError && (
          <Alert
            type="error"
            showIcon
            message={actionError}
            style={{ marginBottom: 12 }}
          />
        )}
        {importResult && (
          <Alert
            type={importResult.errors.length ? "warning" : "success"}
            showIcon
            message={t("导入完成：新增 {created}，更新 {updated}，跳过 {skipped}", {
              created: importResult.created,
              updated: importResult.updated,
              skipped: importResult.skipped,
            })}
            description={
              importResult.errors.length ? (
                <ul className="plain-list">
                  {importResult.errors.slice(0, 8).map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              ) : undefined
            }
            style={{ marginBottom: 12 }}
          />
        )}
        <Row gutter={12}>
          <Col span={8}>
            <div className="field-label">{t("格式")}</div>
            <Select
              style={{ width: "100%" }}
              value={importFormat}
              onChange={(value) => setImportFormat(value as "json" | "csv")}
              options={[
                { value: "json", label: "JSON" },
                { value: "csv", label: "CSV" },
              ]}
            />
          </Col>
          <Col span={8}>
            <div className="field-label">{t("导入模式")}</div>
            <Select
              style={{ width: "100%" }}
              value={importMode}
              onChange={(value) =>
                setImportMode(value as "upsert" | "append")
              }
              options={[
                { value: "upsert", label: t("按 case_id 更新/新增") },
                { value: "append", label: t("仅追加新用例") },
              ]}
            />
          </Col>
          <Col span={8}>
            <div className="field-label">{t("示例")}</div>
            <Button
              onClick={() => {
                setImportFormat("json");
                setImportContent(jsonExample);
              }}
            >
              {t("填入 JSON 示例")}
            </Button>
          </Col>
        </Row>
        <div className="field-label">{t("内容")}</div>
        <Input.TextArea
          rows={12}
          className="mono-input"
          value={importContent}
          onChange={(e) => setImportContent(e.target.value)}
          placeholder={
            importFormat === "json"
              ? t("JSON 数组，或 {\"cases\":[...]}")
              : t("CSV 表头：case_id,query,expected_task_type,expected_tool_names,expected_facts,scenario_type,...")
          }
        />
      </Modal>
    </div>
  );
}
