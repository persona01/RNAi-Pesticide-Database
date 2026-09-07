export const normalizeAssistantTableRows = (rows = []) =>
  rows
    .filter((row) => row && typeof row === 'object')
    .map((row, index) => ({
      __assistantRowKey: `row-${index}`,
      ...row,
    }))

export const buildInitialColumnWidths = (columns = [], existingWidths = {}) => {
  const cleanColumns = columns.map((column) => String(column || '').trim()).filter(Boolean)
  if (!cleanColumns.length) {
    return {}
  }

  const nextWidths = {}
  const preservedKeys = cleanColumns.filter((column) => Number.isFinite(existingWidths[column]))
  const preservedTotal = preservedKeys.reduce((sum, column) => sum + Number(existingWidths[column]), 0)
  const remainingKeys = cleanColumns.filter((column) => !preservedKeys.includes(column))

  if (!remainingKeys.length) {
    const total = cleanColumns.reduce((sum, column) => sum + Number(existingWidths[column]), 0)
    if (total > 0) {
      cleanColumns.forEach((column) => {
        nextWidths[column] = (Number(existingWidths[column]) / total) * 100
      })
      return nextWidths
    }
  }

  const remainingTotal = Math.max(0, 100 - preservedTotal)
  const fallback = remainingKeys.length ? remainingTotal / remainingKeys.length : 0

  cleanColumns.forEach((column) => {
    if (Number.isFinite(existingWidths[column])) {
      nextWidths[column] = Number(existingWidths[column])
      return
    }
    nextWidths[column] = fallback
  })

  const total = cleanColumns.reduce((sum, column) => sum + Number(nextWidths[column] || 0), 0)
  if (total > 0) {
    cleanColumns.forEach((column) => {
      nextWidths[column] = (Number(nextWidths[column] || 0) / total) * 100
    })
  }

  return nextWidths
}

export const resizeColumnPair = (
  widths = {},
  leftKey,
  rightKey,
  deltaPercent,
  minPercent = 12,
) => {
  if (!leftKey || !rightKey || leftKey === rightKey) {
    return { ...widths }
  }

  const left = Number(widths[leftKey])
  const right = Number(widths[rightKey])
  if (!Number.isFinite(left) || !Number.isFinite(right)) {
    return { ...widths }
  }

  const pairTotal = left + right
  if (pairTotal <= 0) {
    return { ...widths }
  }

  const nextLeft = Math.min(Math.max(left + deltaPercent, minPercent), pairTotal - minPercent)
  const nextRight = pairTotal - nextLeft

  return {
    ...widths,
    [leftKey]: nextLeft,
    [rightKey]: nextRight,
  }
}
