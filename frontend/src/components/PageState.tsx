import type { ReactNode } from "react";
import { Alert, Button, Card, Col, Empty, Row, Skeleton } from "antd";
import { useI18n } from "../i18n";

export type SkeletonPreset = "overview" | "table" | "detail" | "cards";

export function PageLoading({ rows = 4 }: { rows?: number }) {
  return (
    <div className="page-state">
      <Skeleton active title={false} paragraph={{ rows }} />
    </div>
  );
}

/** 分场景骨架屏：贴合真实页面布局，减少加载时的跳变 */
export function LoadingSkeleton({
  preset = "table",
  rows = 6,
}: {
  preset?: SkeletonPreset;
  rows?: number;
}) {
  if (preset === "overview") {
    return (
      <div className="skeleton-page">
        <Row gutter={[16, 16]}>
          {Array.from({ length: 6 }).map((_, i) => (
            <Col xs={12} sm={8} xl={4} key={i}>
              <Card className="stat-card">
                <Skeleton active title={{ width: "55%" }} paragraph={{ rows: 1 }} />
              </Card>
            </Col>
          ))}
        </Row>
        <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
          <Col xs={24} lg={16}>
            <Card>
              <Skeleton.Node active style={{ width: "100%", height: 260 }} />
            </Card>
          </Col>
          <Col xs={24} lg={8}>
            <Card>
              <Skeleton.Node active style={{ width: "100%", height: 260 }} />
            </Card>
          </Col>
        </Row>
      </div>
    );
  }

  if (preset === "cards") {
    return (
      <div className="skeleton-page">
        <Row gutter={[16, 16]}>
          {Array.from({ length: 4 }).map((_, i) => (
            <Col xs={24} lg={12} key={i}>
              <Card>
                <Skeleton active title={{ width: "30%" }} paragraph={{ rows: 3 }} />
              </Card>
            </Col>
          ))}
        </Row>
      </div>
    );
  }

  if (preset === "detail") {
    return (
      <div className="skeleton-page">
        <div className="page-state">
          <Skeleton active title={{ width: "34%" }} paragraph={{ rows: 2 }} />
        </div>
        <Card>
          <Skeleton active title={false} paragraph={{ rows }} />
        </Card>
      </div>
    );
  }

  return (
    <div className="skeleton-page">
      <Card>
        <Skeleton active title={{ width: "28%" }} paragraph={{ rows }} />
      </Card>
    </div>
  );
}

export function PageError({
  title,
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  const { t } = useI18n();
  return (
    <Alert
      type="error"
      showIcon
      message={title ?? t("加载失败")}
      description={message}
      action={
        onRetry ? (
          <Button size="small" onClick={onRetry}>
            {t("重试")}
          </Button>
        ) : undefined
      }
    />
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="page-state page-state--empty">
      <Empty
        image={Empty.PRESENTED_IMAGE_SIMPLE}
        description={
          <div>
            <div className="page-state__title">{title}</div>
            {description && <div className="page-state__desc">{description}</div>}
          </div>
        }
      >
        {action}
      </Empty>
    </div>
  );
}
