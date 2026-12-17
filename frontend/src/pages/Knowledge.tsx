import { SoftTag as Tag } from "../components/SoftTag";
import { useMemo, useState } from "react";
import { Button, Input, Select, Space, Table, Tooltip } from "antd";
import { CopyOutlined, ReloadOutlined, SearchOutlined } from "@ant-design/icons";
import { useAsync } from "../hooks/useAsync";
import { apiGet } from "../api/client";
import {
  EmptyState,
  LoadingSkeleton,
  PageError,
} from "../components/PageState";
import { PageHeader } from "../components/PageHeader";
import { TimeText } from "../components/TimeText";
import { useToast } from "../components/ToastNotification";
import { useI18n } from "../i18n";
import type { KnowledgeDocumentRead } from "../types";

export default function Knowledge() {
  const { message } = useToast();
  const { t, locale } = useI18n();
  const { data, loading, refreshing, error, reload } = useAsync<KnowledgeDocumentRead[]>(() =>
    apiGet<KnowledgeDocumentRead[]>("/knowledge")
  );
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<string>("all");

  const documents = data ?? [];
  const typeOptions = useMemo(() => {
    const types = Array.from(
      new Set(documents.map((doc) => doc.document_type).filter(Boolean))
    ).sort();
    return [
      { value: "all", label: t("全部类型") },
      ...types.map((type) => ({ value: type, label: type })),
    ];
  }, [documents, t]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return documents.filter((doc) => {
      const matchesType = typeFilter === "all" || doc.document_type === typeFilter;
      if (!matchesType) return false;
      if (!q) return true;
      return (
        doc.title.toLowerCase().includes(q) ||
        doc.document_id.toLowerCase().includes(q) ||
        doc.source.toLowerCase().includes(q)
      );
    });
  }, [documents, search, typeFilter]);

  const copyId = async (id: string) => {
    try {
      await navigator.clipboard.writeText(id);
      message.success(t("已复制文档 ID"));
    } catch {
      message.error(t("复制失败，请手动选中复制"));
    }
  };

  if (loading && !data) return <LoadingSkeleton preset="table" rows={6} />;
  if (error && !data) return <PageError message={error} onRetry={reload} />;

  const columns = [
    {
      title: t("文档 ID"),
      dataIndex: "document_id",
      key: "document_id",
      width: 220,
      render: (v: string) => (
        <div className="id-cell">
          <span className="id-cell__text mono tnum" title={v}>
            {v}
          </span>
          <Tooltip title={t("复制文档 ID")}>
            <Button
              type="text"
              size="small"
              className="copy-btn"
              icon={<CopyOutlined />}
              aria-label={t("复制文档 ID {id}", { id: v })}
              onClick={() => void copyId(v)}
            />
          </Tooltip>
        </div>
      ),
    },
    { title: t("标题"), dataIndex: "title", key: "title", ellipsis: true },
    { title: t("来源"), dataIndex: "source", key: "source", ellipsis: true, width: 180 },
    {
      title: t("类型"),
      dataIndex: "document_type",
      key: "document_type",
      width: 130,
      render: (type: string) => <Tag>{type}</Tag>,
    },
    {
      title: t("入库时间"),
      dataIndex: "created_at",
      key: "created_at",
      width: 130,
      render: (v: string) => <TimeText value={v} />,
    },
  ];

  return (
    <div>
      {error && data && <PageError message={error} onRetry={reload} />}
      <PageHeader
        title={t("知识库")}
        description={t("RAG 检索使用的只读文档列表；搜索与类型筛选均在前端完成。")}
        extra={
          <Button icon={<ReloadOutlined />} loading={loading || refreshing} onClick={reload}>
            {t("刷新")}
          </Button>
        }
      >
        <div className="knowledge-summary">
          <span className="tnum">
            {t("共 {count} 篇文档", {
              count: new Intl.NumberFormat(locale).format(documents.length),
            })}
          </span>
          <span className="knowledge-summary__sep" aria-hidden />
          <span className="tnum">
            {t("类型 {count} 种", { count: Math.max(typeOptions.length - 1, 0) })}
          </span>
        </div>
      </PageHeader>

      <div className="page-canvas">
        <div className="explorer-toolbar">
          <Input
            allowClear
            prefix={<SearchOutlined style={{ color: "var(--at-muted)" }} />}
            placeholder={t("按标题、文档 ID 或来源搜索")}
            className="explorer-toolbar__search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <Select
            style={{ width: 160 }}
            value={typeFilter}
            onChange={setTypeFilter}
            options={typeOptions}
            aria-label={t("按文档类型筛选")}
          />
          <span className="muted-inline tnum">
            {t("匹配 {count} 条", { count: filtered.length })}
            {filtered.length !== documents.length
              ? ` ${t("（全部 {count} 条）", { count: documents.length })}`
              : ""}
          </span>
        </div>

        <Table<KnowledgeDocumentRead>
          rowKey="document_id"
          columns={columns}
          dataSource={filtered}
          pagination={{ pageSize: 20, showTotal: (total) => t("共 {total} 条", { total }) }}
          size="small"
          scroll={{ x: 760 }}
          locale={{
            emptyText: (
              <EmptyState
                title={documents.length > 0 ? t("没有匹配的文档") : t("知识库还是空的")}
                description={
                  documents.length > 0
                    ? t("试试清空搜索条件或切换文档类型。")
                    : t("通过后端入库接口写入文档后，这里会显示可检索的知识条目。")
                }
              />
            ),
          }}
        />
      </div>
    </div>
  );
}
