import { useState } from 'react'
import axios from 'axios'
import './VideoLink.css'

import { linkSettings, linkError, normalizeLink, isYouTube } from './videoLinkUtils'
import QuickMoments from './QuickMoments'

export function ImportProgress({ progress }) {
  const { stage, bytes = 0, total } = progress || {}
  const percent = total ? Math.min(99, Math.floor(100 * bytes / total)) : null
  const mb = (bytes / 1048576).toFixed(1)
  return <div className="import-progress" role="status">
    {['downloading', 'copying'].includes(stage) ? <>
      <span>{stage === 'copying' ? 'Menyalin' : 'Mengunduh'} · {mb} MB {percent != null && `· ${percent}%`}</span>
      <progress aria-label="Progres unduhan" max="100" value={percent ?? undefined} />
    </> : <span>{({ waiting: 'Menunggu giliran impor', checking: 'Memeriksa video…' })[stage] || 'Menghubungkan ke sumber…'}</span>}
  </div>
}

export default function VideoLink({ project, jobs, automation, base, reload }) {
  const [link, setLink] = useState(project.source_url || '')
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const job = jobs?.filter(item => item.project_id === project.id && item.kind === 'import')
    .sort((a, b) => b.id - a.id)[0]
  const active = project.status === 'importing' || ['waiting', 'running', 'cancelling'].includes(job?.state)
  const failed = project.status === 'import_failed'

  async function submit(quick = null) {
    setError('')
    setBusy(true)
    try {
      await axios.post(`${base}/projects/${project.id}/import`, {
        source_url: normalizeLink(link), automatic: quick ? null : linkSettings(automation), quick,
      })
      setOpen(false)
      await reload()
    } catch (err) {
      setError(linkError(err))
    } finally {
      setBusy(false)
    }
  }

  if (active) return <div className="project-link">
    {job?.state === 'cancelling' ? 'Membatalkan impor…' : <ImportProgress progress={job?.progress} />}
  </div>
  return <div className="project-link">
    {failed && <p role="alert">{job?.error || 'Impor gagal. Periksa tautan dan coba lagi.'}</p>}
    <button type="button" onClick={() => setOpen(!open)} aria-expanded={open}>
      {open ? 'Tutup' : failed ? 'Coba lagi / edit tautan' : 'Impor dari tautan'}
    </button>
    {open && <form onSubmit={e => { e.preventDefault(); submit() }}>
      <input type="text" inputMode="url" autoComplete="off" aria-label={`Tautan video ${project.title}`}
        value={link} maxLength={2083} placeholder="https://youtu.be/… atau https://…/video.mp4"
        onChange={e => setLink(e.target.value)} required />
      <button type="submit" disabled={busy || !link.trim()}>{automation.enabled ? 'Impor dan buat klip' : 'Mulai impor'}</button>
      {error && <p role="alert">{error}</p>}
    </form>}
    {open && isYouTube(link) && <details className="quick-panel">
      <summary>Cari momen cepat sebelum impor</summary>
      <QuickMoments key={normalizeLink(link)} link={link} base={base}
        saving={busy} initialLayout={automation.layout} onImport={submit} />
    </details>}
  </div>
}
