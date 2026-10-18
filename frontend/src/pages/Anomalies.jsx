import React, { useEffect, useState } from 'react'
import { getAnomalies, listSessions } from '../api/client'
import { Badge, Spinner, EmptyState, Pagination, ScoreBar } from '../components/UI'
import { AlertTriangle } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'

export default function Anomalies() {
  const [searchParams] = useSearchParams()
  const [sessions, setSessions] = useState([])
  const [sessionId, setSessionId] = useState(searchParams.get('session_id') || '')
  const [anomalies, setAnomalies] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pages, setPages] = useState(1)
  const [loading, setLoading] = useState(false)
  const [minScore, setMinScore] = useState(0)
  const [expandedRow, setExpandedRow] = useState(null)

  useEffect(() => { listSessions().then(setSessions).catch(console.error) }, [])

  const fetchData = async (p = 1) => {
    if (!sessionId) return
    setLoading(true)
    try {
      const data = await getAnomalies({ session_id: sessionId, page: p, page_size: 50, min_score: minScore })
      setAnomalies(data.anomalies || [])
      setTotal(data.total || 0)
      setPages(data.pages || 1)
      setPage(p)
    } catch (e) { console.error(e) }
    finally { setLoading(false) }
  }

  useEffect(() => { fetchData(1) }, [sessionId, minScore])

  return (
    <>
      <div className="page-header">
        <div className="page-title"><AlertTriangle size={20} /> Anomalies</div>
        <div className="page-subtitle">Log entries flagged by Isolation Forest</div>
      </div>

      <div className="filters-bar">
        <select className="select" value={sessionId} onChange={e => setSessionId(e.target.value)} style={{ minWidth: 220 }}>
          <option value="">Select session…</option>
          {sessions.map(s => <option key={s.session_id} value={s.session_id}>{s.name}</option>)}
        </select>

        <label style={{ fontSize: 13, color: 'var(--text-secondary)', display: 'flex', alignItems: 'center', gap: 8 }}>
          Min Score:
          <input type="range" min="0" max="0.9" step="0.05" value={minScore}
            onChange={e => setMinScore(parseFloat(e.target.value))}
            style={{ width: 100 }} />
          <span style={{ minWidth: 30, color: 'var(--accent-blue)' }}>{Math.round(minScore * 100)}%</span>
        </label>

        <span style={{ fontSize: 12, color: 'var(--text-muted)', marginLeft: 'auto' }}>
          {total.toLocaleString()} anomalies
        </span>
      </div>

      <div className="page-body">
        {!sessionId ? (
          <div className="card"><div className="card-body">
            <EmptyState icon={AlertTriangle} title="Select a session" description="Choose a session to view its anomalies" />
          </div></div>
        ) : loading ? (
          <div className="flex-center" style={{ height: '40vh' }}><Spinner size={40} /></div>
        ) : anomalies.length === 0 ? (
          <div className="card"><div className="card-body">
            <EmptyState icon={AlertTriangle} title="No anomalies found" description="Try lowering the minimum score threshold" />
          </div></div>
        ) : (
          <div className="card">
            <div className="table-container">
              <table className="table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Timestamp</th>
                    <th>Level</th>
                    <th>Service</th>
                    <th>Message</th>
                    <th style={{ minWidth: 120 }}>Anomaly Score</th>
                  </tr>
                </thead>
                <tbody>
                  {anomalies.map((a, i) => {
                    const isExp = expandedRow === (a._id || i)
                    return (
                      <React.Fragment key={a._id || i}>
                        <tr
                          style={{
                            background: a.anomaly_score > 0.8 ? 'rgba(239,68,68,0.07)' : 'rgba(249,115,22,0.04)',
                            cursor: 'pointer'
                          }}
                          onClick={() => setExpandedRow(isExp ? null : (a._id || i))}
                        >
                          <td className="text-xs text-muted mono">{a.line_number}</td>
                          <td className="mono text-xs" style={{ whiteSpace: 'nowrap' }}>
                            {a.timestamp ? new Date(a.timestamp).toLocaleString() : '—'}
                          </td>
                          <td><Badge level={a.level} /></td>
                          <td className="text-sm">{a.service || '—'}</td>
                          <td style={{ maxWidth: 400, fontSize: 12 }}>
                            <span className="truncate" style={{ display: 'block', color: 'var(--text-primary)' }}>
                              {a.message}
                            </span>
                          </td>
                          <td><ScoreBar score={a.anomaly_score || 0} /></td>
                        </tr>
                        {isExp && (
                          <tr>
                            <td colSpan={6} style={{ padding: 0 }}>
                              <div style={{ background: 'var(--bg-secondary)', padding: '12px 16px', borderBottom: '1px solid var(--border)' }}>
                                <div style={{ fontSize: 11, color: 'var(--text-muted)', marginBottom: 6 }}>Raw log line:</div>
                                <div style={{ fontFamily: 'monospace', fontSize: 12, color: 'var(--text-secondary)', whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>
                                  {a.raw_text}
                                </div>
                              </div>
                            </td>
                          </tr>
                        )}
                      </React.Fragment>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <Pagination page={page} pages={pages} onChange={fetchData} />
          </div>
        )}
      </div>
    </>
  )
}
