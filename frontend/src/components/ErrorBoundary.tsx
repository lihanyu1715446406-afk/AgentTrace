import { Component, type ErrorInfo, type ReactNode } from "react";
import { Button, Result } from "antd";
import { translate } from "../i18n";

interface ErrorBoundaryProps {
  children: ReactNode;
}

interface ErrorBoundaryState {
  error: Error | null;
}

/** 局部错误边界：单个页面渲染异常时兜底，避免整站白屏 */
export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { error: null };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("[AgentTrace] 页面渲染异常", error, info.componentStack);
  }

  reset = () => this.setState({ error: null });

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <Result
        status="error"
        title={translate("页面渲染出错")}
        subTitle={error.message || translate("发生了未预期的错误，请重试或切换其他页面。")}
        extra={
          <Button type="primary" onClick={this.reset}>
            {translate("重试")}
          </Button>
        }
      />
    );
  }
}
