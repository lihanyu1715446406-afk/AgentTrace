import { Tabs } from "antd";
import { Outlet, useLocation, useNavigate } from "react-router-dom";

const TABS = [
  { key: "/evaluation", label: "总览" },
  { key: "/evaluation/tasks", label: "评测任务" },
  { key: "/evaluation/datasets", label: "数据集" },
  { key: "/evaluation/compare", label: "版本对比" },
];

export default function EvaluationLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const selected =
    TABS.find(
      (tab) =>
        tab.key === location.pathname ||
        (tab.key !== "/evaluation" && location.pathname.startsWith(tab.key))
    )?.key ?? "/evaluation";

  return (
    <div>
      <div className="eval-tabs">
        <Tabs
          activeKey={selected}
          items={TABS}
          onChange={(key) => navigate(key)}
        />
      </div>
      <Outlet />
    </div>
  );
}
