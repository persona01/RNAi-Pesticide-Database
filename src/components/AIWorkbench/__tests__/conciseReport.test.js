import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { compileScript, parse } from '@vue/compiler-sfc'
import * as Vue from 'vue'
import { renderToString } from '@vue/server-renderer'

function component(file, EffectChart = {}) {
  const { descriptor } = parse(readFileSync(new URL(file, import.meta.url), 'utf8'))
  const compiled = compileScript(descriptor, { id: file, inlineTemplate: true })
  const script = compiled.content.replace(/import\s*\{([^}]+)\}\s*from\s*['"]vue['"]/g,
    (_, names) => `const {${names.replace(/\bas\b/g, ':')}} = Vue`)
    .replace(/import EffectChart from '[^']+'/, '')
    .replace('export default', 'return')
  return new Function('Vue', 'EffectChart', script)(Vue, EffectChart)
}
const Chart = component('../EffectChart.vue')
const Report = component('../AnalysisReport.vue', Chart)
const methods = ['biological_effect', 'dose_and_time', 'statistics', 'use_conditions']
  .map(aspect => ({ aspect, description: 'Reported experimental method', evaluation: 'Insufficient extracted information for an assessment' }))
const analysis = { summary: 'Paper overview: biological effects at the tested dose and time.', methods,
  assessment: 'Conclusions apply to the tested conditions.', charts: [] }
const render = value => renderToString(Vue.createSSRApp(Report, {
  artifact: { report: { paper_analysis: value, evidence_index: { 'private-unit': { source_locators: [] } } } },
  model: { report: {} },
}))

describe('concise paper report', () => {
  it('renders two sections, four review rows and no source controls or empty charts', async () => {
    const html = await render(analysis)
    expect((html.match(/<section /g) || []).length).toBe(2)
    expect((html.match(/<tr>/g) || []).length).toBe(5)
    expect(html).toContain(analysis.summary)
    expect(html).toContain(analysis.assessment)
    for (const hidden of ['Sources', 'private-unit', 'source_locators', '<figure', 'Suggested experiments']) {
      expect(html).not.toContain(hidden)
    }
  })
  it('renders time lines and dose scatter points without fabricated error bars', async () => {
    const base = { title: 'Synthetic example', x_label: 'Time (h)', y_label: 'Mortality (%)',
      treatment: 'Example treatment', conditions: 'Example conditions', caption: 'Example caption', points: [{ x: 1, y: 10 }, { x: 2, y: 20 }] }
    const html = await render({ ...analysis, charts: [
      { ...base, kind: 'time_effect' }, { ...base, kind: 'dose_effect' }, { ...base, kind: 'protection_interval' },
    ] })
    expect((html.match(/<svg /g) || []).length).toBe(3)
    expect((html.match(/<polyline /g) || []).length).toBe(2)
    expect((html.match(/<circle /g) || []).length).toBe(6)
    expect(html).not.toContain('NaN')
    expect(html).not.toContain('Infinity')
  })
})
