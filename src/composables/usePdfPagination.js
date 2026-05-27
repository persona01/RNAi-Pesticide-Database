import { ref, computed } from 'vue'

export function usePdfPagination() {
  const currentPage = ref(1)
  const totalPages = ref(0) // Set externally when document loads

  const canPrev = computed(() => currentPage.value > 1)
  const canNext = computed(() => currentPage.value < totalPages.value)

  const applyTotalPages = (total) => {
    totalPages.value = total
    if (currentPage.value > total && total > 0) {
      currentPage.value = total
    }
  }

  const setPage = (pageNumber) => {
    if (pageNumber >= 1 && pageNumber <= totalPages.value) {
      currentPage.value = pageNumber
    }
  }

  const nextPage = () => {
    if (canNext.value) {
      currentPage.value++
    }
  }

  const prevPage = () => {
    if (canPrev.value) {
      currentPage.value--
    }
  }

  const resetPage = () => {
    currentPage.value = 1
    totalPages.value = 0
  }

  return {
    currentPage,
    totalPages,
    canPrev,
    canNext,
    applyTotalPages,
    setPage,
    nextPage,
    prevPage,
    resetPage
  }
}
