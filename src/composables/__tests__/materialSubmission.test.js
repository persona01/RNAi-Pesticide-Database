import { describe, expect, it, vi } from 'vitest'
import { createMaterialSubmitter } from '../materialSubmission.js'

describe('Explicit material submission', () => {
  function setup() {
    const upload = vi.fn().mockResolvedValue({ task_id: 42 })
    const addMaterial = vi.fn().mockReturnValueOnce('paper').mockReturnValueOnce('text')
    const save = vi.fn().mockResolvedValue({})
    const viewMaterial = vi.fn()
    return { upload, addMaterial, save, viewMaterial, submit: createMaterialSubmitter({ upload, addMaterial, save, viewMaterial }) }
  }
  it('does no work until invoked; uploads once and saves both materials before acceptance', async () => {
    const deps = setup()
    const draft = { file: { name: 'paper.pdf' }, text: { kind: 'text', source: { raw_text: 'Analyze' } } }
    expect(deps.upload).not.toHaveBeenCalled()
    const receipt = await deps.submit(draft)
    expect(deps.upload).toHaveBeenCalledExactlyOnceWith(draft.file)
    expect(deps.addMaterial.mock.calls.map(([m]) => m.kind)).toEqual(['paper', 'text'])
    expect(receipt.ids).toEqual(['paper', 'text'])
    expect(deps.save).toHaveBeenCalledTimes(1)
    expect(deps.viewMaterial).toHaveBeenCalledWith('paper')
  })
  it('retries a failed save without reuploading or duplicating materials', async () => {
    const deps = setup()
    deps.save.mockRejectedValueOnce(new Error('Save failed'))
    const draft = { file: { name: 'paper.pdf' } }
    await expect(deps.submit(draft)).rejects.toThrow('Save failed')
    await deps.submit(draft)
    expect(deps.upload).toHaveBeenCalledTimes(1)
    expect(deps.addMaterial).toHaveBeenCalledTimes(1)
    expect(deps.save).toHaveBeenCalledTimes(2)
  })
  it('does not upload for text only; does not save an invalid upload response', async () => {
    const deps = setup()
    await deps.submit({ text: { kind: 'text' } })
    expect(deps.upload).not.toHaveBeenCalled()
    deps.upload.mockResolvedValueOnce({ error: 'No task' })
    await expect(deps.submit({ file: { name: 'paper.pdf' } })).rejects.toThrow('valid task ID')
    expect(deps.addMaterial).toHaveBeenCalledTimes(1)
  })
})
