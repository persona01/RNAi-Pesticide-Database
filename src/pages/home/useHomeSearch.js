import { ref, computed, watch } from 'vue';
import { useRouter } from 'vue-router';
import { globalSearch } from '../../api/api.js';
import { searchColumns } from './home-static-data';

export function useHomeSearch() {
    const router = useRouter();

    const CATEGORY_ROUTES = {
        sigs: { label: 'SIGS', routeName: 'sigs' },
        higs: { label: 'HIGS', routeName: 'higs' },
        migs: { label: 'MIGS', routeName: 'migs' },
        vigs: { label: 'VIGS', routeName: 'vigs' },
        others: { label: 'Others', routeName: 'others' },
    };

    const normalizeCategory = (category) => {
        const key = String(category || '').toLowerCase().trim();
        return CATEGORY_ROUTES[key] ? { key, ...CATEGORY_ROUTES[key] } : null;
    };

    // 1. State
    const searchKeyword = ref('');
    const selectedColumn = ref(searchColumns[0]);
    const selectedCategory = ref(null);
    const inputOptions = ref([]);
    const isSearchHovered = ref(false);
    const isLoading = ref(false);
    const isDropdownSuppressed = ref(false);

    const searchCountsData = ref({});

    let searchTimer = null;

    const doSearch = async (keyword) => {
        if (!keyword) {
            searchCountsData.value = {};
            inputOptions.value = [];
            return;
        }

        isLoading.value = true;
        try {
            const columnValue = selectedColumn.value.value === 'all'
                ? ''
                : selectedColumn.value.value;

            const result = await globalSearch(keyword, columnValue);
            searchCountsData.value = result.counts || {};
            inputOptions.value = result.suggestions || [];
        } catch (error) {
            console.error('Search error:', error);
            searchCountsData.value = {};
            inputOptions.value = [];
        } finally {
            isLoading.value = false;
        }
    };

    watch(searchKeyword, (val) => {
        if (searchTimer) clearTimeout(searchTimer);
        isDropdownSuppressed.value = false;

        if (!val) {
            searchCountsData.value = {};
            inputOptions.value = [];
            return;
        }

        searchTimer = setTimeout(() => {
            doSearch(val);
        }, 300);
    });

    // 4. Computed Properties
    const completionSuggestion = computed(() => {
        const val = searchKeyword.value;
        if (!val || inputOptions.value.length === 0) return '';

        const firstMatch = inputOptions.value[0];
        if (firstMatch.toLowerCase().startsWith(val.toLowerCase()) && val.length < firstMatch.length) {
            return val + firstMatch.slice(val.length);
        }
        return '';
    });

    const searchCounts = computed(() => {
        return searchCountsData.value;
    });

    const hasSearchResults = computed(() => {
        return searchKeyword.value && Object.values(searchCounts.value).some(c => c > 0);
    });

    const showDropdown = computed(() => {
        const hasInput = !!searchKeyword.value.trim();
        return hasSearchResults.value && !isDropdownSuppressed.value && (isSearchHovered.value || hasInput);
    });

    // 5. Methods
    const handleTab = () => {
        const suggestion = completionSuggestion.value;
        if (suggestion) {
            searchKeyword.value = suggestion;
        }
    };

    const selectCategory = (category) => {
        const normalized = normalizeCategory(category);
        if (!normalized) return;

        selectedCategory.value = normalized;
        isDropdownSuppressed.value = true;
    };

    const clearSelectedCategory = () => {
        selectedCategory.value = null;
        isDropdownSuppressed.value = false;
    };

    const showSearchDropdown = () => {
        isSearchHovered.value = true;
        isDropdownSuppressed.value = false;
    };

    const hideSearchDropdown = () => {
        isSearchHovered.value = false;
    };

    const goToSearchPage = () => {
        const trimmedKeyword = searchKeyword.value.trim();

        if (selectedCategory.value) {
            router.push({
                name: selectedCategory.value.routeName,
                query: trimmedKeyword ? { search: trimmedKeyword } : {},
            });
            return;
        }

        router.push(trimmedKeyword ? `/others?search=${encodeURIComponent(trimmedKeyword)}` : '/others');
    };

    return {
        searchKeyword,
        selectedColumn,
        selectedCategory,
        inputOptions,
        isSearchHovered,
        completionSuggestion,
        searchCounts,
        showDropdown,
        handleTab,
        selectCategory,
        clearSelectedCategory,
        showSearchDropdown,
        hideSearchDropdown,
        goToSearchPage
    };
}

