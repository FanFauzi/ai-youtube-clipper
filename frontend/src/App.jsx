import { lazy, Suspense, useCallback, useEffect, useState } from 'react'
import axios from 'axios'
import DialogueReview from './DialogueReview'
import Highlights from './Highlights'
import JobQueue from './JobQueue'
import { AutoSettings, ClipResults } from './AutoClips'
import VideoSource, { ImportProgress } from './VideoLink'
import ProjectLibrary from './ProjectLibrary'
import { isActive, projectSource, projectState } from './projectWorkspace'
import EpisodeValidation from './EpisodeValidation'
import { automaticSettings } from './videoLinkUtils'
import './App.css'
import './ProjectWorkspace.css'

const API = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'
const SocialPage = lazy(() => import('./SocialPage'))
const base = API + '/api/v1'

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
  const [route, setRoute] = useState(window.location.hash)
  const social = route === '#social'
  const [, projectId, renderId] = /^#project\/([^/]+)(?:\/render\/(\d+))?$/.exec(route) || []
  const [filters, setFilters] = useState({ search: '', status: '' })
  useEffect(() => {
    const navigate = () => {
      setRoute(window.location.hash)
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])
  const [projects, setProjects] = useState([])
  const [queue, setQueue] = useState(null)
  const [automation, setAutomation] = useState({ enabled: false, count: 3, layout: 'portrait', refine: true, economy: true })
  const [loading, setLoading] = useState(true)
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

  async function sourceSaved(id, origin, message = '') {
    await loadProjects()
    if (origin === '#new' && window.location.hash === origin) window.location.hash = '#project/' + id
    if (message) setError(message)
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
    if (!window.confirm('Hapus proyek beserta video lokal, transkrip dan hasil render?')) return
    try {
      await axios.delete(`${API}/api/v1/projects/${id}`)
      setProjects(items => items.filter(project => project.id !== id))
      if (window.location.hash.split('/')[1] === id) window.location.hash = '#projects'
      await loadProjects()
    } catch {
      setError('Proyek gagal dihapus. Coba lagi.')
    }
  }

  const project = projects.find(item => item.id === projectId)
  const sourceProps = { base, automation, configure: setAutomation, onSaved: sourceSaved }
  const jobs = queue?.jobs || []
  const library = !['#queue', '#review'].includes(route)

  return (
    <main className={social ? "app-shell" : "app-shell studio-shell"}>
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="Clipforge home">
          <span className="brand-mark">C</span>
          <span>clipforge<span className="brand-dot">.</span></span>
        </a>
        {social ? <>
          <div className="side-label">WORKSPACE</div>
          <a className="nav-item" href="#projects"><span>▦</span> Projects</a>
          <a className="nav-item active" href="#social"><span>↗</span> Media sosial</a>
          <div className="sidebar-note">
            <span className="status-dot" /> LOCAL MODE
            <p>Draf disimpan lokal. Video dikirim ke media sosial setelah Anda mengonfirmasi pengiriman.</p>
          </div>
          <div className="sidebar-bottom">AI VIDEO WORKSPACE<br /><span>VERSION 0.2.0</span></div>
        </> : <>
            <nav className="studio-nav" aria-label="Navigasi proyek">
              <a href="#projects" aria-current={library ? 'page' : undefined}>Proyek</a>
              <a href="#queue" aria-current={route === '#queue' ? 'page' : undefined}>Antrean {!!active.length && <b>{active.length}</b>}</a>
              <a href="#review" aria-current={route === '#review' ? 'page' : undefined}>Uji pembuka</a>
              <a href="#social">Media sosial</a>
            </nav>
          <span className="local-pill"><span className="status-dot" />Lokal</span>
        </>}
      </aside>

      <section className="main-area">
        {social && <header className="topbar">
          <span className="breadcrumb">Workspace <span>/</span> Media sosial</span>
          <span className="local-pill"><span className="status-dot" /> Local environment</span>
        </header>}

        {social ? <Suspense fallback={<p role="status">Memuat media sosial…</p>}>
          <SocialPage api={API} />
        </Suspense> : <div className="content studio">
          {error && <div className="error-banner" role="alert">{error}
            <button className="studio-button" onClick={refreshProjects} disabled={loading}>Muat ulang</button>
          </div>}
          {route === '#new' ? <>
            <a className="studio-back" href="#projects">← Semua proyek</a>
            <header className="studio-heading"><h1>Proyek baru</h1></header>
            <div className="studio-panel"><VideoSource {...sourceProps} /></div>
          </> : route === '#queue' ? <>
            <JobQueue url={base + '/queue'} data={queue} reload={loadProjects} automation={automation}
              videos={projects.filter(item => item.status === 'video_uploaded')} />
            <details className="studio-fold">
              <summary>Pengaturan klip otomatis · {automation.enabled ? 'aktif' : 'nonaktif'}</summary>
              <AutoSettings config={automation} onChange={setAutomation} />
            </details>
          </> : route === '#review' ? <>
            <header className="studio-heading"><h1>Uji pembuka</h1></header>
            <p>Untuk menilai episode baru, pilih <a href="#new">Proyek baru</a>, tempel tautan YouTube dan buka opsi pencarian.</p>
            <EpisodeValidation />
          </> : projectId ? <>
            <a className="studio-back" href="#projects">← Semua proyek</a>
            {project ? <ProjectDetail key={route} project={project} renderId={renderId} jobs={jobs.filter(job => job.project_id === project.id)}
              sourceProps={sourceProps} reload={loadProjects} pending={transcribingId}
              transcribe={handleTranscribe} pause={handlePause} automatic={handleAutomatic} remove={handleDelete}
              update={updated => setProjects(items => items.map(p => p.id === updated.id ? updated : p))} />
              : <p role="status">{loading ? 'Memuat proyek…' : 'Proyek tidak ditemukan.'}</p>}
          </> : <ProjectLibrary projects={projects} jobs={jobs} loading={loading} refresh={refreshProjects}
            filters={filters} change={setFilters} />}
        </div>}
      </section>
    </main>
  )
}

function ProjectDetail({ project, renderId, jobs, sourceProps, reload, pending, transcribe, pause, automatic, remove, update }) {
  const { automation, configure } = sourceProps
  const { label, state, ready, running } = projectState(project, jobs)
  const [tab, setTab] = useState('')
  const [uploading, setUploading] = useState(false)
  const video = !!project.video_filename
  const transcribed = project.status === 'transcribed'
  const transcribing = project.status === 'transcribing'
  const hasResults = jobs.some(job => job.kind === 'render' || (job.kind === 'select' && job.automatic))
  const tabs = {
    ...(video && !project.ranges_only && { clips: 'Buat klip', speech: 'Transkrip' }),
    ...(project.ranges_only && transcribed && { clips: 'Edit klip' }),
    ...(hasResults && { results: 'Hasil (' + ready + ')' }),
    source: 'Sumber',
  }
  const selected = tabs[tab] ? tab : !video ? 'source' : hasResults ? 'results'
    : transcribing || project.transcription_progress ? 'speech' : tabs.clips ? 'clips' : 'source'
  const current = jobs.find(isActive)
  const url = base + '/projects/' + project.id
  const disabled = !!pending || running || uploading
  function select(next) {
    document.querySelectorAll('.studio-panel video, .studio-panel audio').forEach(media => media.pause())
    setTab(next)
  }
  return <>
    <header className="studio-heading detail-heading">
      <div><h1>{project.title}</h1><p>{projectSource(project)}</p></div>
      <span className={'studio-status ' + state}>{label}</span>
    </header>
    {running && <div className="studio-running">
      {project.status === 'importing' ? <ImportProgress progress={current?.progress} />
        : transcribing ? <TranscriptionProgress project={project} pending={!!pending} onPause={pause}
          waiting={current?.state === 'waiting'} /> : <span>{current?.state === 'waiting' ? 'Menunggu giliran' : 'Memproses proyek…'}</span>}
      <a href="#queue">Buka antrean →</a>
    </div>}
    {project.transcription_error && <p className="transcript-error" role="alert">{project.transcription_error}</p>}
    {Object.keys(tabs).length > 1 && <div className="studio-tabs" role="group" aria-label="Alat proyek">
      {Object.entries(tabs).map(([id, title]) => <button key={id} type="button"
        aria-pressed={selected === id} onClick={() => select(id)}>{title}</button>)}
    </div>}
    {tabs.clips && <section className="studio-panel" hidden={selected !== 'clips'}>
      {!project.ranges_only && <>
        <div className="studio-line">
          <div><h2>Klip otomatis</h2><p>{transcribed ? 'Gunakan transkrip aktif.' : 'Transkripsikan video dan pilih momen terbaik.'}</p></div>
          <button className="studio-primary" disabled={disabled || !['video_uploaded', 'transcribed'].includes(project.status)}
            onClick={() => automatic(project)}>Buat hingga {automation.count} klip</button>
        </div>
        <details className="studio-fold">
          <summary>Atur jumlah, tata letak dan gaya</summary>
          <AutoSettings config={automation} onChange={configure} manual />
        </details>
      </>}
      {transcribed ? <Highlights key={project.updated_at} url={url + '/highlights'} jobs={jobs}
        queueUrl={base + '/queue'} reload={reload} />
        : !project.ranges_only && <div className="studio-line">
          <div><h2>Pilih momen sendiri</h2><p>Siapkan transkrip untuk mencari dan menyunting klip.</p></div>
          <button className="studio-button" onClick={() => select('speech')}>Buka transkrip →</button>
        </div>}
    </section>}
    {tabs.speech && <section className="studio-panel" hidden={selected !== 'speech'}>
      <div className="studio-line"><h2>Transkrip</h2>
        {transcribed && <a className="transcript-link" href={url + '/transcript'} target="_blank" rel="noreferrer">Lihat transkrip ↗</a>}
      </div>
      {!transcribing && <>
        {project.transcription_progress && <TranscriptionProgress project={project} onPause={pause} />}
        <TranscriptionControls project={project} onStart={transcribe} starting={pending === project.id} disabled={disabled} />
        <StreamerFocus key={project.video_filename} duration={project.video_duration_seconds} disabled={disabled}
          onStart={anchor => transcribe(project.id, anchor)} />
        <DialogueReview key={project.updated_at} hasCheckpoint={!!project.transcription_progress}
          dictionaryEnabled={project.dictionary_enabled} projectUrl={url} onSaved={update} />
      </>}
    </section>}
    {hasResults && <section className="studio-panel" hidden={selected !== 'results'}>
      <ClipResults renderId={renderId} jobs={jobs} url={base + '/queue'} reload={reload} />
    </section>}
    <section className="studio-panel" hidden={selected !== 'source'}>
      {video && <div className="studio-line"><h2>{project.video_filename}</h2>
        {project.ranges_only && transcribed && <a href={url + '/transcript'} target="_blank" rel="noreferrer">Lihat transkrip ↗</a>}</div>}
      {project.status === 'import_failed' && <p role="alert">{jobs.find(job => job.kind === 'import')?.error || 'Impor gagal. Coba lagi.'}</p>}
      {!running && <VideoSource key={project.video_filename || 'draft'} project={project} onBusy={setUploading} {...sourceProps} />}
      <div className="studio-danger">
        <button type="button" className="studio-button" disabled={disabled} onClick={() => remove(project.id)}>Hapus proyek</button>
      </div>
    </section>
  </>
}

export default App
