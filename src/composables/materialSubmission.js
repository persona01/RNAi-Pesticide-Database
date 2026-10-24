// Keep upload receipts across save retries; selecting a file never invokes this function.
export function createMaterialSubmitter({ upload, addMaterial, save, viewMaterial }) {
  const receipts = new WeakMap()
  return async (draft) => {
    let receipt = receipts.get(draft)
    if (!receipt) {
      receipt = { ids: [] }
      receipts.set(draft, receipt)
    }
    if (draft.file && !receipt.paperId) {
      if (!receipt.response) receipt.response = await upload(draft.file)
      if (!Number.isSafeInteger(Number(receipt.response?.task_id)) || Number(receipt.response.task_id) <= 0) {
        receipt.response = null
        throw new Error('Server did not return a valid task ID.')
      }
      receipt.paperId = addMaterial({ kind: 'paper', title: draft.file.name, source: { submission_id: receipt.response.task_id } })
      receipt.ids.push(receipt.paperId)
    }
    if (draft.text && !receipt.textId) {
      receipt.textId = addMaterial(draft.text)
      receipt.ids.push(receipt.textId)
    }
    await save()
    viewMaterial(receipt.paperId || receipt.textId)
    return receipt
  }
}
