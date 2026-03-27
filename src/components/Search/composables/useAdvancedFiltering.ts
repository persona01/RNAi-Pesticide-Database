import { computed, ref } from 'vue'
import { sortData } from '../../../utils/sort.js'

export function useAdvancedFiltering(sortedDataSource, searchText, searchColumn, lockedSearchColumns, loading) {

    // Filter Data Logic
    const filteredDataSource = computed(() => {
        if (!searchText.value) return sortedDataSource.value

        return sortedDataSource.value.filter((record) => {
            // Priority Check: Locked Columns
            if (lockedSearchColumns.value.length > 0) {
                return lockedSearchColumns.value.some(colKey => {
                    const val = record[colKey]
                    return String(val).toLowerCase().includes(searchText.value.toLowerCase())
                })
            }

            // Default Search
            if (!searchColumn.value) {
                return Object.values(record).some((val) =>
                    String(val).toLowerCase().includes(searchText.value.toLowerCase())
                )
            }
            const val = record[searchColumn.value]
            return String(val)
                .toLowerCase()
                .includes(searchText.value.toLowerCase())
        })
    })

    // Transform Data (Handle N/A)
    const transformedData = computed(() => {
        return filteredDataSource.value.map((item) => {
            const newItem = { ...item }
            Object.keys(newItem).forEach((key) => {
                if (
                    newItem[key] === null ||
                    newItem[key] === undefined ||
                    newItem[key] === ''
                ) {
                    newItem[key] = 'N/A'
                }
            })
            return newItem
        })
    })

    // Sorting Logic
    // Requires originalFilteredDataSource which is `sortedDataSource` before sorting...
    // Wait, in the original code, `onSorterChange` sorted `originalFilteredDataSource` into `sortedDataSource`.
    // So we need access to the raw source data here?
    // Let's passed `originalFilteredDataSource` as the first argument instead?
    // No, let's keep it simple: the parent provides a sorting function or we export one.

    const handleSort = (sorter, originalDataRef) => {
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
    const getCellTags = (value) => {
        if (value === null || value === undefined || value === '') return []
        return String(value).split(',').map(t => t.trim()).filter(t => t)
    }

    // Tag Color Helper
    const getTagColor = (colKey, tag, columnColorMap) => {
        if (tag === 'N/A') return '#9e9e9e' // N/A 专用灰色
        const map = columnColorMap.value || columnColorMap
        const colorMap = map[colKey]
        if (colorMap && colorMap[tag]) {
            return colorMap[tag]
        }
        return '#757575'
    }

    // Generate Color Map
    const generateColumnColorMap = (columns) => {
        // Material Colors 500
        const colorPalette = [
            '#EF5350', '#EC407A', '#AB47BC', '#7E57C2', '#5C6BC0', '#42A5F5',
            '#039BE5', '#00ACC1', '#00897B', '#43A047', '#7CB342', '#C0CA33',
            '#FDD835', '#FFB300', '#FB8C00', '#6D4C41', '#546E7A', '#757575'
        ]

        return computed(() => {
            const map = {}
            columns.forEach(col => {
                if (col.filter && col.filter.list && Array.isArray(col.filter.list)) {
                    const valueColorMap = {}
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
