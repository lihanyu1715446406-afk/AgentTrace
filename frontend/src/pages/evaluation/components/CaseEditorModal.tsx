import { useEffect, useState } from "react";
import {
  Alert,
  Col,
  Divider,
  Form,
  Input,
  Modal,
  Row,
  Select,
  Switch,
} from "antd";
import { createCase, updateCase } from "../../../api/evaluation";
import { useI18n } from "../../../i18n";
import type {
  EvaluationCase,
  EvaluationCaseInput,
  ExpectedToolCall,
} from "../../../types/evaluation";
import {
  DIMENSION_KEYS,
  SCENARIO_LABELS,
  dimensionLabel,
  scenarioLabel,
  toolOptions,
} from "../../../types/evaluation";

interface CaseFormValues {
  case_id?: string;
  query: string;
  expected_output?: string;
  golden_answer?: string;
  expected_task_type?: string;
  expected_tool_names?: string[];
  expected_tool_args?: string;
  expected_facts?: string[];
  expected_plan_steps?: string[];
  expected_document_ids?: string[];
  expected_sources?: string[];
  expected_memory_keywords?: string[];
  dimension_tags?: string[];
  tags?: string[];
  scenario_type?: string;
  enabled?: boolean;
}

const TASK_TYPE_OPTIONS = [
  { value: "trace_analysis", label: "trace_analysis" },
  { value: "error_analysis", label: "error_analysis" },
  { value: "cost_analysis", label: "cost_analysis" },
  { value: "general", label: "general" },
];

export function CaseEditorModal({
  open,
  datasetId,
  caseData,
  onClose,
  onSaved,
}: {
  open: boolean;
  datasetId: string;
  caseData: EvaluationCase | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form] = Form.useForm<CaseFormValues>();
  const { t } = useI18n();
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const editing = Boolean(caseData);

  useEffect(() => {
    if (!open) return;
    setError(null);
    form.setFieldsValue({
      case_id: caseData?.case_id,
      query: caseData?.query ?? "",
      expected_output: caseData?.expected_output ?? "",
      golden_answer: caseData?.golden_answer ?? "",
      expected_task_type: caseData?.expected_task_type ?? undefined,
      expected_tool_names: caseData?.expected_tool_names ?? [],
      expected_tool_args: JSON.stringify(
        caseData?.expected_tool_args ?? [],
        null,
        2
      ),
      expected_facts: caseData?.expected_facts ?? [],
      expected_plan_steps: caseData?.expected_plan_steps ?? [],
      expected_document_ids: caseData?.expected_document_ids ?? [],
      expected_sources: caseData?.expected_sources ?? [],
      expected_memory_keywords: caseData?.expected_memory_keywords ?? [],
      dimension_tags: caseData?.dimension_tags ?? [],
      tags: caseData?.tags ?? [],
      scenario_type: caseData?.scenario_type ?? "normal",
      enabled: caseData?.enabled ?? true,
    });
  }, [caseData, form, open]);

  const onFinish = async (values: CaseFormValues) => {
    setError(null);
    let toolArgs: ExpectedToolCall[] = [];
    const rawArgs = values.expected_tool_args?.trim();
    if (rawArgs) {
      try {
        const parsed = JSON.parse(rawArgs) as unknown;
        if (!Array.isArray(parsed)) throw new Error(t("必须是数组"));
        toolArgs = parsed as ExpectedToolCall[];
      } catch (e) {
        setError(
          t(
            '期望工具参数必须是 JSON 数组，格式：[{"tool_name":"trace_query","required_args":{"trace_id":"tr-001"}}]。{detail}',
            { detail: e instanceof Error ? e.message : "" }
          )
        );
        return;
      }
    }
    const body: EvaluationCaseInput = {
      case_id: values.case_id?.trim() || undefined,
      query: values.query.trim(),
      expected_output: values.expected_output?.trim() || null,
      golden_answer: values.golden_answer?.trim() || null,
      expected_task_type: values.expected_task_type || null,
      expected_tool_names: values.expected_tool_names ?? [],
      expected_tool_args: toolArgs,
      expected_facts: values.expected_facts ?? [],
      expected_plan_steps: values.expected_plan_steps ?? [],
      expected_document_ids: values.expected_document_ids ?? [],
      expected_sources: values.expected_sources ?? [],
      expected_memory_keywords: values.expected_memory_keywords ?? [],
      dimension_tags: values.dimension_tags ?? [],
      tags: values.tags ?? [],
      scenario_type: values.scenario_type ?? "normal",
      enabled: values.enabled ?? true,
    };
    setSaving(true);
    try {
      if (editing && caseData) {
        await updateCase(datasetId, caseData.case_id, body);
      } else {
        await createCase(datasetId, body);
      }
      onSaved();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      title={editing ? t("编辑用例 · {id}", { id: caseData?.case_id ?? "" }) : t("新增用例")}
      width={780}
      rootClassName="eval-form-modal"
      onCancel={onClose}
      onOk={() => form.submit()}
      confirmLoading={saving}
      okText={t("保存")}
      styles={{ body: { maxHeight: "72vh", overflowY: "auto", paddingTop: 12 } }}
    >
      {error && (
        <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} />
      )}
      <Form form={form} layout="vertical" onFinish={onFinish}>
        <Row gutter={16}>
          <Col span={10}>
            <Form.Item
              name="case_id"
              label={t("用例 ID")}
              tooltip={t("留空自动生成；创建后不可修改")}
            >
              <Input disabled={editing} placeholder={t("留空自动生成")} />
            </Form.Item>
          </Col>
          <Col span={7}>
            <Form.Item name="scenario_type" label={t("场景类型")}>
              <Select
                options={Object.keys(SCENARIO_LABELS).map((value) => ({
                  value,
                  label: scenarioLabel(value),
                }))}
              />
            </Form.Item>
          </Col>
          <Col span={7}>
            <Form.Item name="enabled" label={t("启用")} valuePropName="checked">
              <Switch />
            </Form.Item>
          </Col>
        </Row>
        <Form.Item
          name="query"
          label={t("输入")}
          rules={[{ required: true, message: t("请输入测试问题") }]}
        >
          <Input.TextArea rows={2} placeholder={t("用户会问 Agent 什么")} />
        </Form.Item>
        <Row gutter={16}>
          <Col span={12}>
            <Form.Item name="expected_output" label={t("期望输出（简述）")}>
              <Input.TextArea rows={2} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item name="golden_answer" label={t("黄金答案（供评审参考）")}>
              <Input.TextArea rows={2} />
            </Form.Item>
          </Col>
        </Row>
        <Row gutter={16}>
          <Col span={8}>
            <Form.Item name="expected_task_type" label={t("期望任务类型")}>
              <Select allowClear options={TASK_TYPE_OPTIONS} placeholder={t("可选")} />
            </Form.Item>
          </Col>
          <Col span={16}>
            <Form.Item name="expected_tool_names" label={t("期望工具")}>
              <Select mode="tags" options={toolOptions()} placeholder={t("可选")} />
            </Form.Item>
          </Col>
        </Row>

        <Divider orientation="left" plain>
          {t("确定性证据锚点（可选）")}
        </Divider>
        <Row gutter={16}>
          <Col span={12}>
            <Form.Item name="expected_facts" label={t("关键事实")}>
              <Select mode="tags" placeholder={t("答案中应出现的关键词")} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item name="expected_plan_steps" label={t("期望计划步骤")}>
              <Select mode="tags" placeholder={t("例如 trace_query")} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item name="expected_document_ids" label={t("期望 RAG 文档 ID")}>
              <Select mode="tags" placeholder={t("用于 Recall@K")} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item name="expected_sources" label={t("期望 RAG 来源")}>
              <Select mode="tags" placeholder={t("用于 Recall@K")} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item name="expected_memory_keywords" label={t("期望记忆关键词")}>
              <Select mode="tags" placeholder={t("用于记忆召回率")} />
            </Form.Item>
          </Col>
          <Col span={12}>
            <Form.Item name="tags" label={t("自由标签")}>
              <Select mode="tags" placeholder={t("例如 regression / smoke")} />
            </Form.Item>
          </Col>
        </Row>
        <Form.Item name="dimension_tags" label={t("重点评测维度")}>
          <Select
            mode="multiple"
            options={DIMENSION_KEYS.map((key) => ({
              value: key,
              label: dimensionLabel(key),
            }))}
          />
        </Form.Item>
        <Form.Item
          name="expected_tool_args"
          label={t("期望工具参数（JSON 数组）")}
          tooltip={t("用于工具参数正确率；required_args 里的键必须出现在实际调用参数中")}
        >
          <Input.TextArea
            rows={4}
            className="mono-input"
            placeholder='[{"tool_name":"trace_query","required_args":{"trace_id":"tr-demo-001"}}]'
          />
        </Form.Item>
      </Form>
    </Modal>
  );
}
