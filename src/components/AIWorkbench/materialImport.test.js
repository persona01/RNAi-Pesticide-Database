import { describe, expect, it } from 'vitest'
import * as XLSX from 'xlsx'
import {
  IMPORT_LIMITS,
  createColumnMapping,
  createPaperMaterial,
  createTableSource,
  createTextSource,
  listWorkbookSheets,
  parseDelimited,
  parseWorkbookSheet,
  previewSequence,
  validateImportFile,
} from './materialImport.js'

function workbookBytes(sheets) {
  const book = XLSX.utils.book_new()
  for (const [name, sheet] of Object.entries(sheets))
    XLSX.utils.book_append_sheet(book, sheet, name)
  return XLSX.write(book, { type: 'array', bookType: 'xlsx' })
}

describe('bounded material imports', () => {
  it('previews FASTA records without changing raw text or converting U/T', () => {
    const source = Object.freeze({
      format: 'fasta',
      raw_text: '>first label\r\n aCgTu nR?\r\n>empty\r\n>ambiguity\nny',
    })
    const result = previewSequence(source)
    expect(result.raw_text).toBe(source.raw_text)
    expect(result.format).toBe('fasta')
    expect(result.normalization).toMatchObject({
      whitespace: 'removed_for_display',
      case: 'ASCII_uppercase_for_display',
      u_t_conversion: false,
    })
    expect(result.records).toHaveLength(3)
    expect(result.records[0]).toMatchObject({
      record: 1,
      header: 'first label',
      normalized_sequence: 'ACGTUNR?',
      length: 8,
      canonical_count: 5,
      gc_count: 2,
      gc_fraction: 0.4,
    })
    expect(result.records[0].ambiguity_chars).toEqual([
      { char: 'N', position: 6, raw_position: source.raw_text.indexOf('nR') + 1 },
      { char: 'R', position: 7, raw_position: source.raw_text.indexOf('R?') + 1 },
    ])
    expect(result.records[0].invalid_chars).toEqual([
      { char: '?', position: 8, raw_position: source.raw_text.indexOf('?') + 1 },
    ])
    expect(result.records[1]).toEqual({
      record: 2,
      header: 'empty',
      normalized_sequence: '',
      length: 0,
      canonical_count: 0,
      gc_count: 0,
      gc_fraction: null,
      ambiguity_chars: [],
      invalid_chars: [],
    })
    expect(result.records[2]).toMatchObject({
      record: 3,
      header: 'ambiguity',
      canonical_count: 0,
      gc_count: 0,
      gc_fraction: null,
      invalid_chars: [],
    })
    expect(result.records[2].ambiguity_chars.map((item) => item.char)).toEqual(['N', 'Y'])
  })

  it('counts invalid characters including Unicode once and keeps raw UTF-16 positions', () => {
    const result = previewSequence({ format: 'text', raw_text: ' g\t😀-1c ' }).records[0]
    expect(result).toMatchObject({
      header: '',
      normalized_sequence: 'G😀-1C',
      length: 5,
      canonical_count: 2,
      gc_count: 2,
      gc_fraction: 1,
    })
    expect(result.invalid_chars).toEqual([
      { char: '😀', position: 2, raw_position: 4 },
      { char: '-', position: 3, raw_position: 6 },
      { char: '1', position: 4, raw_position: 7 },
    ])
    expect(previewSequence({ format: 'text', raw_text: ' \r\n' }).records[0]).toMatchObject({
      length: 0,
      canonical_count: 0,
      gc_fraction: null,
    })
    expect(() => previewSequence({ format: 'text', raw_text: 'A'.repeat(200001) })).toThrow(
      /200,000/,
    )
  })

  it('preserves original text, sequence letters, whitespace and line endings', () => {
    const raw = '>record units=ng/µL\r\n AcgUN- \r\n'
    expect(createTextSource(raw, 'fasta')).toEqual({ format: 'fasta', raw_text: raw })
    expect(createTextSource(' x ', 'text').raw_text).toBe(' x ')
    expect(() => createTextSource('x'.repeat(200001))).toThrow(/200,000/)
    expect(() => createTextSource('  ')).toThrow()
    expect(() => createTextSource('x', 'html')).toThrow()
  })

  it('checks file size and supported extensions before reading', () => {
    expect(validateImportFile({ name: 'TABLE.XLSX', size: IMPORT_LIMITS.fileBytes })).toBe('xlsx')
    expect(() => validateImportFile({ name: 'x.csv', size: IMPORT_LIMITS.fileBytes + 1 })).toThrow(
      /5 MB/,
    )
    expect(() => validateImportFile({ name: 'macro.xlsm', size: 1 })).toThrow(/Supported/)
  })

  it('binds only safe positive integer submission IDs and adds no client ID', () => {
    expect(createPaperMaterial(' Paper ', '12')).toEqual({
      kind: 'paper',
      title: 'Paper',
      source: { submission_id: 12 },
    })
    for (const id of ['', '0', '-1', '1.5', '1e2', 'Infinity', '9007199254740992']) {
      expect(() => createPaperMaterial('', id)).toThrow(/positive integer/)
    }
  })

  it('preserves quoted CSV, empty strings, units, leading zeros and formula-like text', () => {
    const source = parseDelimited(
      'gene,dose,,gene\r\n001,"2,000 ng/µL",,=SUM(A1:A2)\r\n,,,',
      ',',
      'input.csv',
    )
    expect(source.columns).toEqual(['gene', 'dose', '', 'gene'])
    expect(source.rows[0]).toEqual({
      row_number: 2,
      cells: [
        { column_number: 1, value: '001' },
        { column_number: 2, value: '2,000 ng/µL' },
        { column_number: 3, value: '' },
        { column_number: 4, value: '=SUM(A1:A2)' },
      ],
    })
    expect(source.rows[1].cells.every((cell) => cell.value === '')).toBe(true)
    expect(source.column_mapping).toEqual({})
    expect(parseDelimited('a\tb\n0\t', '\t').rows[0].cells.map((cell) => cell.value)).toEqual([
      '0',
      '',
    ])
    expect(() => parseDelimited('a,b\n"unterminated')).toThrow(/Invalid table/)
  })

  it('rejects each table budget without silently truncating', () => {
    expect(() => parseDelimited(Array(2002).fill('a').join('\n'))).toThrow(/Table limit/)
    expect(() => parseDelimited(Array(101).fill('a').join(','))).toThrow(/Table limit/)
    expect(() => createTableSource(Array.from({ length: 201 }, () => Array(100).fill('')))).toThrow(
      /Table limit/,
    )
    expect(
      createTableSource(Array.from({ length: 200 }, () => Array(100).fill(''))).rows,
    ).toHaveLength(199)
  })

  it('requires selecting a sheet and preserves XLSX scalar types and absolute coordinates', () => {
    const sheet = {
      C4: { t: 's', v: 'dose' },
      C5: { t: 'n', v: 0 },
      D4: { t: 's', v: 'flag' },
      D5: { t: 'b', v: false },
      '!ref': 'C4:D6',
    }
    const bytes = workbookBytes({
      First: XLSX.utils.aoa_to_sheet([['wrong'], ['sheet']]),
      Selected: sheet,
    })
    expect(listWorkbookSheets(bytes)).toEqual(['First', 'Selected'])
    expect(() => parseWorkbookSheet(bytes, '')).toThrow(/Select one/)
    const source = parseWorkbookSheet(bytes, 'Selected')
    expect(source.columns).toEqual(['', '', 'dose', 'flag'])
    expect(source.rows[0]).toEqual({
      row_number: 5,
      cells: [
        { column_number: 1, value: null },
        { column_number: 2, value: null },
        { column_number: 3, value: 0 },
        { column_number: 4, value: false },
      ],
    })
    expect(source.rows[1].row_number).toBe(6)
    expect(source.rows[1].cells.every((cell) => cell.value === null)).toBe(true)
  })

  it('reads cached formula results only and rejects oversized worksheet ranges', () => {
    const sheet = {
      A1: { t: 's', v: 'value' },
      A2: { t: 'n', f: '1+2', v: 999 },
      A3: { t: 'n', f: '7+8' },
      '!ref': 'A1:A3',
    }
    const source = parseWorkbookSheet(workbookBytes({ Data: sheet }), 'Data')
    expect(source.rows[0].cells[0].value).toBe(999)
    expect(source.rows[1].cells[0].value).toBe(null)
    const oversized = { A1: { t: 's', v: 'value' }, A2002: { t: 'n', v: 1 }, '!ref': 'A1:A2002' }
    expect(() => parseWorkbookSheet(workbookBytes({ Data: oversized }), 'Data')).toThrow(
      /Table limit/,
    )
  })

  it('maps explicit fields to one-based columns, including duplicate headers', () => {
    expect(createColumnMapping([{ field: ' dose ', column: 2 }], 3)).toEqual({ dose: 2 })
    expect(createColumnMapping([], 3)).toEqual({})
    for (const entries of [
      [{ field: 'x', column: 0 }],
      [{ field: 'x', column: 4 }],
      [{ field: '', column: 1 }],
      [{ field: '__proto__', column: 1 }],
      [
        { field: 'x', column: 1 },
        { field: 'x', column: 2 },
      ],
    ]) {
      expect(() => createColumnMapping(entries, 3)).toThrow()
    }
  })
})
