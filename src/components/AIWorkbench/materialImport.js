import Papa from 'papaparse'
import * as XLSX from 'xlsx'

export const IMPORT_LIMITS = Object.freeze({
  fileBytes: 5 * 1024 * 1024,
  cells: 20000,
  rows: 2000,
  columns: 100,
  textChars: 200000,
})

export function validateImportFile(file) {
  if (!file || !Number.isFinite(file.size) || file.size > IMPORT_LIMITS.fileBytes) {
    throw new Error('Choose a file no larger than 5 MB.')
  }
  const extension = file.name?.split('.').pop().toLowerCase()
  if (!['txt', 'text', 'fa', 'fasta', 'fna', 'csv', 'tsv', 'xlsx'].includes(extension)) {
    throw new Error('Supported imports: text, FASTA, CSV, TSV and XLSX.')
  }
  return extension
}

export function createTextSource(rawText) {
  if (typeof rawText !== 'string' || !rawText.trim()) throw new Error('Enter text.')
  if (rawText.length > IMPORT_LIMITS.textChars)
    throw new Error('Text imports are limited to 200,000 characters.')
  return { format: 'text', raw_text: rawText }
}
export const EXPERIMENT_ENDPOINTS = Object.freeze([
  { label: 'Mortality', value: 'Mortality' },
  { label: 'Survival rate', value: 'Survival rate' },
  { label: 'Knockdown efficiency', value: 'Knockdown efficiency' },
])
export const EXPERIMENT_SEQUENCE_LIMIT = 200000

/** One self-reported experiment record. Only filled fields are sent; the server
 * normalizes names and rejects anything it cannot map or compare. */
export function createExperimentSource(form = {}) {
  const text = (key) => (typeof form[key] === 'string' ? form[key].trim() : '')
  const source = {}
  const gene = text('target_gene')
  if (gene) source.target_gene = gene
  const pest = text('target_pest')
  if (pest) source.target_pest = pest
  if (form.rna_type) {
    if (!['siRNA', 'dsRNA', 'unclassified'].includes(form.rna_type))
      throw new Error('Choose siRNA, dsRNA or unclassified as the RNA type.')
    source.rna_type = form.rna_type
  }
  const sequence = text('sequence')
  if (sequence) {
    if (sequence.includes('>'))
      throw new Error('Enter one sequence record; add each FASTA record as a separate experiment.')
    const letters = sequence.replace(/\s+/g, '').toUpperCase()
    if (!letters) throw new Error('The sequence contains no nucleotides.')
    if (letters.length > EXPERIMENT_SEQUENCE_LIMIT)
      throw new Error('The sequence is limited to 200,000 nucleotides.')
    if (!/^[ACGTURYSWKMBDHVN]+$/.test(letters))
      throw new Error('The sequence may contain only A, C, G, T, U, R, Y, S, W, K, M, B, D, H, V and N.')
    source.sequence = sequence
  }
  const delivery = text('delivery')
  if (delivery) source.delivery = delivery
  const efficacy = form.efficacy || {}
  const rawValue = efficacy.value
  const filledValue = rawValue !== '' && rawValue !== null && rawValue !== undefined
  // The unit defaults to "%", so it alone never counts as filling the group.
  if (filledValue || efficacy.endpoint) {
    const endpoint = String(efficacy.endpoint || '')
    if (!EXPERIMENT_ENDPOINTS.some((item) => item.value === endpoint))
      throw new Error('Choose the efficacy endpoint.')
    if (!filledValue) throw new Error('Enter the efficacy value.')
    const value = Number(rawValue)
    if (!Number.isFinite(value) || value < 0)
      throw new Error('The efficacy value must be a non-negative number.')
    const unit = String(efficacy.unit ?? '').trim() || '%'
    if (unit === '%' && value > 100) throw new Error('A percentage cannot exceed 100.')
    source.efficacy = { endpoint, value, unit }
  }
  if (!Object.keys(source).length) throw new Error('Fill in at least one field.')
  const label = [source.target_gene, source.target_pest].filter(Boolean).join(' · ')
  return { kind: 'experiment', title: label || 'My experiment', source }
}

export function createPaperMaterial(title, submissionId) {
  const input = String(submissionId).trim()
  const id = Number(input)
  if (!/^\d+$/.test(input) || !Number.isSafeInteger(id) || id <= 0) {
    throw new Error('Submission ID must be a positive integer.')
  }
  return { kind: 'paper', title: title.trim() || `Paper ${id}`, source: { submission_id: id } }
}

function checkTableSize(rows, columns) {
  // Include the header in the cell budget, but not in the data-row budget.
  if (
    rows > IMPORT_LIMITS.rows ||
    columns > IMPORT_LIMITS.columns ||
    (rows + 1) * columns > IMPORT_LIMITS.cells
  ) {
    throw new Error('Table limit: 2,000 data rows, 100 columns and 20,000 cells including headers.')
  }
}

function scalar(value) {
  if (value == null) return null
  if (['string', 'boolean'].includes(typeof value)) return value
  if (typeof value === 'number' && Number.isFinite(value)) return value
  throw new Error('Table cells must contain text, numbers, booleans or empty values.')
}

export function createTableSource(matrix, sheet = '', firstRow = 1) {
  if (Array.isArray(matrix) && matrix.length > IMPORT_LIMITS.rows + 1)
    checkTableSize(matrix.length - 1, 1)
  if (!Array.isArray(matrix) || !matrix.length || matrix.some((row) => !Array.isArray(row))) {
    throw new Error('The table is empty or invalid.')
  }
  const width = Math.max(...matrix.map((row) => row.length))
  checkTableSize(matrix.length - 1, width)
  if (!width) throw new Error('The table is empty.')
  if (!Number.isSafeInteger(firstRow) || firstRow < 1) throw new Error('Invalid source row.')
  return {
    sheet,
    columns: Array.from({ length: width }, (_, column) => String(matrix[0][column] ?? '')),
    rows: matrix.slice(1).map((row, index) => ({
      row_number: firstRow + index + 1,
      cells: Array.from({ length: width }, (_, column) => ({
        column_number: column + 1,
        value: scalar(row[column]),
      })),
    })),
    column_mapping: {},
  }
}

export function parseDelimited(text, delimiter = ',', sheet = '') {
  if (typeof text !== 'string') throw new Error('Invalid table text.')
  if (new TextEncoder().encode(text).byteLength > IMPORT_LIMITS.fileBytes)
    throw new Error('Choose a file no larger than 5 MB.')
  if (![',', '\t'].includes(delimiter)) throw new Error('Unsupported delimiter.')
  const matrix = []
  let width = 0
  let failure
  Papa.parse(text, {
    delimiter,
    dynamicTyping: false,
    skipEmptyLines: false,
    step(result, parser) {
      try {
        if (result.errors.length) throw new Error(`Invalid table: ${result.errors[0].message}`)
        width = Math.max(width, result.data.length)
        checkTableSize(matrix.length, width)
        matrix.push(result.data)
      } catch (error) {
        failure = error
        parser.abort()
      }
    },
  })
  if (failure) throw failure
  return createTableSource(matrix, sheet)
}

function checkWorkbookBytes(data) {
  if (!data || data.byteLength > IMPORT_LIMITS.fileBytes)
    throw new Error('Choose a file no larger than 5 MB.')
}

export function listWorkbookSheets(data) {
  checkWorkbookBytes(data)
  return XLSX.read(data, { type: 'array', bookSheets: true, bookVBA: false }).SheetNames
}

export function parseWorkbookSheet(data, sheet) {
  const names = listWorkbookSheets(data)
  if (!names.includes(sheet)) throw new Error('Select one worksheet to import.')
  const workbook = XLSX.read(data, {
    type: 'array',
    sheets: [sheet],
    sheetRows: IMPORT_LIMITS.rows + 2,
    cellFormula: false,
    cellHTML: false,
    cellDates: false,
    bookVBA: false,
  })
  const worksheet = workbook.Sheets[sheet]
  if (!worksheet?.['!ref']) throw new Error('The selected worksheet is empty.')
  const range = XLSX.utils.decode_range(worksheet['!fullref'] || worksheet['!ref'])
  checkTableSize(range.e.r - range.s.r, range.e.c + 1)
  const matrix = []
  for (let row = range.s.r; row <= range.e.r; row++) {
    matrix.push(
      Array.from({ length: range.e.c + 1 }, (_, column) => {
        const cell = worksheet[XLSX.utils.encode_cell({ r: row, c: column })]
        // Read stored scalar values only. No formula evaluation, HTML or macro execution.
        return cell?.v ?? null
      }),
    )
  }
  return createTableSource(matrix, sheet, range.s.r + 1)
}

// Explicit field -> one-based source column; headers need not be unique or nonempty.
export function createColumnMapping(entries, columnCount) {
  const result = {}
  for (const entry of entries) {
    const field = entry.field.trim()
    if (!field && (entry.column == null || entry.column === '')) continue
    const column = Number(entry.column)
    if (!field || !Number.isInteger(column) || column < 1 || column > columnCount) {
      throw new Error('Each mapping needs a field name and an existing column.')
    }
    if (['__proto__', 'constructor', 'prototype'].includes(field) || Object.hasOwn(result, field)) {
      throw new Error('Mapping field names must be unique and valid.')
    }
    result[field] = column
  }
  return result
}
