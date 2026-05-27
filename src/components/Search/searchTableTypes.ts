export type FilterOption = {
  text: string
  value: string
}

export type SearchColumnFilter = {
  type?: 'single' | 'multiple' | string
  list?: FilterOption[]
  [key: string]: unknown
}

export type SearchColumn = {
  key: string
  title: string
  dataIndex?: string
  width?: number
  ellipsis?: boolean
  resizable?: boolean
  fixed?: string
  align?: 'left' | 'center' | 'right' | string
  sortable?: boolean
  filter?: SearchColumnFilter
  [key: string]: unknown
}

export type SearchPagination = {
  page: number
  rowsPerPage: number
  rowsNumber: number
}

export type SearchSorter = {
  columnKey: string
  order: '' | 'ascend' | 'descend'
}
