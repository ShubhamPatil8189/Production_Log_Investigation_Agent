import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 30000,
})

// ── Sessions & Upload ─────────────────────────────────────────────────────────
export const uploadLog = (file, onProgress) => {
  const form = new FormData()
  form.append('file', file)
  return api.post('/upload', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
    onUploadProgress: onProgress,
  })
}

export const listSessions = () => api.get('/sessions').then(r => r.data)
export const getSession = (id) => api.get(`/sessions/${id}`).then(r => r.data)
export const deleteSession = (id) => api.delete(`/sessions/${id}`).then(r => r.data)

// ── Logs ──────────────────────────────────────────────────────────────────────
export const getLogs = (params) => api.get('/logs', { params }).then(r => r.data)
export const getAnomalies = (params) => api.get('/logs/anomalies', { params }).then(r => r.data)

// ── Incidents ─────────────────────────────────────────────────────────────────
export const getIncidents = (params) => api.get('/incidents', { params }).then(r => r.data)

// ── Reports ───────────────────────────────────────────────────────────────────
export const getReports = (params) => api.get('/reports', { params }).then(r => r.data)
export const getReport = (id) => api.get(`/reports/${id}`).then(r => r.data)

// ── Stats ─────────────────────────────────────────────────────────────────────
export const getStats = (session_id) =>
  api.get('/stats', { params: session_id ? { session_id } : {} }).then(r => r.data)

// ── WebSocket ─────────────────────────────────────────────────────────────────
export const createProgressSocket = (sessionId, onMessage, onClose) => {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const ws = new WebSocket(`${proto}//${window.location.host}/ws/progress/${sessionId}`)
  ws.onmessage = (e) => {
    try { onMessage(JSON.parse(e.data)) }
    catch { onMessage({ type: 'raw', message: e.data }) }
  }
  ws.onclose = onClose
  ws.onerror = (err) => console.error('WS error', err)
  return ws
}

export default api
