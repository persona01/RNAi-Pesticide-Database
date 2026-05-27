import { computed, type Ref } from 'vue'
import { sortData } from '../../utils/sort.js'
import { matchesSearchAndFilters } from './queryMatcher'

type DataRecord = Record<string, unknown>

type SearchColumnFilterItem = {
    text: string
    value: string
}

type SearchColumn = {
    key: string
    filter?: {
        type?: string
        list?: SearchColumnFilterItem[]
        [key: string]: unknown
    }
    width?: number
    title?: string
    [key: string]: unknown
}

type SorterLike = unknown

export function useAdvancedFiltering(
    sortedDataSource: Ref<DataRecord[]>,
    searchText: Ref<string>,
    searchColumn: Ref<string>,
    activeFilters: Ref<Record<string, unknown>>,
    lockedSearchColumns: Ref<string[]>,
    loading: Ref<boolean>
) {

    // Filter Data Logic
    const filteredDataSource = computed(() => {
        if (!sortedDataSource.value.length) return sortedDataSource.value

        const hasSearch = String(searchText.value || '').trim() !== ''
        const hasFilters = Object.keys(activeFilters.value || {}).length > 0

        if (!hasSearch && !hasFilters) {
            return sortedDataSource.value
        }

        return sortedDataSource.value.filter((record) =>
            matchesSearchAndFilters(record, {
                searchText,
                searchColumn,
                lockedSearchColumns,
                activeFilters,
            })
        )
    })

    // Transform Data (Handle N/A) is no longer needed since backend serializes missing to 'N/A'
    const transformedData = computed(() => {
        return filteredDataSource.value
    })

    // Sorting Logic
    // Requires originalFilteredDataSource which is `sortedDataSource` before sorting...
    // Wait, in the original code, `onSorterChange` sorted `originalFilteredDataSource` into `sortedDataSource`.
    // So we need access to the raw source data here?
    // Let's passed `originalFilteredDataSource` as the first argument instead?
    // No, let's keep it simple: the parent provides a sorting function or we export one.

    const handleSort = (sorter: SorterLike, originalDataRef: Ref<DataRecord[]>) => {
        loading.value = true
        setTimeout(() => {
            sortedDataSource.value = sortData(
                originalDataRef.value,
                sorter
            )
            loading.value = false
        }, 300)
    }

    // Cell Tags Helper
    const getCellTags = (value: unknown): string[] => {
        if (value === null || value === undefined || value === '') return []
        return String(value).split(',').map(t => t.trim()).filter(t => t)
    }

    // Tag Color Helper
    const getTagColor = (
        colKey: string,
        tag: string,
        columnColorMap: Record<string, Record<string, string>> | { value: Record<string, Record<string, string>> },
    ) => {
        if (tag === 'N/A') return '#9e9e9e' // Dedicated gray color for N/A
        const map = 'value' in columnColorMap ? columnColorMap.value : columnColorMap
        const colorMap = map[colKey]
        if (colorMap && colorMap[tag]) {
            return colorMap[tag]
        }
        return '#757575'
    }

    // Generate Color Map
    const generateColumnColorMap = (columns: SearchColumn[]) => {
        // Material Colors 500
        const colorPalette = [
            '#EF5350', '#EC407A', '#AB47BC', '#7E57C2', '#5C6BC0', '#42A5F5',
            '#039BE5', '#00ACC1', '#00897B', '#43A047', '#7CB342', '#C0CA33',
            '#FDD835', '#FFB300', '#FB8C00', '#6D4C41', '#546E7A', '#757575'
        ]

        return computed<Record<string, Record<string, string>>>(() => {
            const map: Record<string, Record<string, string>> = {}
            columns.forEach(col => {
                if (col.filter && col.filter.list && Array.isArray(col.filter.list)) {
                    const valueColorMap: Record<string, string> = {}
                    col.filter.list.forEach((item, index) => {
                        valueColorMap[item.value] = colorPalette[index % colorPalette.length]
                    })
                    map[col.key] = valueColorMap
                }
            })
            return map
        })
    }

    return {
        filteredDataSource,
        transformedData,
        handleSort,
        getCellTags,
        getTagColor,
        generateColumnColorMap
    }
}
