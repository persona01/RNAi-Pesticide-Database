import Papa from 'papaparse'

export type FacetOption = {
  text: string
  value: string
}

export type FacetMap = Record<string, FacetOption[]>

const STATIC_OPTION_FILES: Record<string, string> = {
  sigs: 'SIGS(2).csv',
  higs: 'HIGS.csv',
  migs: 'MIGS.csv',
  vigs: 'VIGS.csv',
  others: 'Others(2).csv',
}

const facetCache = new Map<string, FacetMap>()

const isEmptyValue = (value: unknown) => {
  if (value === null || value === undefined) {
    return true
  }

  const text = String(value).trim()
  return text === '' || /^nan$/i.test(text)
}

const toPublicDataUrl = (fileName: string) => {
  const baseUrl = (import.meta.env.BASE_URL || '/').endsWith('/')
    ? (import.meta.env.BASE_URL || '/')
    : `${import.meta.env.BASE_URL}/`
  return `${baseUrl}data/${encodeURIComponent(fileName)}`
}

const toFacetMap = (rows: Record<string, unknown>[]) => {
  const columnValues = new Map<string, string[]>()

  rows.forEach((row) => {
    Object.entries(row || {}).forEach(([header, rawValue]) => {
      if (!header || header.startsWith('Unnamed')) {
        return
      }

      if (isEmptyValue(rawValue)) {
        return
      }

      const value = String(rawValue).trim()
      const existing = columnValues.get(header) || []
      if (!existing.includes(value)) {
        existing.push(value)
        columnValues.set(header, existing)
      }
    })
  })

  const facetMap: FacetMap = {}
  columnValues.forEach((values, column) => {
    facetMap[column] = values.map((value) => ({
      text: value,
      value,
    }))
  })

  return facetMap
}

export async function loadStaticFacetLists(tableName: string): Promise<FacetMap> {
  const tableKey = String(tableName || '').toLowerCase()
  if (facetCache.has(tableKey)) {
    return facetCache.get(tableKey) || {}
  }

  const fileName = STATIC_OPTION_FILES[tableKey]
  if (!fileName) {
    facetCache.set(tableKey, {})
    return {}
  }

  try {
    const response = await fetch(toPublicDataUrl(fileName), { cache: 'force-cache' })
    if (!response.ok) {
      throw new Error(`HTTP ${response.status}`)
    }

    const csvText = await response.text()
    const parsed = Papa.parse<Record<string, unknown>>(csvText, {
      header: true,
      skipEmptyLines: 'greedy',
      transformHeader: (header) => header.trim(),
    })

    const facetMap = toFacetMap(Array.isArray(parsed.data) ? parsed.data : [])
    facetCache.set(tableKey, facetMap)
    return facetMap
  } catch (error) {
    console.warn(`[staticFacetOptions] Failed to load ${fileName}:`, error)
    facetCache.set(tableKey, {})
    return {}
  }
}

