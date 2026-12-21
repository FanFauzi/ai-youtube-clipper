import { useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import './App.css'

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

function App() {
  const [projects, setProjects] = useState([])
  const [title, setTitle] = useState('')
  const [sourceUrl, setSourceUrl] = useState('')
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [uploadingId, setUploadingId] = useState('')
  const [transcribingId, setTranscribingId] = useState('')
  const [error, setError] = useState('')

  const loadProjects = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const response = await axios.get(`${API}/api/v1/projects`)
      setProjects(response.data)
    } catch {
      setError('Backend belum terhubung. Jalankan API FastAPI di alamat 127.0.0.1:8000.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadProjects()
  }, [loadProjects])

  async function handleCreate(event) {
    event.preventDefault()
    if (!title.trim()) return
    setSaving(true)
    setError('')
    try {
      await axios.post(`${API}/api/v1/projects`, {
        title: title.trim(),
        source_url: sourceUrl.trim() || null,
      })
      setTitle('')
      setSourceUrl('')
      await loadProjects()
    } catch (err) {
      setError(err.response?.data?.detail || 'Proyek gagal dibuat. Periksa koneksi backend.')
    } finally {
      setSaving(false)
    }
  }

  async function handleUpload(id, file) {
    if (!file) return
    const formData = new FormData()
    formData.append('file', file)
    setUploadingId(id)
    setError('')
    try {
      await axios.post(`${API}/api/v1/projects/${id}/video`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      await loadProjects()
    } catch (err) {
      setError(err.response?.data?.detail || 'Video gagal diunggah. Pastikan FFmpeg/FFprobe sudah terpasang.')
    } finally {
      setUploadingId('')
    }
  }

  async function handleTranscribe(id) {
    setTranscribingId(id)
    setError('')
    try {
      await axios.post(`${API}/api/v1/projects/${id}/transcribe`)
      await loadProjects()
    } catch (err) {
      setError(err.response?.data?.detail || 'Transkripsi gagal dimulai.')
      await loadProjects()
    } finally {
      setTranscribingId('')
    }
  }

  async function handleDelete(id) {
    if (!window.confirm('Hapus proyek ini?')) return
    try {
      await axios.delete(`${API}/api/v1/projects/${id}`)
      setProjects((items) => items.filter((project) => project.id !== id))
    } catch {
      setError('Proyek gagal dihapus. Coba lagi.')
    }
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="Clipforge home">
          <span className="brand-mark">C</span>
          <span>clipforge<span className="brand-dot">.</span></span>
        </a>
        <div className="side-label">WORKSPACE</div>
        <a className="nav-item active" href="#projects"><span>▦</span> Projects</a>
        <div className="sidebar-note">
          <span className="status-dot" /> LOCAL MODE
          <p>File dan proses tetap berada di perangkatmu.</p>
        </div>
        <div className="sidebar-bottom">AI VIDEO WORKSPACE<br /><span>VERSION 0.2.0</span></div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <span className="breadcrumb">Workspace <span>/</span> Projects</span>
          <span className="local-pill"><span className="status-dot" /> Local environment</span>
        </header>

        <div className="content">
          <div className="page-heading">
            <div>
              <div className="eyebrow">YOUR CREATIVE WORKSPACE</div>
              <h1>Video projects<span>.</span></h1>
              <p>Ubah video panjang menjadi potongan pendek yang siap ditinjau.</p>
            </div>
            <div className="project-count"><strong>{projects.length.toString().padStart(2, '0')}</strong><span>PROJECTS</span></div>
          </div>

          <section className="create-panel">
            <div className="panel-heading">
              <div className="step-number">01</div>
              <div><h2>Buat proyek baru</h2><p>Mulai dengan memberi nama proyek dan menambahkan referensi video.</p></div>
            </div>
            <form onSubmit={handleCreate}>
              <label htmlFor="project-title">NAMA PROYEK</label>
              <input id="project-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Contoh: Podcast episode 01" maxLength={120} required />
              <label htmlFor="source-url">URL YOUTUBE <span>OPSIONAL</span></label>
              <input id="source-url" type="url" value={sourceUrl} onChange={(e) => setSourceUrl(e.target.value)} placeholder="https://www.youtube.com/watch?v=..." />
              <div className="form-footer">
                <p>URL hanya referensi. Upload file video milik sendiri/berizin, maksimal 10 menit dan 500 MB.</p>
                <button type="submit" disabled={saving || !title.trim()}>{saving ? 'Menyimpan...' : '＋ Buat proyek'}</button>
              </div>
            </form>
          </section>

          {error && <div className="error-banner" role="alert">{error}</div>}

          <section className="projects-section" id="projects">
            <div className="section-heading"><div><div className="eyebrow">LIBRARY</div><h2>Proyek kamu</h2></div><button className="refresh-button" onClick={loadProjects} disabled={loading}>↻ Refresh</button></div>
            {loading ? <div className="empty-state">Memuat daftar proyek...</div> : projects.length === 0 ? (
              <div className="empty-state"><div className="empty-icon">▤</div><h3>Belum ada proyek</h3><p>Proyek yang kamu buat akan muncul di sini.</p></div>
            ) : (
              <div className="project-list">
                {projects.map((project) => (
                  <article className="project-card" key={project.id}>
                    <div className="project-icon">▶</div>
                    <div className="project-info"><h3>{project.title}</h3><p>{project.video_filename ? project.video_filename + ' · ' + project.video_duration_seconds + 's · ' + (project.video_size_bytes / (1024 * 1024)).toFixed(1) + ' MB' : (project.source_url || 'Belum ada video yang diunggah')}</p></div>
                    <label className="upload-button">
                      {uploadingId === project.id ? 'Memproses...' : project.video_filename ? 'Ganti video' : 'Upload video'}
                      <input type="file" accept=".mp4,.mov,.mkv,.webm,.m4v,video/*" disabled={!!uploadingId} onChange={(event) => { handleUpload(project.id, event.target.files?.[0]); event.target.value = '' }} />
                    </label>
                    {project.video_filename && project.status !== 'transcribing' && (
                      <button className="transcribe-button" onClick={() => handleTranscribe(project.id)} disabled={!!transcribingId}>
                        {transcribingId === project.id ? 'Menyiapkan...' : project.status === 'transcribed' ? 'Ulangi transkripsi' : 'Transkripsikan'}
                      </button>
                    )}
                    {project.status === 'transcribing' && <span className="processing-tag">TRANSKRIPSI BERJALAN</span>}
                    {project.status === 'transcribed' && <a className="transcript-link" href={`${API}/api/v1/projects/${project.id}/transcript`} target="_blank" rel="noreferrer">Lihat transkrip ↗</a>}
                    {project.status === 'transcription_failed' && <span className="failed-tag" title={project.transcription_error || ''}>TRANSKRIPSI GAGAL</span>}
                    {!project.video_filename && <span className="draft-tag">DRAFT</span>}
                    <button className="delete-button" onClick={() => handleDelete(project.id)} aria-label={`Hapus ${project.title}`}>×</button>
                  </article>
                ))}
              </div>
            )}
          </section>
          <footer className="page-footer">BUILT FOR CREATORS <span>•</span> LOCAL-FIRST VIDEO TOOL</footer>
        </div>
      </section>
    </main>
  )
}

export default App
