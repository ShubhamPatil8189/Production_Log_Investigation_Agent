import React, { useEffect, useState } from 'react'
import { listSessions, deleteSession } from '../api/client'
import { Spinner, EmptyState, StatusBadge } from '../components/UI'
import { FileText, Trash2, ExternalLink } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'

export default function Sessions() {
  const [sessions, setSessions] = useState([])
  const [loading, setLoading] = useState(true)
  const navigate = useNavigate()

  const load = () => listSessions().then(setSessions).catch(console.error).finally(() => setLoading(false))
  useEffect(() => { load(); const t = setInterval(load, 5000); return () => clearInterval(t) }, [])

  const handleDelete = async (id, name) => {
    if (!confirm(`Delete session "${name}"? This will remove all logs and reports.`)) return
    try {
      await deleteSession(id)
      toast.success('Session deleted')
      load()
    } catch { toast.error('Delete failed') }
  }

  return (
    <>
      <div className="page-header">
        <div className="page-title"><FileText size={20} /> Sessions</div>
        <div className="page-subtitle">All log analysis sessions</div>
      </div>

      <div className="page-body">
        {loading ? (
          <div className="flex-center" style={{ height: '40vh' }}><Spinner size={40} /></div>
        ) : sessions.length === 0 ? (
          <div className="card"><div className="card-body">
            <EmptyState icon={FileText} title="No sessions yet" description="Upload a log file to create your first session" />
          </div></div>
        ) : (
          <div className="card">
            <div className="table-container">
              <table className="table">
                <thead>
                  <tr>
                    <th>Session Name</th>
                    <th>Status</th>
                    <th>Source</th>
                    <th>Total Logs</th>
                    <th>Anomalies</th>
                    <th>Created</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {sessions.map(s => (
                    <tr key={s.session_id}>
                      <td>
                        <div className="primary fw-600">{s.name}</div>
                        <div className="text-xs text-muted text-mono">{s.session_id}</div>
                      </td>
                      <td><StatusBadge status={s.status} /></td>
                      <td><span className="badge badge-info">{s.source}</span></td>
                      <td>{(s.total_lines || 0).toLocaleString()}</td>
                      <td>
                        {s.anomaly_count > 0 ? (
                          <span style={{ color: 'var(--accent-red)', fontWeight: 600 }}>{s.anomaly_count}</span>
                        ) : '0'}
                      </td>
                      <td className="text-muted text-sm">{s.created_at ? new Date(s.created_at).toLocaleString() : '—'}</td>
                      <td>
                        <div style={{ display: 'flex', gap: 6 }}>
                          <Link to={`/logs?session_id=${s.session_id}`}>
                            <button className="btn btn-ghost btn-sm"><ExternalLink size={12} /> Logs</button>
                          </Link>
                          <Link to={`/reports?session_id=${s.session_id}`}>
                            <button className="btn btn-ghost btn-sm">Reports</button>
                          </Link>
                          <button className="btn btn-danger btn-sm"
                            onClick={() => handleDelete(s.session_id, s.name)}>
                            <Trash2 size={12} />
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </>
  )
}
