import { useState } from 'react'
import axios from 'axios'
import './VideoLink.css'

import { AutoSettings } from './AutoClips'
import { automaticSettings, linkSettings, linkError, normalizeLink, isYouTube } from './videoLinkUtils'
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

export default function VideoSource({ project, base, automation, configure, onSaved, onBusy }) {
  const replacing = Boolean(project?.video_filename)
  const [tab, setTab] = useState(replacing ? 'file' : 'link')
  const [link, setLink] = useState(project?.source_url || '')
  const [title, setTitle] = useState('')
  const [file, setFile] = useState(null)
  const [quick, setQuick] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const local = tab === 'file'
  const draft = tab === 'draft'
  const youtube = tab === 'link' && isYouTube(link)
  const preview = youtube && quick
  const ready = local ? file : draft ? title.trim() : link.trim()
  const automatic = automation.enabled && !draft

  async function submit(choice = null) {
    if (!ready || busy) return
    if (local && file.size > 500 * 1024 * 1024) return setError('Ukuran video melebihi 500 MB.')
    if (replacing && !window.confirm('Ganti video proyek ini? Transkrip, pilihan klip dan hasil render lama akan dihapus. Unduh dulu hasil yang ingin disimpan.')) return
    const origin = window.location.hash
    setBusy(true)
    onBusy?.(true)
    setError('')
    let created
    try {
      const payload = { source_url: local ? null : normalizeLink(link) || null,
        automatic: local || draft || choice ? null : linkSettings(automation), quick: choice }
      if (!project) {
        const name = title.trim() || (local ? file.name.replace(/\.[^.]+$/, '').trim().slice(0, 120) || 'Video lokal' : '')
        const response = await axios.post(base + '/projects', { ...payload, title: name, import_video: tab === 'link' })
        created = response.data
      } else if (!local) {
        await axios.post(base + '/projects/' + project.id + '/import', payload)
      }
      const id = project?.id || created.id
      if (local) {
        const body = new FormData()
        body.append('file', file)
        if (automatic) {
          const { captions, render_plan } = automaticSettings(automation)
          if (captions) body.append('captions', JSON.stringify(captions))
          body.append('render_plan', JSON.stringify(render_plan))
        }
        await axios.post(base + '/projects/' + id + '/video', body, {
          params: automatic ? { auto_clips_count: automation.count, layout: automation.layout, refine: automation.refine } : {},
        })
      }
      setFile(null)
      await onSaved(id, origin)
    } catch (err) {
      const message = linkError(err)
      if (created?.id) await onSaved(created.id, origin, 'Draf tersimpan. Unggah ulang video di Sumber. ' + message)
      else setError(message)
    } finally {
      setBusy(false)
      onBusy?.(false)
    }
  }

  return <section className="studio-source">
    {!replacing && <div className="studio-tabs" role="group" aria-label="Sumber video">
      {Object.entries({ link: 'Tautan', file: 'File lokal', ...(!project && { draft: 'Draf' }) }).map(([key, label]) =>
        <button key={key} type="button" aria-pressed={tab === key} disabled={busy}
          onClick={() => { setTab(key); setError('') }}>{label}</button>)}
    </div>}
    <form className="source-fields" onSubmit={e => { e.preventDefault(); if (!preview) submit() }}>
      {local ? <label className="studio-file" onDragOver={e => e.preventDefault()}
        onDrop={e => { e.preventDefault(); if (!busy) setFile(e.dataTransfer.files[0] || null) }}>
        <strong>{file ? file.name : replacing ? 'Pilih video pengganti' : 'Pilih atau seret video ke sini'}</strong>
        <span>{file ? (file.size / 1048576).toFixed(1) + ' MB · Klik untuk mengganti' : 'MP4, MOV, MKV, WebM, M4V'}</span>
        <input type="file" accept=".mp4,.mov,.mkv,.webm,.m4v,video/*" disabled={busy}
          aria-label="Pilih file video" onChange={e => { setFile(e.target.files[0] || null); e.target.value = '' }} />
      </label> : <label>{draft ? 'Tautan referensi · opsional' : 'Tautan video'}
        <input id="source-url" inputMode="url" autoComplete="off" disabled={busy} value={link} maxLength={2083}
          onChange={e => { setLink(e.target.value); setError('') }} placeholder="Tempel tautan YouTube, Shorts atau video langsung" />
      </label>}
      {!project && <label>Nama proyek{!draft && ' · opsional'}
        <input id="project-title" maxLength={120} disabled={busy} required={draft} value={title}
          onChange={e => setTitle(e.target.value)} placeholder={draft ? 'Nama proyek' : local ? 'Gunakan nama file' : 'Gunakan judul video'} />
      </label>}
      {youtube && <div className="quick-switch" role="group" aria-label="Cara memproses YouTube">
        <button type="button" aria-pressed={quick} disabled={busy} onClick={() => setQuick(true)}>Cari momen cepat</button>
        <button type="button" aria-pressed={!quick} disabled={busy} onClick={() => setQuick(false)}>Impor biasa · Whisper</button>
      </div>}
    </form>
    {error && <p className="error-banner" role="alert">{error}</p>}
    {preview ? <QuickMoments key={normalizeLink(link)} link={link} base={base}
      saving={busy} onImport={submit} initialLayout={automation.layout} /> : <>
      {!draft && <details className="studio-fold">
        <summary>Klip otomatis · {automatic ? 'maks. ' + automation.count + ' klip' : 'nonaktif'}</summary>
        <AutoSettings config={automation} onChange={configure} />
      </details>}
      <div className="form-footer">
        <p>{draft ? 'Simpan proyek tanpa mengunduh video.' : 'Gunakan video berizin hingga 2 jam dan 500 MB.'}</p>
        <button type="button" disabled={!ready || busy} onClick={() => submit()}>
          {busy ? 'Memproses…' : draft ? 'Simpan draf' : automatic ? 'Impor dan buat klip' :
            local ? replacing ? 'Ganti video' : 'Unggah video' : 'Impor video'}
        </button>
      </div>
    </>}
  </section>
}
