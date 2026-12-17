import { useEffect, useState } from "react";
import { Alert, Button, Divider, Input, Modal, Segmented, Select, Tooltip } from "antd";
import { ApiOutlined, MoonOutlined, SunOutlined } from "@ant-design/icons";
import { useProject } from "../context/ProjectContext";
import { useTheme } from "../context/ThemeContext";
import { LOCALES, useI18n, type Locale } from "../i18n";
import { useToast } from "./ToastNotification";

/** 顶栏的唯一连接入口：选项目 + 填 API Key，一次配置全局生效 */
export function ProjectSwitcher() {
  const {
    projects,
    projectsLoading,
    projectsError,
    reloadProjects,
    projectId,
    apiKey,
    ready,
    projectName,
    settingsOpen,
    openSettings,
    closeSettings,
    setSelection,
  } = useProject();
  const { mode, setMode } = useTheme();
  const { message } = useToast();
  const { t, locale, setLocale } = useI18n();

  const [draftProjectId, setDraftProjectId] = useState(projectId);
  const [draftKey, setDraftKey] = useState(apiKey);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (!settingsOpen) return;
    setDraftProjectId(projectId);
    setDraftKey(apiKey);
    setFormError(null);
  }, [settingsOpen, projectId, apiKey]);

  const save = () => {
    if (!draftProjectId.trim()) {
      setFormError(t("请选择项目"));
      return;
    }
    if (!draftKey.trim()) {
      setFormError(t("请填写 API Key（创建项目时返回的一次性明文 Key）"));
      return;
    }
    setSelection(draftProjectId.trim(), draftKey.trim());
    closeSettings();
    message.success(t("项目连接已保存"));
  };

  const clear = () => {
    setSelection("", "");
    closeSettings();
    message.info(t("已清除项目连接与 API Key"));
  };

  const statusText = !projectId ? t("未选择项目") : ready ? t("已配置") : t("Key 未配置");
  const connectionLabel = `${projectName ?? t("选择项目")} · ${statusText}`;

  return (
    <>
      <Tooltip title={connectionLabel}>
        <Button
          className="project-btn"
          icon={<ApiOutlined />}
          aria-label={t("项目连接：{name}", { name: connectionLabel })}
          onClick={openSettings}
        >
          <span className="project-btn__name">
            {projectName ?? t("选择项目")}
          </span>
          <span
            className={`conn-dot ${ready ? "conn-dot--on" : "conn-dot--off"}`}
            aria-hidden
          />
        </Button>
      </Tooltip>

      <Modal
        open={settingsOpen}
        title={t("项目连接")}
        width={480}
        rootClassName="project-modal"
        styles={{ body: { maxHeight: "70vh", overflowY: "auto" } }}
        onCancel={closeSettings}
        footer={[
          <Button key="clear" type="text" onClick={clear}>
            {t("清除连接")}
          </Button>,
          <Button key="cancel" onClick={closeSettings}>
            {t("取消")}
          </Button>,
          <Button key="save" type="primary" onClick={save}>
            {t("保存")}
          </Button>,
        ]}
      >
        {projectsError && (
          <Alert
            type="error"
            showIcon
            message={t("项目列表加载失败")}
            description={projectsError}
            style={{ marginBottom: 12 }}
            action={
              <Button size="small" onClick={reloadProjects}>
                {t("重试")}
              </Button>
            }
          />
        )}

        {!projectsError && !projectsLoading && projects.length === 0 && (
          <Alert
            type="warning"
            showIcon
            message={t("还没有项目")}
            description={t("先用 POST /projects 创建项目，再回到这里连接。")}
            style={{ marginBottom: 12 }}
            action={
              <Button size="small" onClick={reloadProjects}>
                {t("刷新")}
              </Button>
            }
          />
        )}

        <Divider orientation="left" plain>
          {t("项目与凭证")}
        </Divider>
        <label className="field-label" htmlFor="project-select">
          {t("项目")}
        </label>
        <Select
          id="project-select"
          style={{ width: "100%" }}
          placeholder={t("选择项目")}
          loading={projectsLoading}
          value={draftProjectId || undefined}
          onChange={(v: string) => setDraftProjectId(v)}
          options={projects.map((p) => ({
            value: p.project_id,
            label: `${p.name} (${p.project_id.slice(0, 8)})`,
          }))}
          notFoundContent={projectsLoading ? t("加载中…") : t("暂无项目")}
        />

        <label className="field-label" htmlFor="api-key-input">
          API Key
        </label>
        <Input.Password
          id="api-key-input"
          autoComplete="off"
          placeholder={t("创建项目时返回的一次性明文 Key")}
          value={draftKey}
          onChange={(e) => setDraftKey(e.target.value)}
        />

        <div className="project-modal__hint">
          {t("明文 Key 只保存在当前浏览器的 localStorage；请求时通过 {header} 头发送，服务端只保存它的哈希。", {
            header: "X-API-Key",
          })}
          {apiKey && (
            <span className="project-modal__saved">
              {" "}
              {t("当前浏览器已保存 Key（{masked}）。", {
                masked: `${apiKey.slice(0, 4)}••••${apiKey.slice(-4)}`,
              })}
            </span>
          )}
        </div>

        <Divider orientation="left" plain>
          {t("界面外观")}
        </Divider>
        <Segmented
          block
          value={mode}
          onChange={(value) => setMode(value as "dark" | "light")}
          options={[
            { label: <span><MoonOutlined /> {t("深色")}</span>, value: "dark" },
            { label: <span><SunOutlined /> {t("浅色")}</span>, value: "light" },
          ]}
        />
        <div className="project-modal__hint">
          {t("主题偏好保存在当前浏览器，下次打开自动恢复。")}
        </div>

        <Divider orientation="left" plain>
          {t("界面语言")}
        </Divider>
        <Select
          style={{ width: "100%" }}
          value={locale}
          onChange={(value: Locale) => setLocale(value)}
          options={LOCALES.map((item) => ({
            value: item.code,
            label: item.nativeName,
          }))}
          aria-label={t("选择界面语言")}
        />
        <div className="project-modal__hint">
          {t("语言偏好保存在当前浏览器，下次打开自动恢复。")}
        </div>

        {formError && (
          <Alert
            type="error"
            showIcon
            message={formError}
            style={{ marginTop: 12 }}
          />
        )}
      </Modal>
    </>
  );
}
