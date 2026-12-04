import { Tag, type TagProps } from "antd";

const TONES: Record<string, string> = {
  green: "good", success: "good", red: "critical", error: "critical",
  gold: "warning", orange: "warning", warning: "warning",
  blue: "brand", geekblue: "brand", processing: "brand",
};

/** 保留 Tag 交互与内容，颜色映射至双主题语义令牌。 */
export function SoftTag({ color, className = "", ...props }: TagProps) {
  const tone = color ? TONES[color] : undefined;
  return <Tag {...props} className={`soft-tag${tone ? ` soft-tag--${tone}` : ""} ${className}`} />;
}
