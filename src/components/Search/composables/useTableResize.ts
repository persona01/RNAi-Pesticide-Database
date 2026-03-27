import { ref, computed, onMounted, onBeforeUnmount } from 'vue'

export function useTableResize(nonEmptyColumns, internalSelectedColumns) {
    const tableContainerWidth = ref(0)
    let resizeObserver = null

    const initResizeObserver = () => {
        // Note: We assume the table has class 'fixedTable'
        const tableContainer = document.querySelector('.fixedTable')
        if (tableContainer) {
            let timeoutId: any = null

            resizeObserver = new ResizeObserver((entries) => {
                // Debounce only: Wait until the layout settles (e.g. animation ends)
                // This prevents jank during the 300ms drawer transition
                if (timeoutId) clearTimeout(timeoutId)
                timeoutId = setTimeout(() => {
                    for (const entry of entries) {
                        tableContainerWidth.value = entry.contentRect.width
                    }
                }, 100)
            })
            resizeObserver.observe(tableContainer)
        }
    }

    onMounted(() => {
        initResizeObserver()
    })

    onBeforeUnmount(() => {
        if (resizeObserver) {
            resizeObserver.disconnect()
        }
    })

    const displayedColumns = computed(() => {
        let cols = nonEmptyColumns.value.filter((c) =>
            internalSelectedColumns.value.includes(c.key)
        )

        // Dynamic width adjustment
        if (tableContainerWidth.value > 0) {
            if (cols.length <= 10) {
                const totalCurrentWidth = cols.reduce(
                    (sum, col) => sum + (col.width || 120),
                    0
                )
                // Reserve space for Action column (100px) + buffer (20px)
                const actionColWidth = 100
                const availableWidth = tableContainerWidth.value - actionColWidth - 20

                const scale = availableWidth / totalCurrentWidth
                cols = cols.map((col) => ({
                    ...col,
                    width: Math.floor((col.width || 120) * scale),
                }))
            } else {
                // Force min width if too many columns
                cols = cols.map((col) => ({
                    ...col,
                    width: col.width || 150,
                }))
            }
        }

        // Inject getPopupContainer into filter configs so dropdown renders
        // inside .table-container-inner (enabling CSS overrides for scrollbar)
        cols = cols.map((col) => {
            if (col.filter) {
                return {
                    ...col,
                    filter: {
                        ...col.filter,
                        getPopupContainer: (trigger: HTMLElement) =>
                            trigger.closest('.table-container-inner') || document.body,
                    },
                }
            }
            return col
        })

        // Add Action Column
        const actionColumn = {
            title: '',
            key: 'action',
            fixed: 'left',
            width: 100,
            align: 'center',
        }

        return [actionColumn, ...cols]
    })


    return {
        tableContainerWidth,
        displayedColumns
    }
}
