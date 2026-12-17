import { Tabs } from "antd";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useI18n } from "../../i18n";

export default function EvaluationLayout() {
  const location = useLocation();
  const navigate = useNavigate();
  const { t } = useI18n();
  const tabs = [
    { key: "/evaluation", label: t("总览") },
    { key: "/evaluation/tasks", label: t("评测任务") },
    { key: "/evaluation/datasets", label: t("数据集") },
    { key: "/evaluation/compare", label: t("版本对比") },
  ];
  const selected =
    tabs.find(
      (tab) =>
        tab.key === location.pathname ||
        (tab.key !== "/evaluation" && location.pathname.startsWith(tab.key))
    )?.key ?? "/evaluation";

  return (
    <div>
      <div className="eval-tabs">
        <Tabs
          activeKey={selected}
          items={tabs}
          onChange={(key) => navigate(key)}
        />
      </div>
      <Outlet />
    </div>
  );
}
