/**
 * 统一 API 服务层
 * 封装所有后端 API 调用
 */
import axios from 'axios'

// API 基础路径 (开发环境通过 Vite 代理转发到 Flask)
export const api = axios.create({
    baseURL: '/api',
    timeout: 15000,
})

/**
 * 获取表数据（支持分页 + 搜索）
 * @param {string} table - 表名 (sigs, higs, migs, vigs, others)
 * @param {Object} params
 * @param {number} [params.page=1] - 页码
 * @param {number} [params.perPage=20] - 每页条数 (0=全部)
 * @param {string} [params.q=''] - 搜索关键词
 * @param {string} [params.column=''] - 指定搜索列
 * @returns {Promise<{data: Array, total: number, page: number, per_page: number}>}
 */
export async function fetchTableData(table, { page = 1, perPage = 0, q = '', column = '' } = {}) {
    const res = await api.get(`/${table}`, {
        params: { page, per_page: perPage, q, column },
    })
    return res.data
}

/**
 * 获取单条记录
 * @param {string} table - 表名
 * @param {number|string} rowId - 行 ID
 * @returns {Promise<{data: Object}>}
 */
export async function fetchRecord(table, rowId) {
    const res = await api.get(`/${table}/${rowId}`)
    return res.data
}

/**
 * 全局搜索（跨所有表）
 * @param {string} q - 搜索关键词
 * @param {string} [column=''] - 指定搜索列
 * @returns {Promise<{counts: Object, suggestions: string[]}>}
 */
export async function globalSearch(q, column = '') {
    const res = await api.get('/search', {
        params: { q, column },
    })
    return res.data
}

/**
 * 模糊搜索（基于 RapidFuzz）
 * @param {string} q - 搜索关键词
 * @param {Object} options
 * @param {string} [options.table=''] - 指定表名
 * @param {string} [options.column=''] - 指定搜索列
 * @param {number} [options.threshold=60] - 相似度阈值
 * @returns {Promise<{counts: Object, suggestions: string[], matched_ids: Object}>}
 */
export async function fuzzySearch(q, { table = '', column = '', threshold = 60 } = {}) {
    const res = await api.get('/fuzzy-search', {
        params: { q, table, column, threshold },
    })
    return res.data
}

/**
 * 获取害虫统计数据（用于图表）
 * @returns {Promise<{data: Array<{name: string, value: number}>}>}
 */
export async function fetchPestStats() {
    const res = await api.get('/stats/pests')
    return res.data
}

/**
 * 获取系统发育树（径向树图）数据
 * @returns {Promise<{name: string, children: Array}>}
 */
export async function fetchRadialTreeStats() {
    const res = await api.get('/stats/radial-tree')
    return res.data
}

/**
 * 获取桑基图统计数据
 * @param {string[]} fields - 需要关联查询的字段列表
 * @returns {Promise<{nodes: Array, links: Array}>}
 */
export async function fetchSankeyStats(fields) {
    if (!fields || !fields.length) return { nodes: [], links: [] }
    const res = await api.get('/stats/sankey', {
        params: { fields: fields.join(',') }
    })
    return res.data
}

/**
 * 运行 BLAST 搜索
 * @param {Object} params - BLAST参数集
 * @returns {Promise<{data: Array}>}
 */
export async function runBlastn(params) {
    const res = await api.post('/blastn', params)
    return res.data
}

/**
 * 下载完整数据库 (ZIP 格式)
 */
export async function downloadFullDatabase() {
    const response = await api.get('/download/all', {
        responseType: 'blob',
    })

    // 创建一个临时链接并触发下载
    const url = window.URL.createObjectURL(new Blob([response.data]))
    const link = document.createElement('a')
    link.href = url
    link.setAttribute('download', 'RNAi_Database_Full_Export.zip')
    document.body.appendChild(link)
    link.click()

    // 清理
    document.body.removeChild(link)
    window.URL.revokeObjectURL(url)
}
/**
 * 下载指定表的数据
 * @param {string} table - 表名
 * @param {string} format - 格式 (csv, xlsx, zip)
 */
export async function downloadTableData(table, format) {
    const response = await api.get(`/download/${table}/${format}`, {
        responseType: 'blob',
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

/**
 * 发送 AI 聊天消息
 * @param {Array<{role: string, content: string}>} messages - 消息历史
 * @returns {Promise<Object>} GPT 响应对象
 */
export async function sendAiChatMessage(messages) {
    // 覆盖默认的 15s timeout，AI 回复可能较慢，特别是包含大量 system prompt 时
    const res = await api.post('/ai/chat', { messages }, { timeout: 60000 })
    return res.data
}

/**
 * 高亮显示核酸序列片段
 * @param {string} rna_seq - 搜索的小片段 (RNA)
 * @param {string} mrna_seq - 长序列基底 (mRNA)
 * @returns {Promise<{highlighted_sequence: string, match_start: number, match_end: number}>}
 */
export async function highlightSequence(rna_seq, mrna_seq) {
    const res = await api.post('/highlight_sequence', { rna_seq, mrna_seq })
    return res.data
}

/**
 * 执行 AI 生成的只读 SQL
 * @param {string} query - SQL 查询语句
 * @returns {Promise<{columns: Array, rows: Array}>}
 */
export async function executeAiSql(query) {
    const res = await api.post('/sql/execute', { query })
    return res.data
}

