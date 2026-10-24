import { beforeEach, describe, expect, it, vi } from 'vitest'
import {
  clearReportIntent,
  readReportIntent,
  reportIntentStorageKey,
  writeReportIntent,
} from '../reportIntent.js'

function memoryStorage() {
  const data = new Map()
  return {
    getItem: (key) => (data.has(key) ? data.get(key) : null),
    setItem: (key, value) => { data.set(key, String(value)) },
    removeItem: (key) => { data.delete(key) },
  }
}

describe('Persistent report intent', () => {
  beforeEach(() => {
    vi.stubGlobal('window', { localStorage: memoryStorage() })
  })

  it('round-trips an intent per workspace and merges later patches', () => {
    expect(readReportIntent('w1')).toBe(null)
    const created = writeReportIntent('w1', { materialIds: ['m1'], reportId: '', attempts: 0 })
    expect(created).toMatchObject({ workspaceId: 'w1', materialIds: ['m1'], reportId: '', attempts: 0 })
    expect(created.createdAt).toEqual(expect.any(Number))

    writeReportIntent('w1', { reportId: 'r1', attempts: 1 })
    expect(readReportIntent('w1')).toMatchObject({
      workspaceId: 'w1',
      materialIds: ['m1'],
      reportId: 'r1',
      attempts: 1,
      createdAt: created.createdAt,
    })
    expect(readReportIntent('w2')).toBe(null)
  })

  it('clears only the requested workspace', () => {
    writeReportIntent('w1', { reportId: 'r1' })
    writeReportIntent('w2', { reportId: 'r2' })
    clearReportIntent('w1')
    expect(readReportIntent('w1')).toBe(null)
    expect(readReportIntent('w2')).toMatchObject({ reportId: 'r2' })
  })

  it('ignores corrupt storage instead of failing the page', () => {
    window.localStorage.setItem(reportIntentStorageKey(), '{not json')
    expect(readReportIntent('w1')).toBe(null)
    window.localStorage.setItem(reportIntentStorageKey(), '[]')
    expect(readReportIntent('w1')).toBe(null)
    expect(() => writeReportIntent('w1', { reportId: 'r1' })).not.toThrow()
    expect(readReportIntent('w1')).toMatchObject({ reportId: 'r1' })
  })
})
