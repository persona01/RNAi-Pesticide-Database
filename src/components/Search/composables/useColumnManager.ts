import { ref, computed, watch } from 'vue'

export function useColumnManager(props, originalFilteredDataSource) {
    const internalSelectedColumns = ref([...props.defaultSelectedColumns])
    const lockedSearchColumns = ref([])
    const dynamicSelectorWidth = ref(200)

    // Calculate non-empty columns
    const nonEmptyColumns = computed(() => {
        if (!originalFilteredDataSource.value.length) {
            return props.columns
        }
        return props.columns.filter((column) => {
            const dataIndex = column.dataIndex || column.key
            return originalFilteredDataSource.value.some((record) => {
                const value = record[dataIndex]
                return value !== null && value !== undefined && value !== ''
            })
        })
    })

    // Toggle column lock for searching
    const toggleLock = (key) => {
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
            const col = props.columns.find(c => c.key === key)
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
        const firstCol = props.columns.find(c => c.key === firstColKey)
        const text = firstCol ? firstCol.title : firstColKey

        // Measure text width (Updated font size reference)
        const textWidth = getTextWidth(text, '16px "Helvetica Neue", Helvetica, Arial, sans-serif')

        const extraTagWidth = internalSelectedColumns.value.length > 1 ? 40 : 0

        dynamicSelectorWidth.value = Math.max(180, textWidth + basePadding + extraTagWidth)
    }

    // Handle Select change (Select All + Sorting logic)
    const handleColumnChange = (val) => {
        if (val.includes('__ALL__')) {
            const allKeys = nonEmptyColumns.value.map(c => c.key)
            internalSelectedColumns.value = allKeys
            return
        }

        // Sort selected columns by their original order
        const sortedVal = [...val].sort((a, b) => {
            const indexA = nonEmptyColumns.value.findIndex(col => col.key === a)
            const indexB = nonEmptyColumns.value.findIndex(col => col.key === b)
            return indexA - indexB
        })

        internalSelectedColumns.value = sortedVal
    }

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
