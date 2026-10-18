import React, { useEffect, useState } from 'react'
import { getLogs, listSessions } from '../api/client'
import { Badge, Spinner, EmptyState, Pagination, ScoreBar } from '../components/UI'
import { Activity, Search, Filter, ChevronDown, ChevronUp } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'

const LEVELS = ['', 'DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']

export default function LogExplorer() {
  const [searchParams] = useSearchParams()
  const [sessions, setSessions] = useState([])
  const [sessionId, setSessionId] = useState(searchParams.get('session_id') || '')
  const [logs, setLogs] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pages, setPages] = useState(1)
  const [loading, setLoading] = useState(false)
  const [level, setLevel] = useState('')
  const [search, setSearch] = useState('')
  const [expandedRow, setExpandedRow] = useState(null)
  const [anomalyOnly, setAnomalyOnly] = useState(false)

  useEffect(() => {
    listSessions().then(setSessions).catch(console.error)
  }, [])

  const fetchLogs = async (p = 1) => {
    if (!sessionId) return
    setLoading(true)
    try {
      const data = await getLogs({ session_id: sessionId, page: p, page_size: 50, level: level || undefined, search: search || undefined, anomaly_only: anomalyOnly })
      setLogs(data.logs || [])
      setTotal(data.total || 0)
      setPages(data.pages || 1)
      setPage(p)
    } catch (e) { console.error(e) }
    finally { setLoading(false) }
  }

  useEffect(() => { fetchLogs(1) }, [sessionId, level, anomalyOnly])

  const handleSearch = (e) => { if (e.key === 'Enter') fetchLogs(1) }

  return (
    <>
      <div className="page-header">
        <div className="page-title"><Activity size={20} /> Log Explorer</div>
        <div className="page-subtitle">Browse, filter, and search log entries</div>
      </div>

      {/* Filters Bar */}
      <div className="filters-bar">
        <select className="select" value={sessionId} onChange={e => setSessionId(e.target.value)} style={{ minWidth: 220 }}>
          <option value="">Select session…</option>
          {sessions.map(s => <option key={s.session_id} value={s.session_id}>{s.name}</option>)}
        </select>

        <select className="select" value={level} onChange={e => setLevel(e.target.value)}>
          {LEVELS.map(l => <option key={l} value={l}>{l || 'All Levels'}</option>)}
        </select>

        <div style={{ position: 'relative', flex: 1, maxWidth: 340 }}>
          <Search size={14} style={{ position: 'absolute', left: 10, top: '50%', transform: 'translateY(-50%)', color: 'var(--text-muted)' }} />
          <input className="input" style={{ paddingLeft: 32 }} placeholder="Search messages… (Enter)"
            value={search} onChange={e => setSearch(e.target.value)} onKeyDown={handleSearch} />
        </div>

        <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer', fontSize: 13, color: 'var(--text-secondary)' }}>
          <input type="checkbox" checked={anomalyOnly} onChange={e => setAnomalyOnly(e.target.checked)} />
          Anomalies only
        </label>

        <button className="btn btn-ghost btn-sm" onClick={() => fetchLogs(1)}>
          <Filter size={13} /> Apply
        </button>

        <span style={{ fontSize: 12, color: 'var(--text-muted)', marginLeft: 'auto' }}>
          {total.toLocaleString()} entries
        </span>
      </div>

      <div className="page-body">
        {!sessionId ? (
          <div className="card"><div className="card-body">
            <EmptyState icon={Activity} title="Select a session" description="Choose a log session from the dropdown above" />
          </div></div>
        ) : loading ? (
          <div className="flex-center" style={{ height: '40vh' }}><Spinner size={40} /></div>
        ) : logs.length === 0 ? (
          <div className="card"><div className="card-body">
            <EmptyState icon={Activity} title="No logs found" description="Try adjusting your filters" />
          </div></div>
        ) : (
          <div className="card">
            <div className="table-container">
              <table className="table">
                <thead>
                  <tr>
                    <th style={{ width: 40 }}>#</th>
                    <th>Time</th>
                    <th>Level</th>
                    <th>Service</th>
                    <th>Message</th>
                    <th>Score</th>
                    <th style={{ width: 30 }}></th>
                  </tr>
                </thead>
                <tbody>
                  {logs.map((log, i) => {
                    const isExp = expandedRow === (log._id || i)
                    return (
                      <React.Fragment key={log._id || i}>
                        <tr
                          style={{ background: log.is_anomaly ? 'rgba(239,68,68,0.04)' : undefined, cursor: 'pointer' }}
                          onClick={() => setExpandedRow(isExp ? null : (log._id || i))}
                        >
                          <td className="text-muted text-xs mono">{log.line_number}</td>
                          <td className="mono text-xs" style={{ whiteSpace: 'nowrap' }}>
                            {log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : '—'}
                          </td>
                          <td><Badge level={log.level} /></td>
                          <td className="text-sm" style={{ maxWidth: 120 }}>
                            <span className="truncate" style={{ display: 'block' }}>{log.service || '—'}</span>
                          </td>
                          <td style={{ maxWidth: 400 }}>
                            <span className="truncate" style={{ display: 'block', fontSize: 12, color: log.is_anomaly ? 'var(--text-primary)' : 'var(--text-secondary)' }}>
                              {log.message}
                            </span>
                          </td>
                          <td style={{ minWidth: 100 }}>
                            {log.is_anomaly && <ScoreBar score={log.anomaly_score || 0} />}
                          </td>
                          <td>{isExp ? <ChevronUp size={14} /> : <ChevronDown size={14} />}</td>
                        </tr>
                        {isExp && (
                          <tr>
                            <td colSpan={7} style={{ padding: 0 }}>
                              <div style={{ background: 'var(--bg-secondary)', padding: '12px 16px', borderBottom: '1px solid var(--border)' }}>
                                <div style={{ fontFamily: 'monospace', fontSize: 12, color: 'var(--text-secondary)', whiteSpace: 'pre-wrap', wordBreak: 'break-all' }}>
                                  {log.raw_text}
                                </div>
                                {log.extra_fields && Object.keys(log.extra_fields).length > 0 && (
                                  <div style={{ marginTop: 8, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                                    {Object.entries(log.extra_fields).map(([k, v]) => (
                                      <span key={k} style={{ fontSize: 11, color: 'var(--text-muted)', background: 'var(--bg-card)', padding: '2px 8px', borderRadius: 4 }}>
                                        <b>{k}:</b> {String(v)}
                                      </span>
                                    ))}
                                  </div>
                                )}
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
            <Pagination page={page} pages={pages} onChange={p => fetchLogs(p)} />
          </div>
        )}
      </div>
    </>
  )
}
