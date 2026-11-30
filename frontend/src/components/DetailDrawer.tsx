import type { ReactNode } from "react";
import { Drawer } from "antd";

export interface DetailDrawerProps {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  /** 标题下的次级说明（ID、时间等） */
  subtitle?: ReactNode;
  /** 标题旁的状态徽章 */
  status?: ReactNode;
  /** 标题右侧附加操作 */
  extra?: ReactNode;
  footer?: ReactNode;
  children: ReactNode;
  width?: number | string;
}

/** 统一详情抽屉：一致的头部结构、响应式宽度与内部滚动 */
export function DetailDrawer({
  open,
  onClose,
  title,
  subtitle,
  status,
  extra,
  footer,
  children,
  width = "min(760px, 100vw)",
}: DetailDrawerProps) {
  return (
    <Drawer
      open={open}
      onClose={onClose}
      width={width}
      rootClassName="detail-drawer"
      title={
        <div className="detail-drawer__head">
          <div className="detail-drawer__titles">
            <div className="detail-drawer__title">
              <span>{title}</span>
              {status}
            </div>
            {subtitle && <div className="detail-drawer__sub">{subtitle}</div>}
          </div>
          {extra && <div className="detail-drawer__extra">{extra}</div>}
        </div>
      }
      footer={footer ?? null}
      styles={{ body: { paddingTop: 16 } }}
    >
      {children}
    </Drawer>
  );
}
