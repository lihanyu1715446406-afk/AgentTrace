/** 保留原格式化文本的精度与缺失值，只拆开单位的视觉层级。 */
export function MetricValue({ text }: { text: string }) {
  const parts = text.match(/^([^\d]*)([\d.,]+)(.*)$/);
  if (!parts) return <>{text}</>;
  return <>
    {parts[1] && <span className="metric-unit">{parts[1]}</span>}
    {parts[2]}
    {parts[3] && <span className="metric-unit">{parts[3]}</span>}
  </>;
}
