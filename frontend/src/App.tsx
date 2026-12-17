import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { Button, Drawer, Layout, Menu, Spin, Tooltip, type MenuProps } from "antd";
import {
  ApartmentOutlined,
  BookOutlined,
  DashboardOutlined,
  ExperimentOutlined,
  MenuFoldOutlined,
  MenuOutlined,
  MenuUnfoldOutlined,
  MoonOutlined,
  RobotOutlined,
  SearchOutlined,
  SunOutlined,
} from "@ant-design/icons";
import { Link, Route, Routes, useLocation } from "react-router-dom";
import { ProjectSwitcher } from "./components/ProjectSwitcher";
import { LanguageSwitcher } from "./components/LanguageSwitcher";
import { CommandPalette } from "./components/CommandPalette";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { useTheme } from "./context/ThemeContext";
import { useI18n } from "./i18n";

// 按路由懒加载页面：首屏只下载总览，其余页面（及其依赖，如 echarts）按需加载。
const Overview = lazy(() => import("./pages/Overview"));
const TraceExplorer = lazy(() => import("./pages/TraceExplorer"));
const TraceDetail = lazy(() => import("./pages/TraceDetail"));
const Diagnose = lazy(() => import("./pages/Diagnose"));
const Knowledge = lazy(() => import("./pages/Knowledge"));
const EvaluationLayout = lazy(() => import("./pages/evaluation/EvaluationLayout"));
const EvaluationDashboard = lazy(() => import("./pages/evaluation/Dashboard"));
const EvaluationTaskList = lazy(() => import("./pages/evaluation/TaskList"));
const EvaluationTaskDetail = lazy(() => import("./pages/evaluation/TaskDetail"));
const EvaluationDatasetList = lazy(() => import("./pages/evaluation/DatasetList"));
const EvaluationDatasetDetail = lazy(
  () => import("./pages/evaluation/DatasetDetail")
);
const EvaluationCompare = lazy(() => import("./pages/evaluation/Compare"));

const { Sider, Header, Content } = Layout;

const SIDER_KEY = "agenttrace_sider_collapsed";

interface PageTitle {
  match: (path: string) => boolean;
  title: string;
  parent?: { to: string; label: string };
}

function readCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDER_KEY) === "1";
  } catch {
    return false;
  }
}

/** 导航与页面标题依赖当前语言，语言切换后整体重新计算 */
function useNavigation() {
  const { t } = useI18n();
  return useMemo(() => {
    const navigationItems = [
      { key: "/", icon: <DashboardOutlined />, label: <Link to="/">{t("总览")}</Link> },
      {
        key: "/traces",
        icon: <ApartmentOutlined />,
        label: <Link to="/traces">{t("Trace 浏览器")}</Link>,
      },
      { key: "/diagnose", icon: <RobotOutlined />, label: <Link to="/diagnose">{t("AI 诊断")}</Link> },
      { key: "/knowledge", icon: <BookOutlined />, label: <Link to="/knowledge">{t("知识库")}</Link> },
      { key: "/evaluation", icon: <ExperimentOutlined />, label: <Link to="/evaluation">{t("评估")}</Link> },
    ];

    const menuItems: MenuProps["items"] = [
      { type: "group", key: "observe", label: t("观测"), children: navigationItems.slice(0, 2) },
      { type: "group", key: "diagnosis", label: t("诊断与知识"), children: navigationItems.slice(2, 4) },
      { type: "group", key: "evaluate", label: t("评测"), children: navigationItems.slice(4) },
    ];

    const pageTitles: PageTitle[] = [
      {
        match: (p) => p.startsWith("/traces/"),
        title: t("Trace 详情"),
        parent: { to: "/traces", label: t("Trace 浏览器") },
      },
      { match: (p) => p.startsWith("/traces"), title: t("Trace 浏览器") },
      { match: (p) => p.startsWith("/diagnose"), title: t("AI 诊断") },
      { match: (p) => p.startsWith("/knowledge"), title: t("知识库") },
      {
        match: (p) => p.startsWith("/evaluation/tasks/"),
        title: t("评测报告"),
        parent: { to: "/evaluation/tasks", label: t("评测任务") },
      },
      {
        match: (p) => p.startsWith("/evaluation/tasks"),
        title: t("评测任务"),
        parent: { to: "/evaluation", label: t("评测中心") },
      },
      {
        match: (p) => p.startsWith("/evaluation/datasets/"),
        title: t("评测数据集"),
        parent: { to: "/evaluation/datasets", label: t("数据集") },
      },
      {
        match: (p) => p.startsWith("/evaluation/datasets"),
        title: t("数据集"),
        parent: { to: "/evaluation", label: t("评测中心") },
      },
      {
        match: (p) => p.startsWith("/evaluation/compare"),
        title: t("版本对比"),
        parent: { to: "/evaluation", label: t("评测中心") },
      },
      { match: (p) => p.startsWith("/evaluation"), title: t("评测总览") },
      { match: () => true, title: t("总览") },
    ];

    return { menuItems, pageTitles };
  }, [t]);
}

function Brand({ collapsed = false }: { collapsed?: boolean }) {
  const { t } = useI18n();
  return (
    <div className={`app-brand${collapsed ? " app-brand--collapsed" : ""}`}>
      <span className="app-brand__mark" aria-hidden>
        AT
      </span>
      {!collapsed && (
        <div>
          <div className="app-brand__name">AgentTrace</div>
          <div className="app-brand__sub">{t("Agent 自主诊断与优化平台")}</div>
        </div>
      )}
    </div>
  );
}

function SiderFoot({
  collapsed,
  onToggleCollapse,
}: {
  collapsed: boolean;
  onToggleCollapse?: () => void;
}) {
  const { isDark, toggle } = useTheme();
  const { t } = useI18n();
  const themeLabel = isDark ? t("切换到浅色模式") : t("切换到深色模式");
  return (
    <div className={`app-sider__foot${collapsed ? " app-sider__foot--collapsed" : ""}`}>
      <Tooltip title={themeLabel} placement="right">
        <Button
          type="text"
          className="sider-action"
          icon={isDark ? <SunOutlined /> : <MoonOutlined />}
          onClick={toggle}
          aria-label={themeLabel}
        >
          {!collapsed && <span>{isDark ? t("浅色模式") : t("深色模式")}</span>}
        </Button>
      </Tooltip>
      {onToggleCollapse && (
        <Tooltip title={collapsed ? t("展开侧栏") : t("收起侧栏")} placement="right">
          <Button
            type="text"
            className="sider-action"
            icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            onClick={onToggleCollapse}
            aria-label={collapsed ? t("展开侧栏") : t("收起侧栏")}
          >
            {!collapsed && <span>{t("收起侧栏")}</span>}
          </Button>
        </Tooltip>
      )}
    </div>
  );
}

export default function App() {
  const location = useLocation();
  const { t } = useI18n();
  const { menuItems, pageTitles } = useNavigation();
  const [navOpen, setNavOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(readCollapsed);

  useEffect(() => {
    try {
      window.localStorage.setItem(SIDER_KEY, collapsed ? "1" : "0");
    } catch {
      // 存储不可用时仅本次会话生效
    }
  }, [collapsed]);

  const selected =
    ["/traces", "/evaluation"].find((prefix) =>
      location.pathname.startsWith(prefix)
    ) ?? location.pathname;
  const page = pageTitles.find((p) => p.match(location.pathname)) ?? pageTitles[0];
  const isMac = typeof navigator !== "undefined" && /Mac|iPhone|iPad/i.test(navigator.platform);
  const shortcut = isMac ? "⌘ K" : "Ctrl K";

  const openPalette = useCallback(() => setPaletteOpen(true), []);
  const closePalette = useCallback(() => setPaletteOpen(false), []);

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        collapsedWidth={64}
        width={228}
        collapsible
        collapsed={collapsed}
        trigger={null}
        className="app-sider"
      >
        <div className="app-sider__inner">
          <Brand collapsed={collapsed} />
          <div className="app-sider__menu">
            <Menu theme="dark" mode="inline" selectedKeys={[selected]} items={menuItems} />
          </div>
          <SiderFoot
            collapsed={collapsed}
            onToggleCollapse={() => setCollapsed((v) => !v)}
          />
        </div>
      </Sider>
      <Layout>
        <Header className="app-header">
          <div className="app-header__main">
            <Button
              className="mobile-nav-btn"
              type="text"
              icon={<MenuOutlined />}
              aria-label={t("打开导航")}
              onClick={() => setNavOpen(true)}
            />
            <div className="app-header__titles">
              <div className="app-header__crumb">
                {page.parent ? (
                  <>
                    <Link to={page.parent.to}>{page.parent.label}</Link>
                    {" / "}
                  </>
                ) : (
                  "AgentTrace"
                )}
              </div>
              <h1 className="app-header__title">{page.title}</h1>
            </div>
          </div>
          <div className="app-header__actions">
            <Button
              className="cmd-trigger"
              icon={<SearchOutlined />}
              onClick={() => setPaletteOpen(true)}
              aria-label={t("打开命令面板（{shortcut}）", { shortcut })}
            >
              <span className="cmd-trigger__label">{t("搜索")}</span>
              <kbd className="cmd-trigger__kbd">{shortcut}</kbd>
            </Button>
            <LanguageSwitcher />
            <ProjectSwitcher />
          </div>
        </Header>
        <Content className="app-content">
          <ErrorBoundary key={location.pathname}>
            <Suspense
              fallback={
                <div
                  style={{ display: "flex", justifyContent: "center", paddingTop: 80 }}
                >
                  <Spin size="large" />
                </div>
              }
            >
              <Routes>
                <Route path="/" element={<Overview />} />
                <Route path="/traces" element={<TraceExplorer />} />
                <Route path="/traces/:traceId" element={<TraceDetail />} />
                <Route path="/diagnose" element={<Diagnose />} />
                <Route path="/knowledge" element={<Knowledge />} />
                <Route path="/evaluation" element={<EvaluationLayout />}>
                  <Route index element={<EvaluationDashboard />} />
                  <Route path="tasks" element={<EvaluationTaskList />} />
                  <Route path="tasks/:taskId" element={<EvaluationTaskDetail />} />
                  <Route path="datasets" element={<EvaluationDatasetList />} />
                  <Route
                    path="datasets/:datasetId"
                    element={<EvaluationDatasetDetail />}
                  />
                  <Route path="compare" element={<EvaluationCompare />} />
                </Route>
              </Routes>
            </Suspense>
          </ErrorBoundary>
        </Content>
      </Layout>

      <Drawer
        placement="left"
        width={240}
        open={navOpen}
        onClose={() => setNavOpen(false)}
        styles={{
          body: {
            padding: 0,
            background: "var(--at-bg-sidebar)",
            display: "flex",
            flexDirection: "column",
          },
          header: { display: "none" },
        }}
      >
        <Brand />
        <div className="app-sider__menu">
          <Menu
            theme="dark"
            mode="inline"
            selectedKeys={[selected]}
            items={menuItems}
            onClick={() => setNavOpen(false)}
          />
        </div>
        <SiderFoot collapsed={false} />
      </Drawer>

      <CommandPalette open={paletteOpen} onOpen={openPalette} onClose={closePalette} />
    </Layout>
  );
}
