import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import DialogueReview from './DialogueReview'
import Highlights from './Highlights'
import JobQueue from './JobQueue'
import { AutoSettings, ClipResults } from './AutoClips'
import VideoLink from './VideoLink'
import QuickMoments from './QuickMoments'
import EpisodeValidation from './EpisodeValidation'
import { automaticSettings, linkSettings, linkError, normalizeLink, isYouTube } from './videoLinkUtils'
import './App.css'

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const SocialPage = lazy(() => import('./SocialPage'))
const isActive = job => ['waiting', 'running', 'cancelling'].includes(job.state)

async function fetchWorkspace(signal, renderOnly) {
  const get = name => axios.get(`${API}/api/v1/${name}`, { signal })
  const [work, listing] = await Promise.all([get('queue'), renderOnly ? null : get('projects')])
  const active = work.data.jobs.filter(isActive)
  const refresh = !active.length || active.some(job => job.kind !== 'render')
  const projects = listing || (refresh && await get('projects'))
  return { queue: work.data, projects: projects?.data }
}

function TranscriptionControls({ project, disabled, starting, onStart }) {
  const saved = project.transcription_progress
  const [mode, setMode] = useState(saved?.mode || 'adaptive')
  return (
    <div className="transcription-controls">
      {saved && <button className="transcribe-button resume-button" disabled={disabled}
        onClick={() => onStart(project.id, undefined, saved.mode, true)}>
        Lanjutkan dari {saved.percent}% · {saved.mode === 'dual' ? 'ID + EN' : 'Adaptif'}
      </button>}
      <select value={mode} disabled={disabled} aria-label={`Mode transkripsi ${project.title}`}
        onChange={e => setMode(e.target.value)}>
        <option value="adaptive">Adaptif · hemat CPU</option>
        <option value="dual">Selalu cek ID + EN</option>
      </select>
      <button className="transcribe-button" onClick={() => onStart(project.id, undefined, mode)} disabled={disabled}>
        {starting ? 'Menyiapkan...' : saved ? 'Mulai ulang' : project.status === 'transcribed' ? 'Ulangi transkripsi' : 'Transkripsikan'}
      </button>
    </div>
  )
}

function TranscriptionProgress({ project, onPause, pending, waiting }) {
  const info = project.transcription_progress
  if (waiting) return <span className="processing-tag">DALAM ANTREAN</span>
  if (!info) return <span className="processing-tag">MEMPROSES SUARA STREAMER</span>
  const running = project.status === 'transcribing'
  return (
    <div className="transcription-progress">
      <div>
        <strong>{info.percent}%</strong>
        <span>{running ? info.pause_requested ? 'Menunggu jeda' : 'Transkripsi berjalan' : 'Progres tersimpan'}</span>
        <span>{info.completed} rentang ucapan selesai</span>
      </div>
      <progress aria-label={`Progres transkripsi ${project.title}`} value={info.percent} max="100" />
      {running && <button className="transcribe-button" disabled={pending || info.pause_requested}
        onClick={() => onPause(project.id)}>
        {info.pause_requested ? 'Menunggu rentang ini selesai…' : 'Jeda'}
      </button>}
    </div>
  )
}

function StreamerFocus({ duration, disabled, onStart }) {
  const [message, setMessage] = useState('')

  function submit(event) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const start = Number(data.get('start'))
    const end = Number(data.get('end'))
    if (start >= end) {
      setMessage('Waktu akhir harus lebih besar dari waktu mulai.')
      return
    }
    setMessage('')
    onStart({ start, end })
  }

  return (
    <details className="streamer-focus">
      <summary>Fokus streamer <span>Uji coba</span></summary>
      <form onSubmit={submit}>
        <p>Pilih 2–4 detik saat streamer berbicara sendiri dalam bahasa Indonesia. Contoh ini dipakai untuk mengenali suaranya di seluruh video.</p>
        <div className="focus-range">
          <label>Mulai (detik)
            <input type="number" name="start" min="0" max={duration} step="0.01" placeholder="2.24" required />
          </label>
          <label>Akhir (detik)
            <input type="number" name="end" min="0.01" max={duration} step="0.01" placeholder="4.05" required />
          </label>
          <button type="submit" disabled={disabled}>Transkripsi fokus</button>
        </div>
        {message && <p role="alert">{message}</p>}
        <p>Memerlukan Pyannote lokal. Hasil disimpan terpisah dan menjadi transkrip aktif.</p>
      </form>
    </details>
  )
}

function App() {
  const [social, setSocial] = useState(window.location.hash === '#social')
  useEffect(() => {
    const navigate = () => {
      setSocial(window.location.hash === '#social')
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])
  const [projects, setProjects] = useState([])
  const [queue, setQueue] = useState(null)
  const [automation, setAutomation] = useState({ enabled: false, count: 3, layout: 'portrait', refine: true, economy: true })
  const [title, setTitle] = useState('')
  const [sourceUrl, setSourceUrl] = useState('')
  const [referenceOnly, setReferenceOnly] = useState(false)
  const [createError, setCreateError] = useState('')
  const importing = Boolean(sourceUrl.trim()) && !referenceOnly
  const [quick, setQuick] = useState(true)
  const youtube = importing && isYouTube(sourceUrl)
  const previewFirst = youtube && quick
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [uploadingId, setUploadingId] = useState('')
  const [transcribingId, setTranscribingId] = useState('')
  const [error, setError] = useState('')

  const loadProjects = useCallback((signal, renderOnly = false) => {
    return fetchWorkspace(signal, renderOnly)
      .then(({ projects, queue }) => {
        if (signal?.aborted) return
        if (projects) setProjects(projects)
        setQueue(queue)
        setError('')
      })
      .catch(() => {
        if (!signal?.aborted) setError('Backend belum terhubung. Jalankan API FastAPI di alamat 127.0.0.1:8000.')
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false)
      })
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    loadProjects(controller.signal)
    return () => controller.abort()
  }, [loadProjects])

  const active = queue?.jobs.filter(isActive) || []
  const processing = projects.some(project => ['transcribing', 'importing'].includes(project.status))
  const running = !!active.length || processing
  const renderOnly = !processing && !!active.length && active.every(job => job.kind === 'render')
  useEffect(() => {
    if (!running) return
    const controller = new AbortController()
    let timer
    async function poll() {
      await loadProjects(controller.signal, renderOnly)
      if (!controller.signal.aborted) timer = setTimeout(poll, 2500)
    }
    timer = setTimeout(poll, 2500)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [running, renderOnly, loadProjects])

  function refreshProjects() {
    setLoading(true)
    loadProjects()
  }

  async function handleCreate(choice = null) {
    if (!title.trim() && !importing) return
    setSaving(true)
    setCreateError('')
    setError('')
    try {
      await axios.post(`${API}/api/v1/projects`, {
        title: title.trim(),
        source_url: normalizeLink(sourceUrl) || null,
        import_video: importing,
        automatic: importing && !choice ? linkSettings(automation) : null,
        quick: choice,
      })
      setTitle('')
      setSourceUrl('')
      setReferenceOnly(false)
      await loadProjects()
    } catch (err) {
      setCreateError(linkError(err))
    } finally {
      setSaving(false)
    }
  }

  async function handleUpload(id, file) {
    if (!file) return
    if (projects.find(p => p.id === id)?.transcription_progress &&
        !window.confirm('Ganti video dan hapus progres transkripsi yang tersimpan?')) return
    const formData = new FormData()
    formData.append('file', file)
    if (automation.enabled) {
      const { captions, render_plan } = automaticSettings(automation)
      if (captions) formData.append('captions', JSON.stringify(captions))
      formData.append('render_plan', JSON.stringify(render_plan))
    }
    setUploadingId(id)
    setError('')
    try {
      await axios.post(`${API}/api/v1/projects/${id}/video`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        params: automation.enabled ? {
          auto_clips_count: automation.count, layout: automation.layout, refine: automation.refine,
        } : {},
      })
      await loadProjects()
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Video gagal diunggah. Pastikan FFmpeg/FFprobe sudah terpasang.')
    } finally {
      setUploadingId('')
    }
  }

  async function handleAutomatic(project) {
    if (project.status === 'transcribed' &&
        !window.confirm('Gunakan transkrip aktif untuk memilih klip baru? Pilihan highlight akan diperbarui jika ada kandidat. MP4 lama tetap tersedia di riwayat.')) return
    setTranscribingId(project.id)
    try {
      await axios.post(`${API}/api/v1/projects/${project.id}/auto-clips`, automaticSettings(automation))
      await loadProjects()
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Klip otomatis belum berhasil diantrekan.')
    } finally {
      setTranscribingId('')
    }
  }

  async function handlePause(id) {
    setTranscribingId(id)
    try {
      await axios.post(`${API}/api/v1/projects/${id}/transcribe/pause`)
      await loadProjects()
    } catch (err) {
      setError(err.response?.data?.detail || 'Jeda belum berhasil. Periksa status proyek.')
    } finally {
      setTranscribingId('')
    }
  }

  async function handleTranscribe(id, anchor, languageMode, resume = false) {
    if (!resume && projects.find(p => p.id === id)?.transcription_progress &&
        !window.confirm('Mulai dari awal dan hapus progres transkripsi yang tersimpan?')) return
    setTranscribingId(id)
    setError('')
    try {
      await axios.post(`${API}/api/v1/projects/${id}/transcribe`, anchor, {
        params: { language_mode: languageMode, resume },
      })
      await loadProjects()
    } catch (err) {
      const detail = err.response?.data?.detail
      await loadProjects()
      setError(typeof detail === 'string' ? detail : 'Transkripsi gagal dimulai. Periksa waktu contoh suara.')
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
        <a className={'nav-item' + (social ? '' : ' active')} href="#projects"><span>▦</span> Projects</a>
        <a className={'nav-item' + (social ? ' active' : '')} href="#social"><span>↗</span> Media sosial</a>
        <div className="sidebar-note">
          <span className="status-dot" /> LOCAL MODE
          <p>Draf disimpan lokal. Video dikirim ke media sosial setelah Anda mengonfirmasi pengiriman.</p>
        </div>
        <div className="sidebar-bottom">AI VIDEO WORKSPACE<br /><span>VERSION 0.2.0</span></div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <span className="breadcrumb">Workspace <span>/</span> {social ? 'Media sosial' : 'Projects'}</span>
          <span className="local-pill"><span className="status-dot" /> Local environment</span>
        </header>

        {social ? <Suspense fallback={<p role="status">Memuat media sosial…</p>}>
          <SocialPage api={API} />
        </Suspense> : <div className="content">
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
              <div><h2>Buat proyek baru</h2><p>Tempel tautan video atau buat proyek untuk mengunggah file lokal.</p></div>
            </div>
            <form onSubmit={e => { e.preventDefault(); if (!previewFirst) handleCreate() }}>
              <label htmlFor="source-url">TAUTAN VIDEO <span>OPSIONAL</span></label>
              <input id="source-url" type="text" inputMode="url" autoComplete="off" maxLength={2083}
                value={sourceUrl} onChange={e => { setSourceUrl(e.target.value); setCreateError('') }}
                placeholder="https://youtu.be/… atau https://…/video.mp4" aria-describedby="link-help" />
              <p className="link-hint" id="link-help">Satu video YouTube publik, Shorts, atau tautan HTTPS langsung ke MP4, MOV, MKV, WebM dan M4V.</p>
              {sourceUrl.trim() && <label className="reference-switch">
                <input type="checkbox" checked={referenceOnly} onChange={e => setReferenceOnly(e.target.checked)} />
                Simpan tautan sebagai referensi saja
              </label>}
              <label htmlFor="project-title">NAMA PROYEK {importing && <span>OPSIONAL</span>}</label>
              <input id="project-title" value={title} onChange={(e) => setTitle(e.target.value)}
                placeholder={importing ? 'Gunakan judul video' : 'Contoh: Podcast episode 01'} maxLength={120} required={!importing} />
              {createError && <div className="error-banner" role="alert">{createError}</div>}
              {youtube && <div className="quick-switch" role="group" aria-label="Cara memproses YouTube">
                <button type="button" aria-pressed={quick} disabled={saving} onClick={() => setQuick(true)}>Cari momen cepat</button>
                <button type="button" aria-pressed={!quick} disabled={saving} onClick={() => setQuick(false)}>Impor biasa · Whisper</button>
              </div>}
              {!previewFirst && <div className="form-footer">
                <p>Gunakan video milik sendiri atau yang boleh Anda unduh dan proses. Maksimal 2 jam dan 500 MB.</p>
                <button type="submit" disabled={saving || (!title.trim() && !importing)}>{saving ? 'Menyimpan…'
                  : importing ? (automation.enabled ? 'Impor dan buat klip' : 'Impor video') : '＋ Buat proyek'}</button>
              </div>}
            </form>
            {previewFirst && <QuickMoments key={normalizeLink(sourceUrl)} link={sourceUrl} base={API + '/api/v1'}
              saving={saving} onImport={handleCreate} initialLayout={automation.layout} />}
          </section>

          {error && <div className="error-banner" role="alert">{error}</div>}

          <EpisodeValidation />
          <AutoSettings config={automation} onChange={setAutomation} />
          <JobQueue url={`${API}/api/v1/queue`} data={queue} reload={loadProjects} automation={automation}
            videos={projects.filter(project => project.status === 'video_uploaded')} />

          <section className="projects-section" id="projects">
            <div className="section-heading"><div><div className="eyebrow">LIBRARY</div><h2>Proyek kamu</h2></div><button className="refresh-button" onClick={refreshProjects} disabled={loading}>↻ Refresh</button></div>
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
                      <input type="file" accept=".mp4,.mov,.mkv,.webm,.m4v,video/*" disabled={!!uploadingId || active.some(job => job.project_id === project.id) || ['transcribing','importing'].includes(project.status)} onChange={(event) => { handleUpload(project.id, event.target.files?.[0]); event.target.value = '' }} />
                    </label>
                    {project.ranges_only && <small>Impor sebagian · hanya klip terpilih</small>}
                    {project.video_filename && !project.ranges_only && project.status !== 'transcribing' && (
                      <TranscriptionControls project={project} onStart={handleTranscribe}
                        starting={transcribingId === project.id} disabled={!!transcribingId || !!uploadingId} />
                    )}
                    {!project.ranges_only && ['video_uploaded', 'transcribed'].includes(project.status) &&
                      <button className="transcribe-button auto-start" onClick={() => handleAutomatic(project)}
                        disabled={!!transcribingId || !!uploadingId || active.some(job => job.project_id === project.id)}>
                        Buat klip otomatis · maks. {automation.count}
                      </button>}
                    {(project.status === 'transcribing' || project.transcription_progress) &&
                      <TranscriptionProgress project={project} onPause={handlePause} pending={!!transcribingId}
                        waiting={active.some(job => job.project_id === project.id && job.state === 'waiting')} />}
                    {project.status === 'transcribed' && <a className="transcript-link" href={`${API}/api/v1/projects/${project.id}/transcript`} target="_blank" rel="noreferrer">100% · Lihat transkrip ↗</a>}
                    {project.status === 'transcription_failed' && <span className="failed-tag" title={project.transcription_error || ''}>TRANSKRIPSI GAGAL</span>}
                    {!project.video_filename && <span className="draft-tag">{project.status === 'importing' ? 'IMPOR' : 'DRAFT'}</span>}
                    <button className="delete-button" disabled={['transcribing','importing'].includes(project.status) || active.some(job => job.project_id === project.id)} onClick={() => handleDelete(project.id)} aria-label={`Hapus ${project.title}`}>×</button>
                    {!project.video_filename && <VideoLink project={project} jobs={queue?.jobs} automation={automation}
                      base={`${API}/api/v1`} reload={loadProjects} />}
                    {project.video_filename && !project.ranges_only && project.status !== 'transcribing' && (
                      <StreamerFocus
                        key={project.video_filename}
                        duration={project.video_duration_seconds}
                        disabled={!!transcribingId || !!uploadingId}
                        onStart={(anchor) => handleTranscribe(project.id, anchor)}
                      />
                    )}
                    {project.transcription_error && <p className="transcript-error" role="alert">{project.transcription_error}</p>}
                    <ClipResults jobs={queue?.jobs.filter(job => job.project_id === project.id) || []}
                      url={`${API}/api/v1/queue`} reload={loadProjects} />
                    {project.status === 'transcribed' && (
                      <Highlights key={`clips-${project.updated_at}`} url={`${API}/api/v1/projects/${project.id}/highlights`}
                        jobs={queue?.jobs} queueUrl={`${API}/api/v1/queue`} reload={loadProjects} />
                    )}
                    {project.video_filename && !project.ranges_only && project.status !== 'transcribing' && (
                      <DialogueReview
                        key={project.updated_at}
                        hasCheckpoint={!!project.transcription_progress}
                        dictionaryEnabled={project.dictionary_enabled}
                        projectUrl={`${API}/api/v1/projects/${project.id}`}
                        onSaved={updated => setProjects(items => items.map(p => p.id === updated.id ? updated : p))}
                      />
                    )}
                  </article>
                ))}
              </div>
            )}
          </section>
          <footer className="page-footer">BUILT FOR CREATORS <span>•</span> LOCAL-FIRST VIDEO TOOL</footer>
        </div>}
      </section>
    </main>
  )
}

export default App
