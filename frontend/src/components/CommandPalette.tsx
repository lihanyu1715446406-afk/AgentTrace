import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type ReactNode,
} from "react";
import { Input, Modal, type InputRef } from "antd";
import {
  ApartmentOutlined,
  ApiOutlined,
  BookOutlined,
  DashboardOutlined,
  ExperimentOutlined,
  FileSearchOutlined,
  MoonOutlined,
  RadarChartOutlined,
  RobotOutlined,
  SearchOutlined,
  SunOutlined,
  UnorderedListOutlined,
} from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import { useTheme } from "../context/ThemeContext";
import { useProject } from "../context/ProjectContext";

interface PaletteItem {
  key: string;
  group: "导航" | "操作" | "Trace";
  label: string;
  hint?: string;
  icon: ReactNode;
  run: () => void;
}

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export function CommandPalette({
  open,
  onOpen,
  onClose,
}: {
  open: boolean;
  onOpen: () => void;
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const { isDark, toggle } = useTheme();
  const { openSettings } = useProject();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const inputRef = useRef<InputRef>(null);

  // 全局快捷键：Ctrl/Cmd + K 打开（原有页面没有占用该组合键）
  useEffect(() => {
    const onKeyDown = (event: globalThis.KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        onOpen();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onOpen]);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setActive(0);
    // 等 Modal 完成挂载后再聚焦，保证打开即可直接输入
    const timer = window.setTimeout(() => inputRef.current?.focus(), 60);
    return () => window.clearTimeout(timer);
  }, [open]);

  const items = useMemo<PaletteItem[]>(() => {
    const go = (path: string) => () => navigate(path);
    const base: PaletteItem[] = [
      { key: "nav-overview", group: "导航", label: "总览", hint: "/", icon: <DashboardOutlined />, run: go("/") },
      { key: "nav-traces", group: "导航", label: "Trace 浏览器", hint: "/traces", icon: <ApartmentOutlined />, run: go("/traces") },
      { key: "nav-diagnose", group: "导航", label: "AI 诊断", hint: "/diagnose", icon: <RobotOutlined />, run: go("/diagnose") },
      { key: "nav-knowledge", group: "导航", label: "知识库", hint: "/knowledge", icon: <BookOutlined />, run: go("/knowledge") },
      { key: "nav-eval", group: "导航", label: "评测总览", hint: "/evaluation", icon: <ExperimentOutlined />, run: go("/evaluation") },
      { key: "nav-eval-tasks", group: "导航", label: "评测任务", hint: "/evaluation/tasks", icon: <UnorderedListOutlined />, run: go("/evaluation/tasks") },
      { key: "nav-eval-datasets", group: "导航", label: "评测数据集", hint: "/evaluation/datasets", icon: <RadarChartOutlined />, run: go("/evaluation/datasets") },
      { key: "nav-eval-compare", group: "导航", label: "版本对比", hint: "/evaluation/compare", icon: <ExperimentOutlined />, run: go("/evaluation/compare") },
      {
        key: "act-theme",
        group: "操作",
        label: isDark ? "切换到浅色模式" : "切换到深色模式",
        icon: isDark ? <SunOutlined /> : <MoonOutlined />,
        run: toggle,
      },
      {
        key: "act-project",
        group: "操作",
        label: "打开项目连接设置",
        icon: <ApiOutlined />,
        run: openSettings,
      },
    ];

    const trimmed = query.trim();
    if (UUID_RE.test(trimmed)) {
      base.unshift({
        key: "trace-jump",
        group: "Trace",
        label: `跳转到 Trace：${trimmed}`,
        hint: "回车直达详情",
        icon: <FileSearchOutlined />,
        run: go(`/traces/${trimmed}`),
      });
    }
    return base;
  }, [isDark, navigate, openSettings, query, toggle]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.label.toLowerCase().includes(q) ||
        (item.hint ?? "").toLowerCase().includes(q) ||
        item.group.toLowerCase().includes(q)
    );
  }, [items, query]);

  useEffect(() => {
    setActive((prev) => (filtered.length === 0 ? 0 : Math.min(prev, filtered.length - 1)));
  }, [filtered.length]);

  const runItem = (item: PaletteItem | undefined) => {
    if (!item) return;
    onClose();
    item.run();
  };

  const onKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((prev) => (filtered.length === 0 ? 0 : (prev + 1) % filtered.length));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((prev) =>
        filtered.length === 0 ? 0 : (prev - 1 + filtered.length) % filtered.length
      );
    } else if (event.key === "Enter") {
      event.preventDefault();
      runItem(filtered[active]);
    }
  };

  let lastGroup = "";

  return (
    <Modal
      open={open}
      onCancel={onClose}
      footer={null}
      closable={false}
      width={580}
      destroyOnHidden
      rootClassName="cmd-palette"
      styles={{ body: { padding: 0 } }}
    >
      <div onKeyDown={onKeyDown}>
        <div className="cmd-palette__search">
          <SearchOutlined className="cmd-palette__search-icon" />
          <Input
            ref={inputRef}
            variant="borderless"
            autoFocus
            placeholder="搜索页面、切换主题，或粘贴 Trace ID 直达…"
            value={query}
            onChange={(e) => {
              setQuery(e.target.value);
              setActive(0);
            }}
            aria-label="命令面板搜索"
          />
          <kbd className="cmd-palette__esc">Esc</kbd>
        </div>

        <div className="cmd-palette__list" role="listbox" aria-label="可用命令">
          {filtered.length === 0 && (
            <div className="cmd-palette__empty">没有匹配的命令</div>
          )}
          {filtered.map((item, index) => {
            const showGroup = item.group !== lastGroup;
            lastGroup = item.group;
            return (
              <div key={item.key}>
                {showGroup && <div className="cmd-palette__group">{item.group}</div>}
                <button
                  type="button"
                  role="option"
                  aria-selected={index === active}
                  className={`cmd-palette__item${index === active ? " cmd-palette__item--active" : ""}`}
                  onMouseEnter={() => setActive(index)}
                  onClick={() => runItem(item)}
                >
                  <span className="cmd-palette__icon" aria-hidden>
                    {item.icon}
                  </span>
                  <span className="cmd-palette__label">{item.label}</span>
                  {item.hint && <span className="cmd-palette__hint">{item.hint}</span>}
                </button>
              </div>
            );
          })}
        </div>

        <div className="cmd-palette__foot">
          <span>
            <kbd>↑</kbd>
            <kbd>↓</kbd> 选择
          </span>
          <span>
            <kbd>Enter</kbd> 执行
          </span>
          <span>
            <kbd>Esc</kbd> 关闭
          </span>
        </div>
      </div>
    </Modal>
  );
}
