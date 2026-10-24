import { readFileSync } from 'node:fs'
import { describe, expect, it, vi } from 'vitest'
import { compileScript, compileTemplate, parse } from '@vue/compiler-sfc'
import * as Vue from 'vue'
import { previewSequence } from './materialImport.js'

const source = readFileSync(new URL('./SequenceShelf.vue', import.meta.url), 'utf8')
const { descriptor } = parse(source)
const compiled = compileScript(descriptor, { id: 'sequence-shelf-test' })
const script = compiled.content
  .replace(/import \{([^}]+)\} from 'vue'/, 'const {$1} = Vue')
  .replace(/import \{ previewSequence \} from '\.\/materialImport.js'/, 'const previewSequence = helper')
  .replace('export default', 'return')
const component = new Function('Vue', 'helper', script)(Vue, previewSequence)

describe('SequenceShelf', () => {
  it('lists ten FASTA records per page and drags one precise record', () => {
    expect(compileTemplate({ source: descriptor.template.content, filename: 'SequenceShelf.vue',
      id: 'test', compilerOptions: { bindingMetadata: compiled.bindings } }).errors).toEqual([])
    const raw_text = Array.from({ length: 11 }, (_, index) => `>record-${index + 1}\n${'A'.repeat(21 + index)}`).join('\n')
    const material = { id: 'm1', title: 'Test', kind: 'sequence', source: { format: 'fasta', raw_text,
      record_types: { '2': 'dsRNA' } } }
    const emit = vi.fn()
    const state = component.setup(Vue.reactive({ materials: [material], disabled: false }), { emit, expose: () => {} })
    expect(state.records.value).toHaveLength(11)
    expect(state.pageRecords.value).toHaveLength(10)
    expect(state.records.value[0].inferred).toBe('siRNA')
    expect(state.records.value[1].chosen).toBe('dsRNA')
    state.page.value = 2
    expect(state.pageRecords.value).toHaveLength(1)
    const transfer = { effectAllowed: '', setData: vi.fn() }
    state.startDrag({ dataTransfer: transfer }, state.pageRecords.value[0])
    expect(JSON.parse(transfer.setData.mock.calls[0][1])).toEqual({ material_id: 'm1', record_id: '11' })
  })
})
