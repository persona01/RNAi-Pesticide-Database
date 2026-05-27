import { ref, computed, watch, unref, type Ref } from 'vue'
import type { SearchColumn } from './searchTableTypes'

type UseColumnManagerProps = {
    columns: Ref<SearchColumn[]> | SearchColumn[]
    defaultSelectedColumns: Ref<string[]> | string[]
}

export function useColumnManager(props: UseColumnManagerProps, originalFilteredDataSource) {
    const columnsSource = computed<SearchColumn[]>(() => unref(props.columns) || [])
    const defaultSelectedColumnsSource = computed<string[]>(() => unref(props.defaultSelectedColumns) || [])

    const sortByTableOrder = (keys: string[]) => {
        const columns = columnsSource.value
        const knownKeys = new Set(columns.map(col => col.key))
        return [...new Set(keys.filter(key => knownKeys.has(key)))].sort((a, b) => {
            const indexA = columns.findIndex(col => col.key === a)
            const indexB = columns.findIndex(col => col.key === b)
            return indexA - indexB
        })
    }

    const internalSelectedColumns = ref<string[]>(sortByTableOrder([...defaultSelectedColumnsSource.value]))
    const lockedSearchColumns = ref<string[]>([])
    const dynamicSelectorWidth = ref<number>(200)

    // Keep the selector in the same order as the table headers.
    const nonEmptyColumns = computed(() => {
        return columnsSource.value
    })

    // Toggle column lock for searching
    const toggleLock = (key: string) => {
        const index = lockedSearchColumns.value.indexOf(key)
        if (index > -1) {
            lockedSearchColumns.value.splice(index, 1)
        } else {
            lockedSearchColumns.value.push(key)
        }
    }

    // Dynamic Search Placeholder
    const searchPlaceholder = computed(() => {
        if (lockedSearchColumns.value.length === 0) {
            return 'Enter Search Content'
        }
        const titles = lockedSearchColumns.value.map(key => {
            const col = columnsSource.value.find(c => c.key === key)
            return col ? col.title : key
        })
        return `Search for ${titles.join(', ')}`
    })

    // Helper: Measure text width
    const getTextWidth = (text, font = '14px Arial') => {
        const canvas = document.createElement('canvas')
        const context = canvas.getContext('2d')
        if (context) {
            context.font = font
            return context.measureText(text).width
        }
        return 0
    }

    // Calculate selector width based on selected columns
    const calculateSelectorWidth = () => {
        const basePadding = 100
        if (internalSelectedColumns.value.length === 0) {
            dynamicSelectorWidth.value = 220
            return
        }

        const firstColKey = internalSelectedColumns.value[0]
        const firstCol = columnsSource.value.find(c => c.key === firstColKey)
        const text = firstCol ? firstCol.title : firstColKey

        // Measure text width (Updated font size reference)
        const textWidth = getTextWidth(text, '16px "Helvetica Neue", Helvetica, Arial, sans-serif')

        const extraTagWidth = internalSelectedColumns.value.length > 1 ? 40 : 0

        dynamicSelectorWidth.value = Math.max(180, textWidth + basePadding + extraTagWidth)
    }

    // Handle Select change (Select All + Sorting logic)
    const handleColumnChange = (val: string[]) => {
        if (val.includes('__ALL__')) {
            internalSelectedColumns.value = [...columnsSource.value.map(col => col.key)]
            return
        }

        internalSelectedColumns.value = sortByTableOrder(val)
    }

    watch(columnsSource, () => {
        const candidate: string[] = internalSelectedColumns.value.length
            ? [...internalSelectedColumns.value]
            : [...defaultSelectedColumnsSource.value]
        internalSelectedColumns.value = sortByTableOrder(candidate.length ? candidate : columnsSource.value.map(col => col.key))
    }, { flush: 'post', deep: true, immediate: true })

    watch(internalSelectedColumns, () => {
        calculateSelectorWidth()
    }, { flush: 'post', deep: true, immediate: true })

    return {
        internalSelectedColumns,
        lockedSearchColumns,
        nonEmptyColumns,
        searchPlaceholder,
        dynamicSelectorWidth,
        toggleLock,
        handleColumnChange
    }
}
