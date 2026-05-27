import { normalizeSearchText } from './searchText'

type RefLike<T> = { value: T }

type MaybeRef<T> = T | RefLike<T>

const toPlainString = (value: unknown) => String(value ?? '').trim()

const toLower = (value: unknown) => toPlainString(value).toLowerCase()

const isRefLike = <T>(value: MaybeRef<T>): value is RefLike<T> => {
  return Boolean(value && typeof value === 'object' && 'value' in value)
}

const getQueryValue = (query: MaybeRef<unknown>) => {
  if (isRefLike(query)) {
    return toPlainString(query.value)
  }

  return toPlainString(query)
}

const getFilterValue = (filters: MaybeRef<Record<string, unknown> | undefined>) => {
  if (isRefLike(filters)) {
    return (filters.value || {}) as Record<string, unknown>
  }

  return (filters || {}) as Record<string, unknown>
}

const getCellTokens = (value: unknown) => {
  if (value === null || value === undefined) {
    return []
  }

  return String(value)
    .split(',')
    .map(item => item.trim())
    .filter(Boolean)
}

const recordMatchesSearch = (
  record: Record<string, unknown>,
  searchText: MaybeRef<unknown>,
  searchColumn: MaybeRef<unknown>,
  lockedSearchColumns: MaybeRef<string[]>,
) => {
  const query = normalizeSearchText(String(getQueryValue(searchText)))
  if (!query) {
    return true
  }

  const lockedColumns = Array.isArray(lockedSearchColumns)
    ? lockedSearchColumns.map(getQueryValue).filter(Boolean)
    : (lockedSearchColumns.value || []).map(getQueryValue).filter(Boolean)

  if (lockedColumns.length > 0) {
    return lockedColumns.some((colKey) => normalizeSearchText(String(record[colKey])).includes(query))
  }

  const columnKey = getQueryValue(searchColumn)
  if (!columnKey || columnKey === '__ALL__') {
    return Object.values(record).some((value) => normalizeSearchText(String(value)).includes(query))
  }

  return normalizeSearchText(String(record[columnKey])).includes(query)
}

const recordMatchesFilters = (
  record: Record<string, unknown>,
  activeFilters: MaybeRef<Record<string, unknown> | undefined>,
) => {
  const filters = getFilterValue(activeFilters)

  return Object.entries(filters).every(([columnKey, expectedValues]) => {
    if (!Array.isArray(expectedValues) || expectedValues.length === 0) {
      return true
    }

    const cellTokens = getCellTokens(record[columnKey])
    if (!cellTokens.length) {
      return false
    }

    const normalizedExpected = expectedValues.map(toPlainString).filter(Boolean)
    return normalizedExpected.some((expected) => cellTokens.includes(expected))
  })
}

export const matchesSearchAndFilters = (
  record: Record<string, unknown>,
  options: {
    searchText: MaybeRef<unknown>
    searchColumn: MaybeRef<unknown>
    lockedSearchColumns: MaybeRef<string[]>
    activeFilters: MaybeRef<Record<string, unknown> | undefined>
  },
) => {
  return recordMatchesSearch(
    record,
    options.searchText,
    options.searchColumn,
    options.lockedSearchColumns,
  ) && recordMatchesFilters(record, options.activeFilters)
}
