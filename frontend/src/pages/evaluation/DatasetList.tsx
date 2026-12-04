import { useState } from "react";
import {
  Alert,
  Button,
  Form,
  Input,
  Modal,
  Popconfirm,
  Space,
  Table,
} from "antd";
import {
  DeleteOutlined,
  DownloadOutlined,
  PlusOutlined,
  ReloadOutlined,
} from "@ant-design/icons";
import { Link, useNavigate } from "react-router-dom";
import { useAsync } from "../../hooks/useAsync";
import {
  createDataset,
  deleteDataset,
  exportDatasetUrl,
  listDatasets,
  seedStandardDataset,
} from "../../api/evaluation";
import {
  EmptyState,
  LoadingSkeleton,
  PageError,
} from "../../components/PageState";
import { PageHeader } from "../../components/PageHeader";
import { TimeText } from "../../components/TimeText";
import type { DatasetSummary } from "../../types/evaluation";

export default function EvaluationDatasetList() {
  const navigate = useNavigate();
  const { data, loading, refreshing, error, reload } = useAsync(listDatasets);
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionInfo, setActionInfo] = useState<string | null>(null);
  const [form] = Form.useForm<{ name: string; description?: string }>();

  const openCreate = () => {
    form.resetFields();
    setCreateOpen(true);
  };

  const submitCreate = async (values: { name: string; description?: string }) => {
    setCreating(true);
    setActionError(null);
    try {
      const dataset = await createDataset(values);
      setCreateOpen(false);
      reload();
      navigate(`/evaluation/datasets/${dataset.dataset_id}`);
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setCreating(false);
    }
  };

  const seed = async () => {
    setActionError(null);
    setActionInfo(null);
    try {
      const dataset = await seedStandardDataset();
      setActionInfo(
        `标准评测集已就绪：${dataset.name}（${dataset.case_count} 条用例）。只导入数据集，不会生成任何评测结果。`
      );
      reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  };

  const remove = async (datasetId: string) => {
    setActionError(null);
    try {
      await deleteDataset(datasetId);
      reload();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    }
  };

  const columns = [
    {
      title: "数据集",
      dataIndex: "name",
      key: "name",
      ellipsis: true,
      render: (value: string, record: DatasetSummary) => (
        <Link to={`/evaluation/datasets/${record.dataset_id}`}>{value}</Link>
      ),
    },
    {
      title: "说明",
      dataIndex: "description",
      key: "description",
      ellipsis: true,
      render: (value: string | null) => value || "-",
    },
    {
      title: "用例数",
      dataIndex: "case_count",
      key: "case_count",
      width: 90,
      align: "right" as const,
    },
    {
      title: "更新时间",
      dataIndex: "updated_at",
      key: "updated_at",
      width: 120,
      render: (value: string) => <TimeText value={value} />,
    },
    {
      title: "操作",
      key: "actions",
      width: 230,
      render: (_: unknown, record: DatasetSummary) => (
        <Space size={0} wrap>
          <Button
            size="small"
            type="link"
            onClick={() => navigate(`/evaluation/datasets/${record.dataset_id}`)}
          >
            编辑
          </Button>
          <Button
            size="small"
            type="link"
            icon={<DownloadOutlined />}
            onClick={() =>
              window.open(exportDatasetUrl(record.dataset_id, "json"), "_blank")
            }
          >
            JSON
          </Button>
          <Button
            size="small"
            type="link"
            icon={<DownloadOutlined />}
            onClick={() =>
              window.open(exportDatasetUrl(record.dataset_id, "csv"), "_blank")
            }
          >
            CSV
          </Button>
          <Popconfirm
            title="删除数据集？"
            description="会同时删除其中的全部用例，已完成的评测结果不受影响。"
            onConfirm={() => remove(record.dataset_id)}
          >
            <Button size="small" type="text" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  if (loading && !data) return <LoadingSkeleton preset="table" rows={6} />;
  if (error && !data) return <PageError message={error} onRetry={reload} />;

  return (
    <div>
      {error && data && <PageError message={error} onRetry={reload} />}
      <PageHeader
        title="评测数据集"
        description="数据集决定评测覆盖面：每条用例可定义期望任务类型、工具、事实、计划与场景类型；导入标准评测集只创建用例，所有结果都必须由真实执行产生。"
        extra={
          <>
            <Button icon={<ReloadOutlined />} loading={loading || refreshing} onClick={reload}>
              刷新
            </Button>
            <Button onClick={seed}>导入标准评测集</Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
              新建数据集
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
      {actionInfo && (
        <Alert
          type="success"
          showIcon
          message={actionInfo}
          closable
          onClose={() => setActionInfo(null)}
          style={{ marginBottom: 12 }}
        />
      )}
      <Table<DatasetSummary>
        rowKey="dataset_id"
        columns={columns}
        dataSource={data ?? []}
        pagination={{ pageSize: 20 }}
        size="small"
        scroll={{ x: 760 }}
        locale={{
          emptyText: (
            <EmptyState
              title="还没有数据集"
              description="新建数据集，或一键导入标准评测集开始评测。"
              action={
                <Space>
                  <Button type="primary" icon={<PlusOutlined />} onClick={openCreate}>
                    新建数据集
                  </Button>
                  <Button onClick={seed}>导入标准评测集</Button>
                </Space>
              }
            />
          ),
        }}
      />

      <Modal
        open={createOpen}
        title="新建评测数据集"
        onCancel={() => setCreateOpen(false)}
        onOk={() => form.submit()}
        confirmLoading={creating}
        okText="创建"
      >
        <Form form={form} layout="vertical" onFinish={submitCreate}>
          <Form.Item
            name="name"
            label="名称"
            rules={[{ required: true, message: "请输入数据集名称" }]}
          >
            <Input placeholder="例如：登录链路回归集" />
          </Form.Item>
          <Form.Item name="description" label="说明">
            <Input.TextArea rows={3} placeholder="这个数据集覆盖什么场景" />
          </Form.Item>
        </Form>
      </Modal>
      </div>
    </div>
  );
}
