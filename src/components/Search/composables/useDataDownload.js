import { ref, computed } from 'vue';
import * as XLSX from 'xlsx';

export function useDataDownload() {
    // State
    const isDrawerOpen = ref(false);
    const downloadList = ref([]); // Array of record objects

    // Computed
    const isAllSelected = (currentDataSource) => {
        if (!currentDataSource || currentDataSource.length === 0) return false;
        // Check if all items in current source are in download list
        return currentDataSource.every(item =>
            downloadList.value.some(d => d.key === item.key)
        );
    };

    // Actions
    const toggleDrawer = () => {
        isDrawerOpen.value = !isDrawerOpen.value;
    };

    const openDrawer = () => {
        isDrawerOpen.value = true;
    };

    const closeDrawer = () => {
        isDrawerOpen.value = false;
    };

    const addToDownload = (record) => {
        if (!downloadList.value.some(item => item.key === record.key)) {
            downloadList.value.push(record);
        }
        openDrawer();
    };

    const removeFromDownload = (record) => {
        const index = downloadList.value.findIndex(item => item.key === record.key);
        if (index > -1) {
            downloadList.value.splice(index, 1);
        }
    };

    const resetList = () => {
        downloadList.value = [];
    };

    const toggleSelectAll = (currentDataSource, isSelected) => {
        if (isSelected) {
            // Add all from current source that aren't already in list
            currentDataSource.forEach(item => {
                if (!downloadList.value.some(d => d.key === item.key)) {
                    downloadList.value.push(item);
                }
            });
        } else {
            // Remove all elements belonging to currentDataSource from the list?
            // Or just remove them? The requirement says "Add all", usually unchecking "All" removes them.
            // But let's assume it removes those that are in the current view.
            const keysToRemove = new Set(currentDataSource.map(item => item.key));
            downloadList.value = downloadList.value.filter(item => !keysToRemove.has(item.key));
        }
    };

    const handleDownload = (fileName = 'data.xlsx') => {
        if (downloadList.value.length === 0) return;

        // Create worksheet
        const ws = XLSX.utils.json_to_sheet(downloadList.value);

        // Create workbook
        const wb = XLSX.utils.book_new();
        XLSX.utils.book_append_sheet(wb, ws, "Data");

        // Generate export
        XLSX.writeFile(wb, fileName);
    };

    return {
        isDrawerOpen,
        downloadList,
        toggleDrawer,
        openDrawer,
        closeDrawer,
        addToDownload,
        removeFromDownload,
        resetList,
        toggleSelectAll,
        handleDownload
    };
}
