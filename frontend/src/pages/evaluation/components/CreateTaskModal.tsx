import { useEffect, useRef, useState } from "react";
import {
  Alert,
  Button,
  Col,
  Divider,
  Form,
  Input,
  InputNumber,
  Modal,
  Row,
  Select,
  Switch,
  Typography,
} from "antd";
import { useProject } from "../../../context/ProjectContext";
import { useI18n } from "../../../i18n";
import {
  createEvaluationTask,
  startEvaluationTask,
} from "../../../api/evaluation";
import type {
  AgentCatalogItem,
  DatasetSummary,
} from "../../../types/evaluation";
import {
  DIMENSION_KEYS,
  DEFAULT_DIMENSION_WEIGHTS,
  dimensionLabel,
  toolOptions,
} from "../../../types/evaluation";

interface CreateTaskForm {
  name: string;
  dataset_id: string;
  agent_kind: string;
  agent_version: string;
  agent_model: string;
  agent_config: Record<string, unknown>;
  tool_names: string[];
  dimension_weights: Record<string, number>;
  pass_threshold: number;
  enable_llm_judge: boolean;
  judge_model: string;
  judge_min_confidence: number;
  case_timeout_seconds: number;
  max_retries: number;
}

const { Text } = Typography;

export function CreateTaskModal({
  open,
  onClose,
  onCreated,
  datasets,
  agents,
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (taskId: string) => void;
  datasets: DatasetSummary[];
  agents: AgentCatalogItem[];
}) {
  const [form] = Form.useForm<CreateTaskForm>();
  const { projectId, projectName, ready, openSettings } = useProject();
  const { t, locale } = useI18n();
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const startNowRef = useRef(false);
  const watchedAgentKind = Form.useWatch("agent_kind", form) as string | undefined;
  const watchedAgentConfig = (Form.useWatch("agent_config", form) ?? {}) as Record<
    string,
    unknown
  >;
  const selectedAgent = agents.find((agent) => agent.kind === watchedAgentKind);
  const visibleConfigFields = (selectedAgent?.config_fields ?? []).filter((field) =>
    Object.entries(field.visible_when ?? {}).every(
      ([key, value]) => watchedAgentConfig[key] === value
    )
  );
  const watchedWeights = Form.useWatch("dimension_weights", form) as
    | Record<string, number>
    | undefined;
  const weightSum = DIMENSION_KEYS.reduce(
    (sum, key) => sum + (Number(watchedWeights?.[key]) || 0),
    0
  );

  useEffect(() => {
    if (!open) return;
    form.setFieldsValue({
      name: t("评测任务 {date}", { date: new Date().toLocaleDateString(locale) }),
      dataset_id: datasets[0]?.dataset_id ?? "",
      agent_kind: "multi_agent",
      agent_version: "v1",
      agent_model: "deepseek-chat",
      agent_config: Object.fromEntries(
        (agents.find((agent) => agent.kind === "multi_agent")?.config_fields ?? [])
          .filter((field) => field.default !== undefined && field.default !== null)
          .map((field) => [field.key, field.default!])
      ),
      tool_names: ["trace_query", "span_query", "cost_analysis"],
      dimension_weights: { ...DEFAULT_DIMENSION_WEIGHTS },
      pass_threshold: 60,
      enable_llm_judge: true,
      judge_model: "deepseek-chat",
      judge_min_confidence: 0.5,
      case_timeout_seconds: 120,
      max_retries: 0,
    });
    setError(null);
  }, [agents, datasets, form, open, t, locale]);

  const submit = (startNow: boolean) => {
    startNowRef.current = startNow;
    form.submit();
  };

  const onFinish = async (values: CreateTaskForm) => {
    setError(null);
    if (!ready || !projectId) {
      setError(t("请先在右上角连接项目并填写 API Key"));
      return;
    }
    const total = DIMENSION_KEYS.reduce(
      (sum, key) => sum + (Number(values.dimension_weights?.[key]) || 0),
      0
    );
    if (Math.abs(total - 100) > 0.01) {
      setError(t("维度权重总和必须为 100，当前为 {total}", { total }));
      return;
    }
    setSubmitting(true);
    try {
      const task = await createEvaluationTask({
        name: values.name,
        project_id: projectId,
        dataset_id: values.dataset_id,
        agent_kind: values.agent_kind,
        agent_version: values.agent_version,
        agent_model: values.agent_model,
        agent_config: values.agent_config,
        tool_names: values.tool_names,
        dimension_weights: values.dimension_weights,
        pass_threshold: values.pass_threshold,
        enable_llm_judge: values.enable_llm_judge,
        judge_model: values.judge_model,
        judge_min_confidence: values.judge_min_confidence,
        case_timeout_seconds: values.case_timeout_seconds,
        max_retries: values.max_retries,
      });
      if (startNowRef.current) {
        await startEvaluationTask(task.task_id);
      }
      onCreated(task.task_id);
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Modal
      open={open}
      title={t("新建评测任务")}
      width={760}
      rootClassName="eval-form-modal"
      onCancel={onClose}
      footer={[
        <Button key="cancel" onClick={onClose}>
          {t("取消")}
        </Button>,
        <Button key="create" onClick={() => submit(false)} loading={submitting}>
          {t("创建")}
        </Button>,
        <Button
          key="start"
          type="primary"
          onClick={() => submit(true)}
          loading={submitting}
          disabled={!ready}
        >
          {t("创建并启动")}
        </Button>,
      ]}
      styles={{ body: { maxHeight: "70vh", overflowY: "auto", paddingTop: 12 } }}
    >
      {!ready && (
        <Alert
          type="warning"
          showIcon
          message={t("需要先连接项目")}
          description={t("评测任务要在真实项目上执行，并写入 Trace 证据。")}
          action={
            <Button size="small" onClick={openSettings}>
              {t("配置连接")}
            </Button>
          }
          style={{ marginBottom: 12 }}
        />
      )}
      {datasets.length === 0 && (
        <Alert
          type="info"
          showIcon
          message={t("还没有评测数据集")}
          description={t("先在「数据集」页创建数据集，或一键导入标准评测集。")}
          style={{ marginBottom: 12 }}
        />
      )}
      {error && (
        <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} />
      )}

      <Form form={form} layout="vertical" onFinish={onFinish}>
        <Divider orientation="left" plain>
          {t("基本信息")}
        </Divider>
        <Row gutter={16}>
          <Col span={12}>
            <Form.Item
              name="name"
              label={t("任务名称")}
              rules={[{ required: true, message: t("请输入任务名称") }]}
            >
              <Input placeholder={t("例如：诊断 Agent v2 回归评测")} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item
              name="dataset_id"
              label={t("评测数据集")}
              rules={[{ required: true, message: t("请选择数据集") }]}
            >
              <Select
                placeholder={t("选择数据集")}
                options={datasets.map((dataset) => ({
                  value: dataset.dataset_id,
                  label: `${dataset.name} (${t("{count} 条", { count: dataset.case_count })})`,
                }))}
              />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="agent_kind" label={t("被测 Agent")} rules={[{ required: true }]}>
              <Select
                options={agents.map((agent) => ({
                  value: agent.kind,
                  label: agent.label,
                }))}
                onChange={(kind: string) => {
                  const config = agents.find((agent) => agent.kind === kind)?.config_fields ?? [];
                  form.setFieldValue(
                    "agent_config",
                    Object.fromEntries(
                      config
                        .filter((field) => field.default !== undefined && field.default !== null)
                        .map((field) => [field.key, field.default!])
                    )
                  );
                }}
              />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="agent_version" label={t("版本标签")} rules={[{ required: true }]}>
              <Input placeholder="v1 / prompt-v2" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="agent_model" label={t("被测模型")} rules={[{ required: true }]}>
              <Input placeholder="deepseek-chat" />
            </Form.Item>
          </Col>
          <Col span={24}>
            <Text type="secondary" style={{ fontSize: 12 }}>
              {t("当前项目：{name}", { name: projectName ?? t("未选择") })}
            </Text>
          </Col>
        </Row>

        <Divider orientation="left" plain>
          {t("被测 Agent 参数")}
        </Divider>
        <Row gutter={16}>
          {visibleConfigFields.map((field) => (
            <Col span={field.type === "text" ? 24 : 12} key={field.key}>
              <Form.Item
                name={["agent_config", field.key]}
                label={field.label}
                extra={field.description}
                valuePropName={field.type === "boolean" ? "checked" : "value"}
              >
                {field.type === "boolean" ? (
                  <Switch />
                ) : field.type === "integer" ? (
                  <InputNumber
                    min={field.minimum ?? undefined}
                    max={field.maximum ?? undefined}
                    precision={0}
                    style={{ width: "100%" }}
                  />
                ) : (
                  <Input.TextArea
                    maxLength={field.max_length ?? undefined}
                    showCount={Boolean(field.max_length)}
                    autoSize={{ minRows: 3, maxRows: 10 }}
                    placeholder={t("留空时使用 Agent 内置提示词")}
                  />
                )}
              </Form.Item>
            </Col>
          ))}
          {visibleConfigFields.length === 0 && (
            <Col span={24}>
              <Text type="secondary">{t("该 Agent 当前没有可调整的运行参数。")}</Text>
            </Col>
          )}
        </Row>

        <Divider orientation="left" plain>
          {t("评分权重")}
        </Divider>
        <Row gutter={[12, 0]}>
          {DIMENSION_KEYS.map((key) => (
            <Col span={8} key={key}>
              <Form.Item
                name={["dimension_weights", key]}
                label={dimensionLabel(key)}
              >
                <InputNumber min={0} max={100} style={{ width: "100%" }} />
              </Form.Item>
            </Col>
          ))}
        </Row>
        <Text
          style={{ fontSize: 12 }}
          type={Math.abs(weightSum - 100) <= 0.01 ? "secondary" : "danger"}
        >
          {t("权重合计：{sum} / 100", { sum: weightSum.toFixed(0) })}
          {Math.abs(weightSum - 100) > 0.01 ? ` ${t("（必须为 100）")}` : ""}
        </Text>

        <Divider orientation="left" plain>
          {t("评审与执行")}
        </Divider>
        <Row gutter={16}>
          <Col span={8}>
            <Form.Item name="enable_llm_judge" label={t("LLM 评审")} valuePropName="checked">
              <Switch />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="judge_model" label={t("评审模型")}>
              <Input placeholder="deepseek-chat" />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="judge_min_confidence" label={t("最低置信度")}>
              <InputNumber min={0} max={1} step={0.05} style={{ width: "100%" }} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="pass_threshold" label={t("及格阈值")}>
              <InputNumber min={0} max={100} style={{ width: "100%" }} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="case_timeout_seconds" label={t("单用例超时（秒）")}>
              <InputNumber min={5} max={1800} style={{ width: "100%" }} />
            </Form.Item>
          </Col>
          <Col span={8}>
            <Form.Item name="max_retries" label={t("失败重试次数")}>
              <InputNumber min={0} max={3} style={{ width: "100%" }} />
            </Form.Item>
          </Col>
        </Row>

        <Divider orientation="left" plain>
          {t("工具")}
        </Divider>
        <Form.Item name="tool_names" label={t("允许 Agent 使用的工具")}>
          <Select mode="multiple" options={toolOptions()} />
        </Form.Item>
        <Text type="secondary" style={{ fontSize: 12 }}>
          {t("knowledge_search / memory_search 需要 Qdrant、Embedding 或记忆库可用；不可用时对应维度会标记为 N/A，不会伪造分数。")}
        </Text>
      </Form>
    </Modal>
  );
}
