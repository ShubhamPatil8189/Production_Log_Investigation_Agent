import React, { useEffect, useState } from 'react'
import { getStats } from '../api/client'
import { Spinner, EmptyState, StatusBadge } from '../components/UI'
import { Link } from 'react-router-dom'
import {
  AreaChart, Area, BarChart, Bar, XAxis, YAxis, Tooltip,
  ResponsiveContainer, PieChart, Pie, Cell, Legend
} from 'recharts'
import { Activity, AlertTriangle, FileText, BookOpen, Shield, TrendingUp } from 'lucide-react'

const LEVEL_COLORS = {
  DEBUG: '#6b9cff', INFO: '#06b6d4', WARNING: '#f59e0b',
  ERROR: '#ef4444', CRITICAL: '#ff4444', UNKNOWN: '#94a3b8',
}

export default function Dashboard() {
  const [stats, setStats] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getStats().then(setStats).catch(console.error).finally(() => setLoading(false))
    const interval = setInterval(() => {
      getStats().then(setStats).catch(() => {})
    }, 15000)
    return () => clearInterval(interval)
  }, [])

  if (loading) return <div className="flex-center" style={{ height: '60vh' }}><Spinner size={40} /></div>

  if (!stats) return <EmptyState title="Could not load stats" description="Is the backend running?" />

  const levelData = Object.entries(stats.level_distribution || {}).map(([name, value]) => ({ name, value }))
  const serviceData = (stats.top_services_by_anomaly || []).slice(0, 8)

  const statCards = [
    { label: 'Total Logs', value: (stats.total_logs || 0).toLocaleString(), icon: FileText, color: 'var(--accent-blue)', bg: 'rgba(79,142,247,0.1)' },
    { label: 'Anomalies', value: (stats.total_anomalies || 0).toLocaleString(), icon: AlertTriangle, color: 'var(--accent-red)', bg: 'rgba(239,68,68,0.1)' },
    { label: 'Anomaly Rate', value: `${stats.anomaly_rate || 0}%`, icon: TrendingUp, color: 'var(--accent-orange)', bg: 'rgba(249,115,22,0.1)' },
    { label: 'Sessions', value: (stats.total_sessions || 0).toLocaleString(), icon: Activity, color: 'var(--accent-cyan)', bg: 'rgba(6,182,212,0.1)' },
    { label: 'RCA Reports', value: (stats.total_reports || 0).toLocaleString(), icon: BookOpen, color: 'var(--accent-purple)', bg: 'rgba(168,85,247,0.1)' },
  ]

  return (
    <>
      <div className="page-header">
        <div className="page-title"><Activity size={20} /> Dashboard</div>
        <div className="page-subtitle">Real-time production log analysis overview</div>
      </div>

      <div className="page-body">
        {/* Stat Cards */}
        <div className="stats-grid">
          {statCards.map(c => (
            <div key={c.label} className="stat-card">
              <div className="stat-icon" style={{ background: c.bg }}>
                <c.icon size={20} color={c.color} />
              </div>
              <div className="stat-value">{c.value}</div>
              <div className="stat-label">{c.label}</div>
            </div>
          ))}
        </div>

        {/* Charts Row */}
        <div className="grid-2 section-gap">
          {/* Log Level Distribution */}
          <div className="card">
            <div className="card-header">
              <div className="card-title">Log Level Distribution</div>
            </div>
            <div className="card-body">
              {levelData.length === 0 ? (
                <EmptyState title="No data" description="Upload logs to see distribution" />
              ) : (
                <ResponsiveContainer width="100%" height={220}>
                  <PieChart>
                    <Pie data={levelData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={80} label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`} labelLine={false}>
                      {levelData.map((e, i) => <Cell key={i} fill={LEVEL_COLORS[e.name] || '#94a3b8'} />)}
                    </Pie>
                    <Tooltip contentStyle={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }} />
                    <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12 }} />
                  </PieChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>

          {/* Top Services by Anomaly */}
          <div className="card">
            <div className="card-header">
              <div className="card-title">Top Services by Anomalies</div>
            </div>
            <div className="card-body">
              {serviceData.length === 0 ? (
                <EmptyState title="No anomalies yet" description="Awaiting log analysis" />
              ) : (
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={serviceData} layout="vertical" margin={{ left: 10, right: 20 }}>
                    <XAxis type="number" tick={{ fill: 'var(--text-muted)', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis type="category" dataKey="service" width={90} tick={{ fill: 'var(--text-secondary)', fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ background: 'var(--bg-card)', border: '1px solid var(--border)', borderRadius: 8, fontSize: 12 }} />
                    <Bar dataKey="anomalies" fill="var(--accent-red)" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>
        </div>

        {/* Recent Sessions */}
        <div className="card section-gap">
          <div className="card-header">
            <div className="card-title"><FileText size={14} /> Recent Sessions</div>
            <Link to="/sessions"><button className="btn btn-ghost btn-sm">View All</button></Link>
          </div>
          {(stats.recent_sessions || []).length === 0 ? (
            <div className="card-body">
              <EmptyState title="No sessions yet" description="Upload your first log file to begin" />
            </div>
          ) : (
            <div className="table-container">
              <table className="table">
                <thead>
                  <tr>
                    <th>Name</th>
                    <th>Status</th>
                    <th>Total Logs</th>
                    <th>Anomalies</th>
                    <th>Created</th>
                    <th></th>
                  </tr>
                </thead>
                <tbody>
                  {stats.recent_sessions.map(s => (
                    <tr key={s.session_id}>
                      <td className="primary fw-600">{s.name}</td>
                      <td><StatusBadge status={s.status} /></td>
                      <td>{(s.total_lines || 0).toLocaleString()}</td>
                      <td style={{ color: 'var(--accent-red)' }}>{s.anomaly_count || 0}</td>
                      <td className="text-muted text-sm">{s.created_at ? new Date(s.created_at).toLocaleString() : '—'}</td>
                      <td>
                        <Link to={`/logs?session_id=${s.session_id}`}>
                          <button className="btn btn-ghost btn-sm">Explore</button>
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>
    </>
  )
}
