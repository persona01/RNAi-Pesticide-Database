import axios from 'axios'

export const api = axios.create({
    baseURL: '/api',
    timeout: 15000,
})

export const downloadsEnabled = true

const HEATMAP_TIMEOUT = 60000

const normalizeApiSortOrder = (sortOrder) => {
    if (sortOrder === 'ascend' || sortOrder === 'asc') return 'asc'
    if (sortOrder === 'descend' || sortOrder === 'desc') return 'desc'
    return ''
}

export async function fetchTableData(table, { page = 1, perPage = 20, q = '', column = '', searchColumns = [], sortBy = '', sortOrder = '', filters = {}, fields = [] } = {}) {
    const res = await api.get(`/${table}`, {
        params: {
            page,
            per_page: perPage,
            q,
            column,
            search_columns: Array.isArray(searchColumns) && searchColumns.length ? searchColumns.join(',') : undefined,
            sort_by: sortBy,
            sort_order: normalizeApiSortOrder(sortOrder),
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
        timeout: HEATMAP_TIMEOUT,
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

// The landing page draws three aggregates. One request fills all of them, the
// result is reused for a minute, and concurrent callers share the in-flight
// request so a remount cannot fire the same query twice.
const HOMEPAGE_STATS_TTL_MS = 60 * 1000
let homepageStatsCache = { at: 0, promise: null }

export function fetchHomepageStats({ force = false } = {}) {
    const now = Date.now()
    if (!force && homepageStatsCache.promise && now - homepageStatsCache.at < HOMEPAGE_STATS_TTL_MS) {
        return homepageStatsCache.promise
    }
    const promise = api.get('/stats/homepage')
        .then((res) => res.data)
        .catch(async (error) => {
            // A rolling deploy can serve a new shell against an older backend.
            // Fall back to the three endpoints that version does have.
            if (error?.response?.status !== 404) throw error
            const [home, pests, genes] = await Promise.all([
                api.get('/stats/home'),
                api.get('/stats/pests'),
                api.get('/stats/genes'),
            ])
            return {
                home: home.data,
                pests: pests.data?.data || [],
                genes: genes.data?.data || [],
            }
        })
    homepageStatsCache = { at: now, promise }
    promise.catch(() => {
        if (homepageStatsCache.promise === promise) homepageStatsCache = { at: 0, promise: null }
    })
    return promise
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

const buildDownloadUrl = (path, params = {}) => {
    const searchParams = new URLSearchParams()

    for (const [key, value] of Object.entries(params)) {
        if (value === undefined || value === null || value === '') continue
        searchParams.set(key, String(value))
    }

    const queryString = searchParams.toString()
    return queryString ? `/api/download/${path}?${queryString}` : `/api/download/${path}`
}

const triggerBrowserDownload = (url) => {
    if (typeof document === 'undefined') {
        return url
    }

    const link = document.createElement('a')
    link.href = url
    link.rel = 'noopener'
    link.style.display = 'none'
    document.body.appendChild(link)
    link.click()
    document.body.removeChild(link)
    return url
}


export function downloadFullDatabase() {
    return triggerBrowserDownload(buildDownloadUrl('all'))
}

export function downloadTableData(table, format, { q = '', column = '', sortBy = '', sortOrder = '', filters = {} } = {}) {
    const url = buildDownloadUrl(`${encodeURIComponent(table)}/${encodeURIComponent(format)}`, {
        q,
        column,
        sort_by: sortBy,
        sort_order: normalizeApiSortOrder(sortOrder),
        filters: JSON.stringify(filters || {}),
    })
    return triggerBrowserDownload(url)
}


export async function highlightSequence(rna_seq, mrna_seq) {
    const res = await api.post('/highlight_sequence', { rna_seq, mrna_seq })
    return res.data
}
