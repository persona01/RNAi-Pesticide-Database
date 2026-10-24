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

export function createTextSource(rawText, format = 'text') {
  if (typeof rawText !== 'string' || !rawText.trim()) throw new Error('Enter text or a sequence.')
  if (rawText.length > IMPORT_LIMITS.textChars)
    throw new Error('Text and sequence imports are limited to 200,000 characters.')
  if (!['text', 'fasta'].includes(format)) throw new Error('Choose text or FASTA format.')
  return { format, raw_text: rawText }
}

/** Display-only sequence metadata. Positions are one-based; raw_position indexes
 * UTF-16 code units in raw_text, position counts non-whitespace record characters.
 * length includes ambiguous and invalid characters. gc_fraction is in [0, 1].
 */
export function previewSequence(source) {
  const { raw_text: rawText } = source || {}
  const format = ['plain', 'sequence'].includes(source?.format) ? 'text' : source?.format
  if (typeof rawText !== 'string' || !['text', 'fasta'].includes(format)) {
    throw new Error('Expected a text or FASTA source with raw_text.')
  }
  if (rawText.length > IMPORT_LIMITS.textChars)
    throw new Error('Sequence preview is limited to 200,000 characters.')
  const records = []
  let current
  function newRecord(header = '') {
    current = {
      record: records.length + 1,
      header,
      normalized_sequence: '',
      length: 0,
      canonical_count: 0,
      gc_count: 0,
      gc_fraction: null,
      ambiguity_chars: [],
      invalid_chars: [],
    }
    records.push(current)
  }
  for (const line of rawText.matchAll(/([^\r\n]*)(?:\r\n|\r|\n|$)/g)) {
    const text = line[1]
    if (format === 'fasta' && /^\s*>/.test(text)) {
      newRecord(text.slice(text.indexOf('>') + 1))
      continue
    }
    let offset = line.index
    for (const original of text) {
      const rawPosition = offset + 1
      offset += original.length
      if (/\s/u.test(original)) continue
      if (!current) newRecord()
      // Only ASCII letters are case-normalized; invalid Unicode is not expanded.
      const char = /[a-z]/.test(original) ? original.toUpperCase() : original
      current.normalized_sequence += char
      current.length++
      if ('ACGTU'.includes(char)) {
        current.canonical_count++
        if ('GC'.includes(char)) current.gc_count++
      } else {
        const location = { char, position: current.length, raw_position: rawPosition }
        if ('RYSWKMBDHVN'.includes(char)) current.ambiguity_chars.push(location)
        else current.invalid_chars.push(location)
      }
    }
  }
  if (!records.length) newRecord()
  for (const record of records) {
    record.gc_fraction = record.canonical_count ? record.gc_count / record.canonical_count : null
  }
  return {
    format,
    raw_text: rawText,
    normalization: {
      whitespace: 'removed_for_display',
      case: 'ASCII_uppercase_for_display',
      u_t_conversion: false,
      note: 'Whitespace is removed and ASCII lowercase letters are converted to uppercase in the preview only. U and T are not converted; the original text is unchanged.',
    },
    records,
  }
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
