import type { ReactNode } from "react";

export interface PageHeaderProps {
  title: ReactNode;
  description?: ReactNode;
  /** 右侧操作区：刷新、新建、筛选器等 */
  extra?: ReactNode;
  /** 标题下方的补充内容（统计摘要等） */
  children?: ReactNode;
}

/** 页面级标题区：主标题 + 说明 + 右侧操作，替代各页零散的头部布局 */
export function PageHeader({ title, description, extra, children }: PageHeaderProps) {
  return (
    <div className="page-header">
      <div className="page-header__main">
        <h2 className="page-header__title">{title}</h2>
        {description && <div className="page-header__desc">{description}</div>}
        {children}
      </div>
      {extra && <div className="page-header__actions">{extra}</div>}
    </div>
  );
}
