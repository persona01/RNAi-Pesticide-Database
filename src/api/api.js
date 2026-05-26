
import axios from 'axios'

export const api = axios.create({
    baseURL: '/api',
    timeout: 15000,
    withCredentials: true,
})

const DOWNLOAD_TIMEOUT = 120000

export async function fetchTableData(table, { page = 1, perPage = 20, q = '', column = '', searchColumns = [], sortBy = '', sortOrder = '', filters = {}, fields = [] } = {}) {
    const res = await api.get(`/${table}`, {
        params: {
            page,
            per_page: perPage,
            q,
            column,
            search_columns: Array.isArray(searchColumns) && searchColumns.length ? searchColumns.join(',') : undefined,
            sort_by: sortBy,
            sort_order: sortOrder,
            filters: JSON.stringify(filters || {}),
            fields: Array.isArray(fields) && fields.length ? fields.join(',') : undefined,
        },
    })
    return res.data
}

export async function fetchTableSchema(table) {
    const res = await api.get(`/${table}/schema`)
    return res.data
}

export async function fetchTableFacets(table, columns = []) {
    const res = await api.get(`/${table}/facets`, {
        params: { columns: columns.join(',') },
    })
    return res.data
}


export async function fetchHeatmapLight(table, { q = '', column = '', searchColumns = [], filters = {} } = {}) {
    const res = await api.get(`/${table}/heatmap_light`, {
        params: {
            q,
            column,
            search_columns: Array.isArray(searchColumns) && searchColumns.length ? searchColumns.join(',') : undefined,
            filters: JSON.stringify(filters || {}),
        },
    })
    return res.data
}


export async function fetchRecord(table, rowId) {
    const res = await api.get(`/${table}/${rowId}`)
    return res.data
}


export async function globalSearch(q, column = '') {
    const res = await api.get('/search', {
        params: { q, column },
    })
    return res.data
}


export async function fuzzySearch(q, { table = '', column = '', threshold = 60 } = {}) {
    const res = await api.get('/fuzzy-search', {
        params: { q, table, column, threshold },
    })
    return res.data
}


export async function fetchPestStats() {
    const res = await api.get('/stats/pests')
    return res.data
}

export async function fetchGeneStats() {
    const res = await api.get('/stats/genes')
    return res.data
}

export async function fetchHomeStats() {
    const res = await api.get('/stats/home')
    return res.data
}


export async function fetchRadialTreeStats() {
    const res = await api.get('/stats/radial-tree')
    return res.data
}


export async function fetchSankeyStats(fields) {
    if (!fields || !fields.length) return { nodes: [], links: [] }
    const res = await api.get('/stats/sankey', {
        params: { fields: fields.join(',') }
    })
    return res.data
}


export async function runBlastn(params) {
    const res = await api.post('/blastn', params)
    return res.data
}


export async function downloadFullDatabase() {
    const response = await api.get('/download/all', {
        responseType: 'blob',
        timeout: DOWNLOAD_TIMEOUT,
    })

    const url = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', 'RNAi_Database_Full_Export.zip')
    document.body.appendChild(link)
    link.click()

    document.body.removeChild(link)
    window.URL.revokeObjectURL(url)
}

export async function downloadTableData(table, format, { q = '', column = '', sortBy = '', sortOrder = '', filters = {} } = {}) {
    const response = await api.get(`/download/${table}/${format}`, {
        params: {
            q,
            column,
            sort_by: sortBy,
            sort_order: sortOrder,
            filters: JSON.stringify(filters || {}),
        },
        responseType: 'blob',
        timeout: DOWNLOAD_TIMEOUT,
    })

    const url = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', `${table}_data.${format}`)
    document.body.appendChild(link)
    link.click()

    document.body.removeChild(link)
    window.URL.revokeObjectURL(url)
}

export async function fetchAuthState() {
    const res = await api.get('/auth/me')
    return res.data
}

export async function registerUser({ email, password }) {
    const res = await api.post('/auth/register', { email, password })
    return res.data
}

export async function loginWithPassword({ email, password }) {
    const res = await api.post('/auth/login', { email, password })
    return res.data
}

export async function logoutAuth() {
    const res = await api.post('/auth/logout')
    return res.data
}


export async function sendAiChatMessage(messages) {

    const res = await api.post('/ai/chat', { messages }, { timeout: 60000 })
    return res.data
}


export async function highlightSequence(rna_seq, mrna_seq) {
    const res = await api.post('/highlight_sequence', { rna_seq, mrna_seq })
    return res.data
}

