// 图表统一配色与字号。所有 ECharts 组件从这里取值，
// 不再各自写死轴文字颜色、网格线和数据色。
export const chartColors = {
  text: '#111827',
  label: '#4b5563',
  muted: '#6b7280',
  axis: '#9aa5a0',
  grid: '#e8eeeb',
  series: '#2e7d32',
  seriesSoft: '#7cb342',
  seriesDeep: '#1b5e20',
}

export const chartText = {
  fontFamily: "'Segoe UI', system-ui, -apple-system, sans-serif",
  axis: 12,
  label: 12,
  title: 13,
}

export default { chartColors, chartText }
