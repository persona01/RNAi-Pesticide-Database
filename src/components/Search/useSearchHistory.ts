import { ref, watch, onMounted, onBeforeUnmount, type Ref } from 'vue'

export function useSearchHistory(initialSearchText: Ref<string>) {
    const searchHistory = ref<string[]>([])
    const searchWrapperRef = ref<HTMLElement | null>(null)
    const searchWrapperWidth = ref<number>(0)
    let searchResizeObserver: ResizeObserver | null = null

    // Light color palette for history tags
    const historyColorPalette = [
        '#FFEBEE', '#FCE4EC', '#F3E5F5', '#EDE7F6', '#E8EAF6',
        '#E3F2FD', '#E1F5FE', '#E0F7FA', '#E0F2F1', '#E8F5E9',
        '#F1F8E9', '#F9FBE7', '#FFFDE7', '#FFF8E1', '#FFF3E0',
        '#FBE9E7', '#EFEBE9', '#ECEFF1',
    ]

    const getHistoryColor = (index: number) => {
        return historyColorPalette[index % historyColorPalette.length]
    }

    const getTextWidth = (text, font = '15px Arial') => {
        const canvas = document.createElement('canvas')
        const context = canvas.getContext('2d')
        if (context) {
            context.font = font
            return context.measureText(text).width
        }
        return 0
    }

    // Check if history exceeds available width
    const checkHistoryCapacity = () => {
        if (!searchWrapperWidth.value || searchHistory.value.length === 0) return

        const maxAllowed = searchWrapperWidth.value

        const computeTotal = () => {
            return searchHistory.value.reduce((acc, item) => {
                // Estimate: TextWidth + ~28px (padding + margin)
                const w = getTextWidth(item) + 28
                return acc + w
            }, 0)
        }

        // Remove oldest (last item) until it fits
        while (searchHistory.value.length > 0 && computeTotal() > maxAllowed) {
            searchHistory.value.pop()
        }
    }

    const saveSearch = (text: string | null | undefined) => {
        const searchValue = text ? text.trim() : initialSearchText.value.trim()
        if (!searchValue) return

        // Update the ref passed from parent if needed
        if (initialSearchText.value !== searchValue) {
            initialSearchText.value = searchValue
        }

        if (searchHistory.value.includes(searchValue)) {
            searchHistory.value = searchHistory.value.filter(
                (item) => item !== searchValue
            )
        }
        searchHistory.value.unshift(searchValue)

        checkHistoryCapacity()

        // Fallback maximum limit
        if (searchHistory.value.length > 20) {
            searchHistory.value.pop()
        }
    }

    const removeSearchHistory = (index: number) => {
        searchHistory.value.splice(index, 1)
    }

    const initSearchResizeObserver = () => {
        if (searchWrapperRef.value) {
            searchResizeObserver = new ResizeObserver((entries) => {
                for (const entry of entries) {
                    searchWrapperWidth.value = entry.contentRect.width
                    checkHistoryCapacity()
                }
            })
            searchResizeObserver.observe(searchWrapperRef.value)
        }
    }

    watch(searchHistory, () => {
        checkHistoryCapacity()
    }, { deep: true })

    onMounted(() => {
        initSearchResizeObserver()
    })

    onBeforeUnmount(() => {
        if (searchResizeObserver) {
            searchResizeObserver.disconnect()
        }
    })

    return {
        searchHistory,
        searchWrapperRef,
        saveSearch,
        removeSearchHistory,
        getHistoryColor
    }
}
