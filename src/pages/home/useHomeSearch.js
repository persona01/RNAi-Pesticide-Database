import { ref, computed, watch, onMounted } from 'vue';
import { useRouter } from 'vue-router';
import { globalSearch } from '../../api/api.js';
import { searchColumns } from './home-static-data';

export function useHomeSearch() {
    const router = useRouter();

    // 1. State
    const searchKeyword = ref('');
    const selectedColumn = ref(searchColumns[0]);
    const inputOptions = ref([]);
    const isSearchHovered = ref(false);
    const isLoading = ref(false);

    // 搜索结果计数 (从 API 返回)
    const searchCountsData = ref({});

    // 防抖定时器
    let searchTimer = null;

    // 2. 搜索逻辑 (调用后端 API — 后端已内置 RapidFuzz 模糊兜底)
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

    // 3. 防抖搜索 (keyword 变化时)
    watch(searchKeyword, (val) => {
        if (searchTimer) clearTimeout(searchTimer);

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
        return hasSearchResults.value && isSearchHovered.value;
    });

    // 5. Methods
    const handleTab = () => {
        const suggestion = completionSuggestion.value;
        if (suggestion) {
            searchKeyword.value = suggestion;
        }
    };

    const selectCategory = (category) => {
        const cat = category.toLowerCase().trim();
        let routeName = '';

        if (cat === 'sigs') {
            routeName = 'sigs';
        } else if (cat === 'higs') {
            routeName = 'higs';
        } else if (cat === 'migs') {
            routeName = 'migs';
        } else if (cat === 'vigs') {
            routeName = 'vigs';
        } else if (cat === 'others' || cat === 'potential-target-genes') {
            routeName = 'potential-target-genes';
        }

        if (routeName) {
            router.push({
                name: routeName,
                query: { search: searchKeyword.value }
            });
        } else {
            // Fallback to Others or just do nothing if unknown
            router.push({
                path: '/potential-target-genes',
                query: { q: searchKeyword.value }
            });
        }
    };

    return {
        searchKeyword,
        selectedColumn,
        inputOptions,
        isSearchHovered,
        completionSuggestion,
        searchCounts,
        showDropdown,
        handleTab,
        selectCategory
    };
}

