import { Button, Dropdown, Tooltip, type MenuProps } from "antd";
import { CheckOutlined, GlobalOutlined } from "@ant-design/icons";
import { LOCALES, useI18n, type Locale } from "../i18n";

/**
 * 顶栏语言切换：与深浅色模式一样可随时切换，选择结果持久化到 localStorage。
 * 菜单始终用各语言自己的名称展示，避免用户在当前语言看不懂的情况下找不到母语。
 */
export function LanguageSwitcher() {
  const { locale, option, setLocale, t } = useI18n();

  const items: MenuProps["items"] = LOCALES.map((item) => ({
    key: item.code,
    label: (
      <span className="lang-menu__item">
        <span className="lang-menu__name">{item.nativeName}</span>
        {item.code === locale && <CheckOutlined className="lang-menu__check" />}
      </span>
    ),
  }));

  return (
    <Dropdown
      trigger={["click"]}
      placement="bottomRight"
      menu={{
        items,
        selectable: true,
        selectedKeys: [locale],
        onClick: ({ key }) => setLocale(key as Locale),
      }}
    >
      <Tooltip title={t("切换界面语言")}>
        <Button
          className="lang-btn"
          icon={<GlobalOutlined />}
          aria-label={t("切换界面语言，当前为 {name}", { name: option.nativeName })}
        >
          <span className="lang-btn__label">{option.nativeName}</span>
        </Button>
      </Tooltip>
    </Dropdown>
  );
}
