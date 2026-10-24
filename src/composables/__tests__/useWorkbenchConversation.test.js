import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { effectScope, reactive } from 'vue'
import { useWorkbenchConversation } from '../useWorkbenchConversation.js'

let storage, scope
beforeEach(() => {
  storage = new Map([['AI_article_search-session-id', 'owner-a']])
  vi.stubGlobal('window', { localStorage: {
    getItem: key => storage.get(key) ?? null,
    setItem: (key, value) => storage.set(key, value),
  } })
  scope = effectScope()
})
afterEach(() => { scope.stop(); vi.unstubAllGlobals() })
const create = context => scope.run(() => useWorkbenchConversation(() => context))

describe('workbench conversation persistence', () => {
  it('restores completed questions and answers after the component is recreated', () => {
    const context = reactive({ workspace_id: 'w1', report_id: 'r1' })
    const first = create(context)
    first.append('question', 'saved answer', first.key.value)
    const restored = create(context)
    expect(restored.entries.value[0]).toMatchObject({ question: 'question', answer: 'saved answer' })
  })
  it('restores the report history after initial workspace loading and keeps reports separate', () => {
    const context = reactive({ workspace_id: 'w1', report_id: 'r1' })
    const conversation = create(context)
    const originalKey = conversation.key.value
    conversation.append('question', 'answer', originalKey)
    context.report_id = ''
    expect(conversation.entries.value).toEqual([])
    context.report_id = 'r1'
    expect(conversation.entries.value).toHaveLength(1)
    context.report_id = 'r2'
    conversation.append('old question', 'late answer', originalKey)
    expect(conversation.entries.value).toEqual([])
    context.workspace_id = 'w2'
    context.report_id = 'r1'
    expect(conversation.entries.value).toEqual([])
  })
  it('keeps browser session owners separate', () => {
    const context = { workspace_id: 'w1', report_id: 'r1' }
    const first = create(context)
    first.append('question', 'answer', first.key.value)
    storage.set('AI_article_search-session-id', 'owner-b')
    expect(create(context).entries.value).toEqual([])
  })
  it('keeps the answer visible when browser storage rejects a write', () => {
    const conversation = create({ workspace_id: 'w1', report_id: 'r1' })
    window.localStorage.setItem = () => { throw new Error('storage full') }
    conversation.append('question', 'answer', conversation.key.value)
    expect(conversation.entries.value).toHaveLength(1)
    expect(conversation.storageError.value).toContain('could not be saved')
  })
})
