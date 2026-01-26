import { ref, computed, watch, onMounted } from 'vue';
import { useRouter } from 'vue-router';
import Papa from 'papaparse';
import { searchColumns } from './home-static-data';

export function useHomeSearch() {
    const router = useRouter();

    // 1. State
    const searchKeyword = ref('');
    const selectedColumn = ref(searchColumns[0]);
    const inputOptions = ref([]);
    const isSearchHovered = ref(false);
    const isLoading = ref(false);

    // Data Store
    const allData = ref({
        SIGS: [],
        HIGS: [],
        MIGS: [],
        VIGS: [],
        OTHERS: []
    });

    // 2. Data Loading
    const loadAllData = async () => {
        isLoading.value = true;
        const files = [
            { key: 'SIGS', path: '/data/SIGS.csv' },
            { key: 'HIGS', path: '/data/HIGS.csv' },
            { key: 'MIGS', path: '/data/MIGS.csv' },
            { key: 'VIGS', path: '/data/VIGS.csv' },
            { key: 'OTHERS', path: '/data/OTHERS.csv' }
        ];

        try {
            const promises = files.map(file => fetch(file.path).then(res => res.text()));
            const results = await Promise.all(promises);

            results.forEach((csvText, index) => {
                Papa.parse(csvText, {
                    header: true,
                    skipEmptyLines: true,
                    complete: (results) => {
                        allData.value[files[index].key] = results.data.map(item => ({
                            ...item,
                            category: files[index].key
                        }));
                    }
                });
            });
        } catch (error) {
            console.error('Error loading data:', error);
        } finally {
            isLoading.value = false;
        }
    };

    onMounted(() => {
        loadAllData();
    });

    // 3. Autocomplete Logic (Watch)
    watch(searchKeyword, (val) => {
        if (!val) {
            inputOptions.value = [];
            return;
        }

        const needle = val.toLowerCase();
        const suggestions = new Set();
        const searchFields = selectedColumn.value.value === 'all'
            ? ['Target Pest', 'Pest Order', 'Target Gene', 'Gene Type', 'PMID']
            : [selectedColumn.value.value];

        Object.values(allData.value).flat().forEach(row => {
            searchFields.forEach(field => {
                if (row[field] && String(row[field]).toLowerCase().includes(needle)) {
                    suggestions.add(String(row[field]));
                }
            });
        });

        // Limit suggestions to top 10
        inputOptions.value = Array.from(suggestions).slice(0, 10);
    });

    // 4. Computed Properties
    const completionSuggestion = computed(() => {
        const val = searchKeyword.value;
        if (!val || inputOptions.value.length === 0) return '';

        const firstMatch = inputOptions.value[0];
        // If input matches start of suggestion
        if (firstMatch.toLowerCase().startsWith(val.toLowerCase()) && val.length < firstMatch.length) {
            // Return full suggestion with original casing
            return val + firstMatch.slice(val.length);
        }
        return '';
    });

    const searchCounts = computed(() => {
        if (!searchKeyword.value) return {};

        const counts = {};
        const needle = searchKeyword.value.toLowerCase();
        const searchFields = selectedColumn.value.value === 'all'
            ? ['Target Pest', 'Pest Order', 'Target Gene', 'Gene Type', 'PMID']
            : [selectedColumn.value.value];

        Object.entries(allData.value).forEach(([key, rows]) => {
            const count = rows.filter(row => {
                return searchFields.some(field =>
                    row[field] && String(row[field]).toLowerCase().includes(needle)
                );
            }).length;
            counts[key] = count;
        });
        return counts;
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
        let routeName = 'sigs';
        switch (category) {
            case 'SIGS': routeName = 'sigs'; break;
            case 'HIGS': routeName = 'higs'; break;
            case 'MIGS': routeName = 'migs'; break;
            case 'VIGS': routeName = 'vigs'; break;
            case 'OTHERS': routeName = 'potential-target-genes'; break;
        }
        router.push({
            name: routeName,
            query: { search: searchKeyword.value }
        });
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
