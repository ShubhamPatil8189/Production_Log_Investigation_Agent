import React, { useEffect, useState } from 'react'
import { getReports, getReport, listSessions } from '../api/client'
import { Spinner, EmptyState, SeverityBadge, ConfidenceRing, Pagination } from '../components/UI'
import { BookOpen, ChevronRight, ArrowLeft, AlertTriangle, Wrench, Clock, Server } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'

function ReportDetail({ reportId, onBack }) {
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getReport(reportId).then(setReport).catch(console.error).finally(() => setLoading(false))
  }, [reportId])

  if (loading) return <div className="flex-center" style={{ height: '40vh' }}><Spinner size={40} /></div>
  if (!report) return <EmptyState title="Report not found" />

  const analysisNotice = report.analysis_method === 'heuristic'
    ? 'Rule-based estimate — LLM analysis was unavailable or unusable.'
    : !report.analysis_method && (
      !report.confidence || /unable to determine|agent error/i.test(report.root_cause || '')
    )
      ? 'This saved report has no usable RCA result. Upload the logs again to generate a report with the updated analysis.'
      : 'LLM-assisted analysis'

  return (
    <div className="page-body">
      <button className="btn btn-ghost btn-sm" style={{ marginBottom: 16 }} onClick={onBack}>
        <ArrowLeft size={13} /> Back to Reports
      </button>

      {/* Header */}
      <div className="card" style={{ marginBottom: 20 }}>
        <div className="card-body" style={{ display: 'flex', gap: 24, alignItems: 'flex-start' }}>
          <ConfidenceRing value={report.confidence} />
          <div style={{ flex: 1 }}>
            <h2 style={{ fontSize: 18, fontWeight: 700, color: 'var(--text-primary)', marginBottom: 8 }}>
              Root Cause Analysis Report
            </h2>
            <div style={{ fontSize: 12, color: analysisNotice.startsWith('LLM-assisted') ? 'var(--text-muted)' : 'var(--accent-yellow)', marginBottom: 8 }}>
              {analysisNotice}
            </div>
            <p style={{ fontSize: 14, color: 'var(--text-secondary)', lineHeight: 1.6 }}>
              {report.summary || 'No summary available'}
            </p>
            <div style={{ marginTop: 10, display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              {(report.affected_services || []).map(s => (
                <span key={s} style={{ fontSize: 11, background: 'var(--bg-surface)', color: 'var(--accent-cyan)', padding: '2px 10px', borderRadius: 100, border: '1px solid rgba(6,182,212,0.2)' }}>
                  {s}
                </span>
              ))}
            </div>
          </div>
          <div style={{ textAlign: 'right', fontSize: 11, color: 'var(--text-muted)' }}>
            <div>{new Date(report.created_at).toLocaleString()}</div>
            <div style={{ marginTop: 4 }}>ID: {(report._id || report.id || '').slice(0, 8)}…</div>
          </div>
        </div>
      </div>

      <div className="grid-2">
        {/* Root Cause */}
        <div className="card">
          <div className="card-header">
            <div className="card-title"><AlertTriangle size={14} color="var(--accent-red)" /> Root Cause</div>
          </div>
          <div className="card-body">
            <p style={{ fontSize: 14, color: 'var(--text-primary)', lineHeight: 1.7 }}>
              {report.root_cause || 'Not determined'}
            </p>
          </div>
        </div>

        {/* Recommended Actions */}
        <div className="card">
          <div className="card-header">
            <div className="card-title"><Wrench size={14} color="var(--accent-green)" /> Recommended Actions</div>
          </div>
          <div className="card-body">
            {(report.recommended_actions || []).length === 0 ? (
              <p style={{ color: 'var(--text-muted)', fontSize: 13 }}>No recommendations</p>
            ) : (report.recommended_actions || []).map((action, i) => (
              <div key={i} className="action-item">
                <span className="action-num">{i + 1}</span>
                {action}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Event Timeline */}
      {(report.timeline || []).length > 0 && (
        <div className="card section-gap">
          <div className="card-header">
            <div className="card-title"><Clock size={14} /> Event Timeline</div>
          </div>
          <div className="card-body">
            <div className="timeline">
              {report.timeline.slice(0, 20).map((e, i) => (
                <div key={i} className="timeline-item">
                  <div className="timeline-dot" style={{
                    background: e.level === 'ERROR' || e.level === 'CRITICAL' ? 'var(--accent-red)' :
                      e.level === 'WARNING' ? 'var(--accent-yellow)' : 'var(--accent-blue)'
                  }} />
                  <div className="timeline-time">{e.timestamp} · {e.service} · <b style={{ color: 'var(--text-secondary)' }}>{e.level}</b></div>
                  <div className="timeline-msg">{e.message}</div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* Similar Incidents */}
      {(report.similar_incidents || []).length > 0 && (
        <div className="card section-gap">
          <div className="card-header">
            <div className="card-title"><Server size={14} /> Similar Historical Incidents</div>
          </div>
          <div className="card-body">
            {report.similar_incidents.map((s, i) => (
              <div key={i} style={{ background: 'var(--bg-secondary)', borderRadius: 8, padding: '10px 14px', marginBottom: 8, fontSize: 13 }}>
                <span style={{ color: 'var(--accent-blue)', fontWeight: 600 }}>
                  {Math.round(s.similarity * 100)}% similar
                </span>
                {s.metadata?.root_cause && (
                  <span style={{ color: 'var(--text-secondary)', marginLeft: 12 }}>{s.metadata.root_cause}</span>
                )}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

export default function Reports() {
  const [searchParams] = useSearchParams()
  const [sessions, setSessions] = useState([])
  const [sessionId, setSessionId] = useState(searchParams.get('session_id') || '')
  const [reports, setReports] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [pages, setPages] = useState(1)
  const [loading, setLoading] = useState(false)
  const [selectedId, setSelectedId] = useState(null)

  useEffect(() => { listSessions().then(setSessions).catch(console.error) }, [])

  const fetchData = async (p = 1) => {
    setLoading(true)
    try {
      const data = await getReports({ session_id: sessionId || undefined, page: p })
      setReports(data.reports || [])
      setTotal(data.total || 0)
      setPages(data.pages || 1)
      setPage(p)
    } catch (e) { console.error(e) }
    finally { setLoading(false) }
  }

  useEffect(() => { fetchData(1) }, [sessionId])

  if (selectedId) {
    return (
      <>
        <div className="page-header">
          <div className="page-title"><BookOpen size={20} /> RCA Report Detail</div>
        </div>
        <ReportDetail reportId={selectedId} onBack={() => setSelectedId(null)} />
      </>
    )
  }

  return (
    <>
      <div className="page-header">
        <div className="page-title"><BookOpen size={20} /> RCA Reports</div>
        <div className="page-subtitle">Root-cause analysis and recommendations from production logs</div>
      </div>

      <div className="filters-bar">
        <select className="select" value={sessionId} onChange={e => setSessionId(e.target.value)} style={{ minWidth: 220 }}>
          <option value="">All Sessions</option>
          {sessions.map(s => <option key={s.session_id} value={s.session_id}>{s.name}</option>)}
        </select>
        <span style={{ fontSize: 12, color: 'var(--text-muted)', marginLeft: 'auto' }}>{total} reports</span>
      </div>

      <div className="page-body">
        {loading ? (
          <div className="flex-center" style={{ height: '40vh' }}><Spinner size={40} /></div>
        ) : reports.length === 0 ? (
          <div className="card"><div className="card-body">
            <EmptyState icon={BookOpen} title="No reports yet" description="Upload and analyze logs to generate RCA reports" />
          </div></div>
        ) : (
          <>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {reports.map((r) => {
                const pct = Math.round((r.confidence || 0) * 100)
                const confColor = pct >= 70 ? 'var(--accent-green)' : pct >= 40 ? 'var(--accent-yellow)' : 'var(--accent-red)'
                return (
                  <div key={r._id || r.id} className="card" style={{ cursor: 'pointer', transition: 'all 0.2s' }}
                    onClick={() => setSelectedId(r._id || r.id)}
                    onMouseEnter={e => e.currentTarget.style.transform = 'translateX(4px)'}
                    onMouseLeave={e => e.currentTarget.style.transform = 'translateX(0)'}
                  >
                    <div className="card-body" style={{ display: 'flex', alignItems: 'flex-start', gap: 16 }}>
                      {/* Confidence */}
                      <div style={{
                        width: 56, height: 56, borderRadius: 12,
                        background: `rgba(${pct >= 70 ? '16,185,129' : pct >= 40 ? '245,158,11' : '239,68,68'},0.1)`,
                        display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
                        flexShrink: 0,
                      }}>
                        <div style={{ fontSize: 16, fontWeight: 800, color: confColor, lineHeight: 1 }}>{pct}%</div>
                        <div style={{ fontSize: 9, color: 'var(--text-muted)', textTransform: 'uppercase' }}>conf</div>
                      </div>

                      {/* Content */}
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <div style={{ fontSize: 14, fontWeight: 600, color: 'var(--text-primary)', marginBottom: 4 }}>
                          {r.root_cause?.slice(0, 120) || 'Unknown Root Cause'}
                          {r.root_cause?.length > 120 ? '…' : ''}
                        </div>
                        <div style={{ fontSize: 12, color: 'var(--text-muted)', marginBottom: 8 }}>
                          {r.summary?.slice(0, 160) || ''}
                          {r.summary?.length > 160 ? '…' : ''}
                        </div>
                        {(r.analysis_method === 'heuristic' || (
                          !r.analysis_method && (
                            !r.confidence || /unable to determine|agent error/i.test(r.root_cause || '')
                          )
                        )) && (
                          <div style={{ fontSize: 11, color: 'var(--accent-yellow)', marginBottom: 8 }}>
                            {r.analysis_method === 'heuristic'
                              ? 'Rule-based estimate · LLM unavailable or unusable'
                              : 'No usable RCA result · re-upload logs to regenerate'}
                          </div>
                        )}
                        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
                          {(r.affected_services || []).slice(0, 4).map(s => (
                            <span key={s} style={{ fontSize: 10, background: 'var(--bg-surface)', color: 'var(--accent-cyan)', padding: '2px 8px', borderRadius: 100 }}>{s}</span>
                          ))}
                          {(r.recommended_actions || []).length > 0 && (
                            <span style={{ fontSize: 10, color: 'var(--text-muted)' }}>
                              {r.recommended_actions.length} action{r.recommended_actions.length > 1 ? 's' : ''} recommended
                            </span>
                          )}
                        </div>
                      </div>

                      <div style={{ textAlign: 'right', flexShrink: 0 }}>
                        <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>
                          {r.created_at ? new Date(r.created_at).toLocaleDateString() : '—'}
                        </div>
                        <ChevronRight size={16} style={{ color: 'var(--text-muted)', marginTop: 8 }} />
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
            <Pagination page={page} pages={pages} onChange={fetchData} />
          </>
        )}
      </div>
    </>
  )
}
