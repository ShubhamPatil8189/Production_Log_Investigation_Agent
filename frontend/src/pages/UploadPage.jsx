import React, { useState, useCallback, useRef } from 'react'
import { useDropzone } from 'react-dropzone'
import { uploadLog, createProgressSocket } from '../api/client'
import { Upload, FileText, CheckCircle, XCircle, Loader } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'

const ALLOWED = ['.log', '.txt', '.csv', '.json']

export default function UploadPage() {
  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [progress, setProgress] = useState([])
  const [sessionId, setSessionId] = useState(null)
  const [done, setDone] = useState(false)
  const [failed, setFailed] = useState(false)
  const socketRef = useRef(null)
  const navigate = useNavigate()

  const onDrop = useCallback((accepted) => {
    if (accepted.length > 0) setFile(accepted[0])
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop, multiple: false,
    accept: { 'text/plain': ALLOWED, 'application/json': ['.json'], 'text/csv': ['.csv'] },
  })

  const addProgress = (msg) => {
    const cls = msg.startsWith('✅') ? 'done' : msg.startsWith('❌') ? 'error' : ''
    setProgress(p => [...p, { msg, cls }])
  }

  const handleUpload = async () => {
    if (!file) return toast.error('Please select a file first')
    setUploading(true)
    setProgress([])
    setDone(false)
    setFailed(false)

    try {
      addProgress(`📤 Uploading ${file.name} (${(file.size / 1024).toFixed(1)} KB)...`)
      const res = await uploadLog(file, (e) => {
        if (e.total) {
          const pct = Math.round((e.loaded / e.total) * 100)
          if (pct === 100) addProgress('📥 Upload complete. Starting analysis...')
        }
      })
      const sid = res.data.session_id
      setSessionId(sid)
      addProgress(`🔑 Session: ${sid}`)

      // Connect WebSocket for progress
      socketRef.current = createProgressSocket(
        sid,
        (msg) => {
          if (msg.type === 'heartbeat') return
          const text = msg.message || ''
          addProgress(text)
          if (text.startsWith('✅ DONE')) {
            setDone(true)
            setUploading(false)
            toast.success('Analysis completed!')
          } else if (text.startsWith('❌ FAILED')) {
            setFailed(true)
            setUploading(false)
            toast.error('Analysis failed')
          }
        },
        () => { if (!done && !failed) setUploading(false) }
      )
    } catch (err) {
      addProgress(`❌ Upload failed: ${err.response?.data?.detail || err.message}`)
      setFailed(true)
      setUploading(false)
      toast.error('Upload failed')
    }
  }

  const reset = () => {
    setFile(null)
    setProgress([])
    setSessionId(null)
    setDone(false)
    setFailed(false)
    if (socketRef.current) socketRef.current.close()
  }

  return (
    <>
      <div className="page-header">
        <div className="page-title"><Upload size={20} /> Upload Logs</div>
        <div className="page-subtitle">Upload production log files for AI-powered analysis</div>
      </div>

      <div className="page-body" style={{ maxWidth: 700 }}>
        {/* Drop Zone */}
        <div {...getRootProps()} className={`upload-zone${isDragActive ? ' active' : ''}`}>
          <input {...getInputProps()} />
          <div className="upload-zone-icon">
            {file ? <FileText size={64} /> : <Upload size={64} />}
          </div>
          {file ? (
            <>
              <h3>{file.name}</h3>
              <p>{(file.size / 1024).toFixed(1)} KB · Click to change</p>
            </>
          ) : (
            <>
              <h3>Drop your log file here</h3>
              <p>Supports .log, .txt, .json, .csv · Max 100 MB</p>
            </>
          )}
        </div>

        {/* Supported formats info */}
        <div className="card section-gap">
          <div className="card-header"><div className="card-title">Supported Log Formats</div></div>
          <div className="card-body" style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            {[
              ['JSON Logs', '{"timestamp":"...","level":"ERROR","message":"..."}'],
              ['Syslog', 'Oct 14 12:00:00 host app: message'],
              ['Standard', '2024-01-01T12:00:00 [ERROR] service - message'],
              ['Apache/Nginx', '127.0.0.1 - - [14/Oct/2024:12:00:00] "GET /" 500 1234'],
            ].map(([fmt, ex]) => (
              <div key={fmt} style={{ background: 'var(--bg-secondary)', borderRadius: 8, padding: 12 }}>
                <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--accent-blue)', marginBottom: 4 }}>{fmt}</div>
                <div style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: 'monospace', wordBreak: 'break-all' }}>{ex}</div>
              </div>
            ))}
          </div>
        </div>

        {/* Progress */}
        {progress.length > 0 && (
          <div className="card section-gap">
            <div className="card-header">
              <div className="card-title">
                {uploading && <span className="spinner" style={{ width: 14, height: 14, marginRight: 6 }} />}
                {done && <CheckCircle size={14} color="var(--accent-green)" style={{ marginRight: 6 }} />}
                {failed && <XCircle size={14} color="var(--accent-red)" style={{ marginRight: 6 }} />}
                Analysis Progress
              </div>
              {sessionId && <span style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: 'monospace' }}>{sessionId.slice(0, 8)}…</span>}
            </div>
            <div className="card-body" style={{ padding: '12px 16px' }}>
              <div className="progress-log">
                {progress.map((p, i) => (
                  <div key={i} className={`log-line ${p.cls}`}>&gt; {p.msg}</div>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Actions */}
        <div style={{ display: 'flex', gap: 10, marginTop: 20 }}>
          {!done && !failed && (
            <button
              className="btn btn-primary btn-lg"
              onClick={handleUpload}
              disabled={!file || uploading}
              style={{ flex: 1 }}
            >
              {uploading ? <><Loader size={16} className="spinning" /> Analyzing...</> : <><Upload size={16} /> Start Analysis</>}
            </button>
          )}
          {(done || failed) && (
            <>
              {done && sessionId && (
                <button className="btn btn-primary btn-lg" style={{ flex: 1 }}
                  onClick={() => navigate(`/reports?session_id=${sessionId}`)}>
                  View RCA Reports →
                </button>
              )}
              <button className="btn btn-ghost btn-lg" onClick={reset}>Upload Another</button>
            </>
          )}
          {file && !uploading && !done && !failed && (
            <button className="btn btn-ghost btn-lg" onClick={reset}>Clear</button>
          )}
        </div>
      </div>
    </>
  )
}
