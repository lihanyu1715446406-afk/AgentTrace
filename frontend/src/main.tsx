import { useMemo } from "react";
import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import {
  App as AntdApp,
  ConfigProvider,
  theme as antdTheme,
  type ThemeConfig,
} from "antd";
import zhCN from "antd/locale/zh_CN";
import App from "./App";
import { ProjectProvider } from "./context/ProjectContext";
import { ThemeProvider, useTheme, type ThemeMode } from "./context/ThemeContext";
import "antd/dist/reset.css";
import "./styles/tokens.css";
import "./styles/app.css";

const FONT_FAMILY =
  '"Inter", system-ui, -apple-system, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif';

// Ant Design 5 令牌与 tokens.css 保持同一套语义色：
// 品牌色、状态色与 span 系列色互相独立，状态语义不借用系列色。
function buildTheme(mode: ThemeMode): ThemeConfig {
  const dark = mode === "dark";
  return {
    algorithm: dark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
    token: {
      colorPrimary: dark ? "#3b82f6" : "#2a78d6",
      colorInfo: dark ? "#3b82f6" : "#2a78d6",
      colorSuccess: dark ? "#22c55e" : "#0ca30c",
      colorWarning: dark ? "#f59e0b" : "#d97706",
      colorError: dark ? "#ef4444" : "#d03b3b",
      colorBgLayout: dark ? "#090b0f" : "#f5f6f8",
      colorBgContainer: dark ? "#11151d" : "#ffffff",
      colorBgElevated: dark ? "#171c26" : "#ffffff",
      colorText: dark ? "#eef1f6" : "#0b0f17",
      colorTextSecondary: dark ? "#a1a8b5" : "#4b5563",
      colorTextTertiary: dark ? "#6c7382" : "#6b7280",
      colorBorder: dark ? "rgba(255, 255, 255, 0.1)" : "#e5e7eb",
      colorBorderSecondary: dark ? "rgba(255, 255, 255, 0.06)" : "#eef0f3",
      borderRadius: 6,
      borderRadiusLG: 10,
      borderRadiusSM: 4,
      fontFamily: FONT_FAMILY,
    },
    components: {
      Layout: {
        bodyBg: dark ? "#090b0f" : "#f5f6f8",
        headerBg: dark ? "#11151d" : "#ffffff",
        siderBg: dark ? "#0d1017" : "#10161f",
      },
      Menu: {
        darkItemBg: dark ? "#0d1017" : "#10161f",
        darkSubMenuItemBg: dark ? "#0d1017" : "#10161f",
        darkItemSelectedBg: dark ? "#3b82f6" : "#2a78d6",
        darkItemHoverBg: "rgba(255, 255, 255, 0.06)",
        darkItemSelectedColor: "#ffffff",
        itemBorderRadius: 6,
        itemHeight: 40,
      },
      Table: {
        headerBg: dark ? "#171c26" : "#f7f8fa",
        headerColor: dark ? "#a1a8b5" : "#4b5563",
        borderColor: dark ? "rgba(255, 255, 255, 0.06)" : "#eef0f3",
        rowHoverBg: dark ? "rgba(255, 255, 255, 0.04)" : "rgba(0, 0, 0, 0.03)",
      },
      Segmented: {
        itemSelectedBg: dark ? "#171c26" : "#ffffff",
      },
    },
  };
}

function ThemedRoot() {
  const { mode } = useTheme();
  const themeConfig = useMemo(() => buildTheme(mode), [mode]);

  return (
    <ConfigProvider
      locale={zhCN}
      theme={themeConfig}
      button={{ autoInsertSpace: false }}
    >
      <AntdApp>
        <ProjectProvider>
          <BrowserRouter>
            <App />
          </BrowserRouter>
        </ProjectProvider>
      </AntdApp>
    </ConfigProvider>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <ThemeProvider>
      <ThemedRoot />
    </ThemeProvider>
  </React.StrictMode>
);
