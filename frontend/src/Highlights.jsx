import { useState } from 'react'
import axios from 'axios'
import VerticalEditor from './VerticalEditor'

function time(seconds) {
  const tenths = Math.round(seconds * 10)
  const minutes = Math.floor(tenths / 600)
  const rest = String(Math.floor(tenths / 10) % 60).padStart(2, '0')
  return `${minutes}:${rest},${tenths % 10}`
}

function SubtitleDownloads({ url, revision, clip }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function download(extension) {
    setBusy(true)
    setError('')
    try {
      const { data } = await axios.get(`${url}.${extension}`, {
        params: { revision }, responseType: 'blob',
      })
      const link = document.createElement('a')
      link.href = URL.createObjectURL(data)
      link.download = `highlight-${clip.id}.${extension}`
      link.click()
      setTimeout(() => URL.revokeObjectURL(link.href), 1000)
    } catch {
      setError('Subtitle tidak dapat diunduh. Buka ulang highlight dan periksa pilihan tersimpan.')
    } finally {
      setBusy(false)
    }
  }

  return <>
    <div className="subtitle-tools">
      <strong>Subtitle otomatis</strong>
      {['srt', 'vtt'].map(ext => (
        <button key={ext} disabled={busy} onClick={() => download(ext)}
          aria-label={`Unduh ${ext.toUpperCase()} untuk cuplikan ${time(clip.start)}`}>
          ↓ {ext.toUpperCase()}
        </button>
      ))}
    </div>
    {error && <p role="alert">{error}</p>}
  </>
}

function Preview({ clip, src, trackSrc }) {
  const [failed, setFailed] = useState(false)
  const [trackError, setTrackError] = useState('')
  if (failed) return <p role="alert">Video tidak dapat diputar. Periksa format video atau buka ulang daftar.</p>
  function checkPosition({ currentTarget: player }) {
    if (player.currentTime >= clip.end) {
      player.pause()
      player.currentTime = clip.start
    } else if (player.currentTime < clip.start - 0.05) {
      player.currentTime = clip.start
    }
  }
  return <>
    <video className="clip-preview" controls playsInline autoPlay crossOrigin="anonymous"
      src={src} aria-label={`Pratinjau mulai ${time(clip.start)}`}
      onLoadedMetadata={e => { e.currentTarget.currentTime = clip.start }}
      onTimeUpdate={checkPosition} onPlay={checkPosition}
      onError={e => { if (e.target === e.currentTarget) setFailed(true) }}>
      {trackSrc && <track default kind="subtitles" srcLang="mul" label="Percakapan asli" src={trackSrc}
        onLoad={() => setTrackError('')} onError={() => setTrackError(trackSrc)} />}
    </video>
    {trackSrc && trackError === trackSrc && <p role="alert">Gagal memuat subtitle. Buka ulang daftar highlight.</p>}
  </>
}

export default function Highlights({ url, jobs, queueUrl, reload }) {
  const [open, setOpen] = useState(false)
  const [data, setData] = useState(null)
  const [selected, setSelected] = useState([])
  const [active, setActive] = useState('')
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(false)

  async function run(action) {
    setBusy(action)
    setError('')
    setSaved(false)
    try {
      if (action === 'load') {
        const response = await axios.get(url)
        setData(response.data)
        setSelected(response.data.selected)
      } else if (action === 'rank') {
        const response = await axios.post(`${url}/rank`, null, { params: { revision: data.revision } })
        setData({ ...data, ...response.data })
      } else {
        await axios.put(url, { revision: data.revision, clip_ids: selected })
        setData({ ...data, selected })
        setSaved(true)
      }
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Tidak bisa memproses highlight. Coba lagi.')
    } finally {
      setBusy('')
    }
  }

  function toggle() {
    setOpen(!open)
    setActive('')
    if (!open) {
      setData(null)
      run('load')
    }
  }

  const changed = data && (data.selected.length !== selected.length ||
    selected.some(id => !data.selected.includes(id)))
  return (
    <section className="highlights">
      <button className="highlight-toggle" aria-expanded={open} disabled={!!busy} onClick={toggle}>
        {open ? 'Tutup highlight −' : 'Cari highlight +'}
      </button>
      {open && <>
        {busy === 'load' && <p role="status">Mencari percakapan utuh…</p>}
        {error && <p role="alert">{error}</p>}
        {data?.partial && <p>Transkrip masih sebagian. Hasil hanya mencakup dialog yang tersedia.</p>}
        {data?.clips.length === 0 && <p>{data.duration < 20
          ? 'Video ini terlalu pendek. Highlight membutuhkan minimal 20 detik.'
          : 'Belum ada percakapan utuh yang cukup jelas selama 20–60 detik. Coba periksa transkrip lewat Pulihkan dialog.'}</p>}
        {data?.clips.length > 0 && <>
          <div className="highlight-row">
            <strong>{data.clips.length} cuplikan · {data.method === 'ollama' ? 'Urutan Qwen' : 'Urutan berdasarkan dialog'}</strong>
            {data.clips.length > 1 && data.method !== 'ollama' &&
              <button disabled={!!busy} onClick={() => run('rank')}>
                {busy === 'rank' ? 'Mengurutkan…' : 'Urutkan dengan AI lokal'}
              </button>}
          </div>
          {busy === 'rank' && <p role="status">Qwen sedang membaca cuplikan di perangkat ini. Bisa memakan waktu hingga dua menit.</p>}
          {data.method === 'fallback' && <p role="status">Ollama belum siap atau jawabannya tidak valid. Urutan awal tetap tersedia.</p>}
          <p>Centang cuplikan lalu klik Simpan pilihan untuk mengaktifkan subtitle dan render 9:16. Kontrol CC menyembunyikan subtitle di pratinjau asli. Waktu frasa diperkirakan jika waktu kata tidak tersedia.</p>
          {data.clips.map(clip => {
            const subtitles = data.selected.includes(clip.id) ? `${url}/${clip.id}/subtitles` : null
            return (
              <div className="highlight-item" key={clip.id}>
                <div className="highlight-row">
                  <label>
                    <input type="checkbox" checked={selected.includes(clip.id)} disabled={busy === 'save'}
                      onChange={e => {
                        setSaved(false)
                        setSelected(e.target.checked ? [...selected, clip.id] : selected.filter(id => id !== clip.id))
                      }} />
                    {time(clip.start)} – {time(clip.end)} · {Math.round(clip.end - clip.start)} dtk
                  </label>
                  <button aria-expanded={active === clip.id} onClick={() => setActive(active === clip.id ? '' : clip.id)}>
                    {active === clip.id ? 'Tutup video' : '▶ Pratinjau'}
                  </button>
                </div>
                <span>{clip.reasons.join(' · ')}{clip.reviewed && ' · Memuat koreksi'}</span>
                {active === clip.id && <Preview clip={clip} src={`${url}/video?revision=${data.revision}`}
                  trackSrc={subtitles && `${subtitles}.vtt?revision=${data.revision}&timeline=source`} />}
                <p>{clip.text}</p>
                {subtitles && <SubtitleDownloads url={subtitles} revision={data.revision} clip={clip} />}
                {subtitles && <VerticalEditor url={`${url}/${clip.id}/vertical`} revision={data.revision} clip={clip}
                  jobs={jobs} queueUrl={queueUrl} reload={reload}
                  blocked={!!busy} onProcessing={setBusy} />}
              </div>
            )
          })}
          <div className="highlight-row">
            <span role="status">{selected.length} dipilih{saved ? ' · Tersimpan' : changed ? ' · Belum disimpan' : ''}</span>
            <button className="highlight-save" disabled={!!busy || !changed} onClick={() => run('save')}>
              {busy === 'save' ? 'Menyimpan…' : 'Simpan pilihan'}
            </button>
          </div>
        </>}
      </>}
    </section>
  )
}
