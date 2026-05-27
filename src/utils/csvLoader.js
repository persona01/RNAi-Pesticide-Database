import * as XLSX from 'xlsx'

/**
 * Fetches and parses an XLSX file into a plain object array.
 * The first worksheet is used by default, and column positions are
 * normalized into stable aliases so callers do not depend on workbook
 * header text.
 *
 * @param {string} url
 * @param {Object} options
 * @param {string} [options.sheetName] - Optional sheet name to read.
 */
export const fetchAndParseXLSX = async (url, options = {}) => {
  try {
    const response = await fetch(url)
    if (!response.ok) throw new Error(`HTTP error! status: ${response.status}`)

    const buffer = await response.arrayBuffer()
    const workbook = XLSX.read(buffer, { type: 'array' })

    const sheetName = options.sheetName || workbook.SheetNames[0]
    if (!sheetName) {
      throw new Error(`No worksheets found in ${url}`)
    }

    const worksheet = workbook.Sheets[sheetName]
    if (!worksheet) {
      throw new Error(`Worksheet "${sheetName}" not found in ${url}`)
    }

    const matrix = XLSX.utils.sheet_to_json(worksheet, {
      header: 1,
      defval: '',
      raw: false,
      blankrows: false
    })

    if (!matrix.length) return []

    const headers = (matrix[0] || []).map(header =>
      String(header).trim().replace(/^\ufeff/, '')
    )

    const stableKeys = ['Group', 'Time', 'Title', 'Event', 'Link']

    return matrix.slice(1)
      .map(row => {
        const cleanedRow = {}

        headers.forEach((header, index) => {
          const value = row?.[index] ?? ''
          if (header) cleanedRow[header] = value
          if (stableKeys[index] && cleanedRow[stableKeys[index]] === undefined) {
            cleanedRow[stableKeys[index]] = value
          }
          cleanedRow[`col${index}`] = value
        })

        return cleanedRow
      })
      .filter(row => Object.values(row).some(value => String(value).trim() !== ''))
  } catch (err) {
    console.error(`[fetchAndParseXLSX] Failed to load ${url}:`, err)
    throw err
  }
}

/**
 * Backward-compatible alias while the rest of the app is migrated.
 */
export const fetchAndParseCSV = fetchAndParseXLSX
