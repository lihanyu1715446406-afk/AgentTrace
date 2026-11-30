import { App } from "antd";

/**
 * 统一操作反馈入口，基于 Ant Design <App> 上下文
 * （需要 main.tsx 中的 <AntdApp> 包裹）。
 */
export function useToast() {
  const { message, notification } = App.useApp();
  return { message, notification };
}
