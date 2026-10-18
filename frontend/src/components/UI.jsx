import React from 'react'

export function Badge({ level }) {
  const cls = {
    DEBUG: 'badge-debug', INFO: 'badge-info', WARNING: 'badge-warning',
    ERROR: 'badge-error', CRITICAL: 'badge-critical', UNKNOWN: 'badge-unknown',
  }[level] || 'badge-unknown'
  return <span className={`badge ${cls}`}>{level}</span>
}

export function SeverityBadge({ severity }) {
  const colors = {
    critical: 'var(--accent-red)',
    high: 'var(--accent-orange)',
    medium: 'var(--accent-yellow)',
    low: 'var(--accent-green)',
  }
  return (
    <span style={{
      color: colors[severity] || 'var(--text-muted)',
      fontWeight: 600,
      fontSize: 12,
      textTransform: 'capitalize',
    }}>
      {severity || 'unknown'}
    </span>
  )
}

export function StatusBadge({ status }) {
  const map = {
    pending: { color: 'var(--text-muted)', label: 'Pending' },
    processing: { color: 'var(--accent-blue)', label: 'Processing' },
    completed: { color: 'var(--accent-green)', label: 'Completed' },
    failed: { color: 'var(--accent-red)', label: 'Failed' },
  }
  const cfg = map[status] || map.pending
  return (
    <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
      <span className={`status-dot ${status}`} />
      <span style={{ fontSize: 12, color: cfg.color }}>{cfg.label}</span>
    </span>
  )
}

export function ScoreBar({ score, showValue = true }) {
  const pct = Math.round(score * 100)
  const color = score > 0.8 ? 'var(--accent-red)' : score > 0.6 ? 'var(--accent-orange)' : score > 0.4 ? 'var(--accent-yellow)' : 'var(--accent-blue)'
  return (
    <div className="score-bar">
      <div className="score-bar-track">
        <div className="score-bar-fill" style={{ width: `${pct}%`, background: color }} />
      </div>
      {showValue && <span style={{ fontSize: 11, color, minWidth: 28 }}>{pct}%</span>}
    </div>
  )
}

export function Spinner({ size = 24 }) {
  return <div className="spinner" style={{ width: size, height: size }} />
}

export function EmptyState({ icon: Icon, title, description }) {
  return (
    <div className="empty-state">
      {Icon && <Icon />}
      <h3>{title}</h3>
      {description && <p>{description}</p>}
    </div>
  )
}

export function Pagination({ page, pages, onChange }) {
  if (pages <= 1) return null
  const nums = []
  for (let i = Math.max(1, page - 2); i <= Math.min(pages, page + 2); i++) nums.push(i)
  return (
    <div className="pagination">
      <button className="page-btn" disabled={page <= 1} onClick={() => onChange(page - 1)}>‹</button>
      {nums[0] > 1 && <><button className="page-btn" onClick={() => onChange(1)}>1</button><span style={{ color: 'var(--text-muted)' }}>…</span></>}
      {nums.map(n => (
        <button key={n} className={`page-btn ${n === page ? 'active' : ''}`} onClick={() => onChange(n)}>{n}</button>
      ))}
      {nums[nums.length - 1] < pages && <><span style={{ color: 'var(--text-muted)' }}>…</span><button className="page-btn" onClick={() => onChange(pages)}>{pages}</button></>}
      <button className="page-btn" disabled={page >= pages} onClick={() => onChange(page + 1)}>›</button>
    </div>
  )
}

export function ConfidenceRing({ value }) {
  const pct = Math.round((value || 0) * 100)
  const color = pct >= 70 ? 'var(--accent-green)' : pct >= 40 ? 'var(--accent-yellow)' : 'var(--accent-red)'
  return (
    <div style={{ textAlign: 'center' }}>
      <div className="confidence-value" style={{ color }}>{pct}%</div>
      <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Confidence</div>
    </div>
  )
}
