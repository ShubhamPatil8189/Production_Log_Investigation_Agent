import React from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import {
  LayoutDashboard, Upload, FileText, AlertTriangle,
  Shield, BookOpen, Activity, Cpu
} from 'lucide-react'

const NAV = [
  { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
  { to: '/upload', icon: Upload, label: 'Upload Logs' },
  { to: '/sessions', icon: FileText, label: 'Sessions' },
  { to: '/logs', icon: Activity, label: 'Log Explorer' },
  { to: '/anomalies', icon: AlertTriangle, label: 'Anomalies' },
  { to: '/incidents', icon: Shield, label: 'Incidents' },
  { to: '/reports', icon: BookOpen, label: 'RCA Reports' },
]

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <div className="brand-logo">
          <Cpu size={20} />
          LogInvestigate
        </div>
        <div style={{ fontSize: 11, color: 'var(--text-muted)', marginTop: 4 }}>
          AI-Powered Analysis
        </div>
      </div>

      <nav className="sidebar-nav">
        <div className="nav-section-label">Navigation</div>
        {NAV.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/'}
            className={({ isActive }) => `nav-item${isActive ? ' active' : ''}`}
          >
            <Icon size={16} />
            {label}
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-footer">
        <div style={{ marginBottom: 4 }}>Production Log Investigation</div>
        <div>v1.0.0 · LangGraph + MiniLM</div>
      </div>
    </aside>
  )
}
