import React, { useEffect, useState } from 'react'
import { getIncidents, listSessions } from '../api/client'
import { Spinner, EmptyState, SeverityBadge, Badge, Pagination } from '../components/UI'
import { Shield, ChevronDown, ChevronUp } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'

export default function Incidents() {
  const [searchParams] = useSearchParams()
  const [sessions, setSessions] = useState([])
  const [sessionId, setSessionId] = useState(searchParams.get('session_id') || '')
  const [incidents, setIncidents] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pages, setPages] = useState(1)
  const [loading, setLoading] = useState(false)
  const [expanded, setExpanded] = useState(null)

  useEffect(() => { listSessions().then(setSessions).catch(console.error) }, [])

  const fetchData = async (p = 1) => {
    if (!sessionId) return
    setLoading(true)
    try {
      const data = await getIncidents({ session_id: sessionId, page: p })
      setIncidents(data.incidents || [])
      setTotal(data.total || 0)
      setPages(data.pages || 1)
      setPage(p)
    } catch (e) { console.error(e) }
    finally { setLoading(false) }
  }

  useEffect(() => { fetchData(1) }, [sessionId])

  return (
    <>
      <div className="page-header">
        <div className="page-title"><Shield size={20} /> Incidents</div>
        <div className="page-subtitle">Correlated anomaly groups forming incident clusters</div>
      </div>

      <div className="filters-bar">
        <select className="select" value={sessionId} onChange={e => setSessionId(e.target.value)} style={{ minWidth: 220 }}>
          <option value="">Select session…</option>
          {sessions.map(s => <option key={s.session_id} value={s.session_id}>{s.name}</option>)}
        </select>
        <span style={{ fontSize: 12, color: 'var(--text-muted)', marginLeft: 'auto' }}>{total} incidents</span>
      </div>

      <div className="page-body">
        {!sessionId ? (
          <div className="card"><div className="card-body">
            <EmptyState icon={Shield} title="Select a session" description="Choose a session to view correlated incidents" />
          </div></div>
        ) : loading ? (
          <div className="flex-center" style={{ height: '40vh' }}><Spinner size={40} /></div>
        ) : incidents.length === 0 ? (
          <div className="card"><div className="card-body">
            <EmptyState icon={Shield} title="No incidents detected" description="This session had no correlated anomaly groups" />
          </div></div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {incidents.map((inc, i) => {
              const isExp = expanded === i
              return (
                <div key={inc._id || i} className="card">
                  <div
                    className="card-header"
                    style={{ cursor: 'pointer', userSelect: 'none' }}
                    onClick={() => setExpanded(isExp ? null : i)}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12, flex: 1 }}>
                      <div style={{
                        width: 36, height: 36, borderRadius: 8,
                        background: inc.severity === 'critical' ? 'rgba(239,68,68,0.15)' : inc.severity === 'high' ? 'rgba(249,115,22,0.15)' : 'rgba(245,158,11,0.15)',
                        display: 'flex', alignItems: 'center', justifyContent: 'center',
                        color: inc.severity === 'critical' ? 'var(--accent-red)' : inc.severity === 'high' ? 'var(--accent-orange)' : 'var(--accent-yellow)',
                        fontSize: 14, fontWeight: 700,
                      }}>
                        {inc.anomaly_count}
                      </div>
                      <div>
                        <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-primary)' }}>
                          Incident #{i + 1}
                          <span style={{ marginLeft: 8 }}><SeverityBadge severity={inc.severity} /></span>
                        </div>
                        <div style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                          {inc.anomaly_count} anomalies · {(inc.services || []).join(', ') || 'unknown services'}
                        </div>
                      </div>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
                      {(inc.error_types || []).map(e => <Badge key={e} level={e} />)}
                      {isExp ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
                    </div>
                  </div>

                  {isExp && (
                    <div className="card-body">
                      {/* Timeline */}
                      <div className="report-section">
                        <h4>Time Range</h4>
                        <div style={{ fontSize: 13, color: 'var(--text-secondary)', fontFamily: 'monospace' }}>
                          {inc.start_time ? new Date(inc.start_time).toLocaleString() : 'N/A'}
                          {inc.start_time && inc.end_time ? ' → ' : ''}
                          {inc.end_time ? new Date(inc.end_time).toLocaleString() : ''}
                        </div>
                      </div>

                      {/* Representative Messages */}
                      {(inc.representative_messages || []).length > 0 && (
                        <div className="report-section">
                          <h4>Representative Anomalous Messages</h4>
                          {inc.representative_messages.map((m, j) => (
                            <div key={j} style={{
                              background: 'var(--bg-secondary)', borderRadius: 6, padding: '8px 12px',
                              marginBottom: 6, fontSize: 12, fontFamily: 'monospace',
                              color: 'var(--text-secondary)', borderLeft: '3px solid var(--accent-red)',
                              wordBreak: 'break-all'
                            }}>
                              {m}
                            </div>
                          ))}
                        </div>
                      )}

                      {/* Similar Past Incidents */}
                      {(inc.similar_past_incidents || []).length > 0 && (
                        <div className="report-section">
                          <h4>Similar Past Incidents</h4>
                          {inc.similar_past_incidents.map((s, j) => (
                            <div key={j} style={{ background: 'var(--bg-secondary)', borderRadius: 6, padding: '8px 12px', marginBottom: 6, fontSize: 12, color: 'var(--text-secondary)' }}>
                              <span style={{ color: 'var(--accent-blue)', fontWeight: 600 }}>
                                Similarity: {Math.round(s.similarity * 100)}%
                              </span>
                              {s.metadata?.root_cause && <> · {s.metadata.root_cause}</>}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )
            })}
            <Pagination page={page} pages={pages} onChange={fetchData} />
          </div>
        )}
      </div>
    </>
  )
}
