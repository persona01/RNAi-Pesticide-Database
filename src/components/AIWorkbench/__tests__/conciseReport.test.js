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
const analysis = {
  summary: 'Paper overview: biological effects at the tested dose and time.',
  methods,
  conclusion: 'The reported survival reduction is supported by the dsGFP control.',
  gaps: 'Only one dose and one insect stage were tested.',
  charts: [],
}
const render = value => renderToString(Vue.createSSRApp(Report, {
  artifact: { report: { paper_analysis: value, evidence_index: { 'private-unit': { source_locators: [] } } } },
  model: { report: {} },
}))
const renderArtifact = artifact => renderToString(Vue.createSSRApp(Report, { artifact, model: { report: {} } }))

describe('concise paper report', () => {
  it('renders the paper sections, the conclusion, the gaps and no proposal section', async () => {
    const html = await render(analysis)
    expect((html.match(/<section /g) || []).length).toBe(3)
    expect((html.match(/<tr>/g) || []).length).toBe(5)
    expect(html).toContain('3. Association Knowledge Graph')
    expect(html).toContain(analysis.summary)
    expect(html).toContain('Supported conclusion')
    expect(html).toContain(analysis.conclusion)
    expect(html).toContain('Not established')
    expect(html).toContain(analysis.gaps)
    expect(html).not.toContain('Next research directions')
    for (const hidden of ['Sources', 'private-unit', 'source_locators', '<figure']) {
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
  it('renders the experiment section the server sends, without a paper graph', async () => {
    const artifact = {
      sections: [{
        id: 'experiment_overview', title: 'Experiment overview and assessment',
        summary: 'CYP6AE14 dsRNA was fed to Helicoverpa armigera; the record reports 78.5% mortality.',
        conclusion: 'The submitted record reports 78.5% mortality for this target.',
        gaps: 'No control group or replicate count is stated.',
      }],
      report: { experiment_analysis: { summary: 's', conclusion: 'c', gaps: 'g' } },
    }
    const html = await renderArtifact(artifact)
    expect((html.match(/<section /g) || []).length).toBe(1)
    expect(html).toContain('1. Experiment overview and assessment')
    expect(html).toContain('CYP6AE14 dsRNA was fed to Helicoverpa armigera')
    expect(html).toContain('Supported conclusion')
    expect(html).toContain('No control group or replicate count is stated.')
    expect(html).not.toContain('Association Knowledge Graph')
    expect(html).not.toContain('Paper overview')
  })
  it('uses the section title the server sends for a paper overview without charts', async () => {
    const artifact = {
      sections: [
        { id: 'paper_overview', title: 'Paper overview', summary: 'A paper summary.', charts: [] },
        { id: 'paper_methods', title: 'Experimental methods and assessment', methods,
          conclusion: 'A conclusion.', gaps: 'A gap.' },
      ],
      report: { paper_analysis: analysis },
    }
    const html = await renderArtifact(artifact)
    expect(html).toContain('1. Paper overview')
    expect(html).not.toContain('effect charts')
    expect(html).toContain('3. Association Knowledge Graph')
  })
})
