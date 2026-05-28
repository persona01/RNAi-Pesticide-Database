/**
 * Utility composable for exporting data to CSV or XLSX formats.
 * Handles data cleaning (removing 'key' field) and dynamic library loading.
 */
export function useDataDownload() {
    /**
     * Core export handler
     * @param {Array} dataSource - The array of objects to export
     * @param {Object} options - Export options
     * @param {'csv' | 'xlsx'} options.format - File format
     * @param {string} options.fileName - Base file name (without extension)
     */
    const handleExport = async (dataSource, { format = 'csv', fileName = 'data' } = {}) => {
        if (!dataSource || dataSource.length === 0) {
            console.warn('No data available for export');
            return;
        }

        // 1. Clean data: Remove the internal `key` field and keep the source immutable.
        const cleanData = dataSource.map((item) => {
            const cleanItem = { ...item };
            delete cleanItem.key;
            return cleanItem;
        });

        if (format === 'xlsx') {
            // Dynamic import to keep bundle size small
            const XLSX = await import('xlsx').then(m => m.default || m);

            const worksheet = XLSX.utils.json_to_sheet(cleanData);
            const workbook = XLSX.utils.book_new();
            XLSX.utils.book_append_sheet(workbook, worksheet, 'Data');

            XLSX.writeFile(workbook, `${fileName}.xlsx`);
        } else {
            // Default to CSV using papaparse
            const Papa = (await import('papaparse')).default;
            const csv = Papa.unparse(cleanData);

            // Add BOM for Excel UTF-8 compatibility
            const blob = new Blob(['\uFEFF' + csv], { type: 'text/csv;charset=utf-8;' });
            const url = URL.createObjectURL(blob);

            const link = document.createElement('a');
            link.href = url;
            link.download = `${fileName}.csv`;

            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);

            URL.revokeObjectURL(url);
        }
    };

    return {
        handleExport
    };
}
