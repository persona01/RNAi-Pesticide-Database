import { api } from './api.js'
import { AI_ARTICLE_SEARCH_SESSION_HEADER, getAIArticleSearchSessionId } from '../utils/aiArticleSearchSession.js'

export const workbenchHeaders = () => ({
  [AI_ARTICLE_SEARCH_SESSION_HEADER]: getAIArticleSearchSessionId(),
})

const workspacePath = (id) => `/ai/workspaces/${encodeURIComponent(id)}`
const readerPath = (id) => `/AI_article_search/tasks/${encodeURIComponent(id)}`
const data = (response) => response.data

// Axios already supplies /api. Reader identity is required on every request.
export const workbenchApi = {
  list: (params = {}) => api.get('/ai/workspaces', { params, headers: workbenchHeaders() }).then(data),
  // Queue depth and worker liveness, used to explain a report that cannot start.
  status: () => api.get('/ai/status', { headers: workbenchHeaders(), timeout: 10000 }).then(data),
  create: (title) => api.post('/ai/workspaces', { title }, { headers: workbenchHeaders() }).then(data),
  get: (id) => api.get(workspacePath(id), { headers: workbenchHeaders() }).then(data),
  save: (id, payload) => api.put(workspacePath(id), payload, { headers: workbenchHeaders() }).then(data),
  createReport: (id, payload) => api.post(`${workspacePath(id)}/reports`, payload, { headers: workbenchHeaders() }).then(data),
  // The report runs as a background job: queue it, then poll getReport.
  runReport: (id, reportId) => api.post(`${workspacePath(id)}/reports/${encodeURIComponent(reportId)}/run`, {}, { headers: workbenchHeaders() }).then(data),
  cancelReport: (id, reportId) => api.post(`${workspacePath(id)}/reports/${encodeURIComponent(reportId)}/cancel`, {}, { headers: workbenchHeaders() }).then(data),
  getReport: (id, reportId) => api.get(`${workspacePath(id)}/reports/${encodeURIComponent(reportId)}`, { headers: workbenchHeaders(), timeout: 20000 }).then(data),
  getMatchNetwork: (id, reportId, evidenceUnitId) => api.get(`${workspacePath(id)}/reports/${encodeURIComponent(reportId)}/match-network`, { params: { source_evidence_unit_id: evidenceUnitId }, timeout: 120000, headers: workbenchHeaders() }).then(data),
  analyzeNetwork: (id, reportId, contentHash) => api.post(`${workspacePath(id)}/reports/${encodeURIComponent(reportId)}/network-analysis`, { content_hash: contentHash }, { timeout: 240000, headers: workbenchHeaders() }).then(data),
}

export const readerApi = {
  upload: (file) => {
    const body = new FormData()
    body.append('file', file)
    return api.post('/AI_article_search/extract', body, { headers: workbenchHeaders(), timeout: 120000 }).then(data)
  },
  retry: (id) => api.post(`${readerPath(id)}/retry`, {}, { headers: workbenchHeaders() }).then(data),
  get: (id) => api.get(readerPath(id), { headers: workbenchHeaders() }).then(data),
  cancel: (id) => api.post(`${readerPath(id)}/cancel`, { reason: 'user_cancelled' }, { headers: workbenchHeaders() }).then(data),
  source: (id) => api.get(`${readerPath(id)}/source`, { headers: workbenchHeaders(), responseType: 'blob' }).then(data),
}

export function workbenchError(error) {
  const status = error?.response?.status
  const payload = error?.response?.data
  // No response at all: the request never reached a service. This is what a
  // stopped backend, an unproxied /api or a dropped connection looks like, and
  // the raw axios message ("Network Error") tells the reader nothing.
  if (error?.isAxiosError && !error.response) {
    if (error?.code === 'ECONNABORTED') {
      return 'The workbench request timed out. Check that the backend is running, then try again.'
    }
    return 'Cannot reach the workbench service: the browser received no response. Check that the backend is running and that /api is proxied to it, then try again.'
  }
  if (payload?.code === 'MATERIALS_NOT_READY') return 'The selected paper has no usable extraction yet. Refresh its status and try again.'
  if (payload?.code === 'MATERIAL_CHANGED') return 'The paper extraction has changed. Refresh its status and create a new report snapshot.'
  if (status === 409) return 'This workbench was updated in another page. Your local edits are preserved; reload before saving.'
  if (status === 404) return 'The workbench or material was not found, this session cannot access it, or the workbench API is unavailable.'
  if (status === 401 || status === 403) return 'This Reader session cannot access the material or workbench.'
  // A dev-server proxy or an upstream outage answers 5xx with an HTML body, so
  // there is no server message to show and the raw status code is unhelpful.
  if (status >= 500 && (!payload || typeof payload !== 'object')) {
    return 'The workbench service is unreachable. Check that the backend is running, then try again.'
  }
  if (status === 503) return payload?.error || 'The workbench storage is unavailable. Initialize the workbench schema and try again.'
  return payload?.message || payload?.error || error?.message || 'The workbench request failed. Please try again.'
}
