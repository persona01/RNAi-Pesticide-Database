import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
import { describeTask, formatElapsed, isActiveStatus } from './readerProgress.js'

const source = readFileSync(new URL('./ReadingProgress.vue', import.meta.url), 'utf8')

describe('reader progress copy', () => {
  it('compiles the component template', () => {
    const { descriptor } = parse(source)
    const compiled = compileScript(descriptor, { id: 'reading-progress-test' })
    const result = compileTemplate({
      source: descriptor.template.content,
      filename: 'ReadingProgress.vue',
      id: 'reading-progress-test',
      compilerOptions: { bindingMetadata: compiled.bindings },
    })
    expect(result.errors).toEqual([])
  })

  it('treats queued and running statuses as active', () => {
    for (const status of ['queued', 'processing', 'extracting', 'PENDING', 'retrying']) {
      expect(isActiveStatus(status)).toBe(true)
    }
    for (const status of ['done', 'failed', 'cancelled', '', undefined]) {
      expect(isActiveStatus(status)).toBe(false)
    }
  })

  it('describes each worker stage with a percentage', () => {
    const cases = [
      [{ status: 'processing', stage: 'parsing 3/12', progress: 22 }, 'Reading PDF', 'page 3 of 12', 22],
      [{ status: 'processing', stage: 'extracting 0/12 (2 parallel)', progress: 35 }, 'Extracting records', 'window 0 of 12', 35],
      [{ status: 'processing', stage: 'extracted 5/12', progress: 63 }, 'Extracting records', 'window 5 of 12', 63],
      [{ status: 'processing', stage: 'finalizing', progress: 95 }, 'Finalizing extraction', '', 95],
    ]
    for (const [task, label, detail, percent] of cases) {
      const view = describeTask(task)
      expect(view).toMatchObject({ label, detail, percent, active: true, terminal: false })
    }
  })

  it('shows a waiting state before a worker reports a stage', () => {
    const view = describeTask({ status: 'queued', stage: null, progress: null })
    expect(view).toMatchObject({ label: 'Waiting for worker', percent: null, active: true })
  })

  it('reports terminal states and completes the bar', () => {
    expect(describeTask({ status: 'done', progress: null })).toMatchObject({
      label: 'Extraction complete', percent: 100, active: false, terminal: true, tone: 'positive',
    })
    expect(describeTask({ status: 'failed', progress: 40 })).toMatchObject({
      label: 'Extraction failed', active: false, terminal: true, tone: 'negative',
    })
    expect(describeTask({ status: 'cancelled' })).toMatchObject({ label: 'Extraction cancelled', terminal: true })
  })

  it('keeps the last progress and label for an unexpected status', () => {
    expect(describeTask({ status: 'reviewing', stage: 'reviewing 2 records', progress: 88 })).toMatchObject({
      label: 'Reviewing 2 records', percent: 88, active: true,
    })
  })

  it('ignores missing tasks and clamps percentages', () => {
    expect(describeTask(null)).toBe(null)
    expect(describeTask({ status: 'processing', stage: 'extracted 2/4', progress: 140 }).percent).toBe(100)
    expect(describeTask({ status: 'processing', stage: 'extracted 2/4', progress: -5 }).percent).toBe(0)
    expect(describeTask({ status: 'processing', stage: 'extracted 2/4', progress: 'n/a' }).percent).toBe(null)
  })

  it('formats elapsed time for short and long reads', () => {
    expect(formatElapsed(0)).toBe('0s')
    expect(formatElapsed(59_400)).toBe('59s')
    expect(formatElapsed(134_000)).toBe('2m 14s')
    expect(formatElapsed(3_600_000)).toBe('60m 0s')
    expect(formatElapsed(undefined)).toBe('0s')
  })
})
