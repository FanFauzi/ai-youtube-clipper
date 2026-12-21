import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import VerticalEditor from './VerticalEditor'
import MomentEvidence, { Channels } from './MomentEvidence'
import { PerformanceRanking, PerformanceEvidence } from './PerformanceRanking'
import { performanceOrder } from './performanceOrder'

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

function Preview({ clip, src, trackSrc, player, startAt }) {
  const origin = clip.media_origin || 0
  const [failed, setFailed] = useState(false)
  const [trackError, setTrackError] = useState('')
  if (failed) return <p role="alert">Video tidak dapat diputar. Periksa format video atau buka ulang daftar.</p>
  function checkPosition({ currentTarget: player }) {
    if (player.currentTime >= clip.end - origin) {
      player.pause()
      player.currentTime = clip.start - origin
    } else if (player.currentTime < clip.start - origin - 0.05) {
      player.currentTime = clip.start - origin
    }
  }
  return <>
    <video ref={player} className="clip-preview" controls playsInline autoPlay crossOrigin="anonymous"
      src={src} aria-label={`Pratinjau mulai ${time(clip.start)}`}
      onLoadedMetadata={e => { e.currentTarget.currentTime = startAt - origin }}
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
  const [analysis, setAnalysis] = useState(null)
  const [startAt, setStartAt] = useState(0)
  const player = useRef(null)
  const status = jobs?.find(job => job.id === analysis)?.state
  const scanning = analysis !== null && !['done', 'failed', 'cancelled'].includes(status)

  useEffect(() => {
    if (status !== 'done') return
    const controller = new AbortController()
    axios.get(url, { signal: controller.signal }).then(({ data }) => {
      if (controller.signal.aborted) return
      setData(data)
      setSelected(data.selected)
      setAnalysis(null)
    }).catch(() => {
      if (!controller.signal.aborted) setError('Buka ulang daftar untuk melihat hasil analisis.')
    })
    return () => controller.abort()
  }, [status, url])

  function preview(clip, at) {
    const position = Math.max(clip.start, at - 1)
    setActive(clip.id)
    setStartAt(position)
    if (active === clip.id && player.current) {
      player.current.currentTime = position - (clip.media_origin || 0)
      player.current.play().catch(() => {})
    }
  }

  async function run(action) {
    setBusy(action)
    setError('')
    setSaved(false)
    try {
      if (action === 'load') {
        setAnalysis(null)
        const response = await axios.get(url)
        setData(response.data)
        setSelected(response.data.selected)
      } else if (action === 'analyze') {
        setActive('')
        const response = await axios.post(`${url}/analyze`, null, { params: { revision: data.revision } })
        setAnalysis(response.data.id)
        await reload()
      } else if (action === 'rank') {
        const response = await axios.post(`${url}/rank`, null, { params: { revision: data.revision } })
        setData({ ...data, ...response.data, performance: null })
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
        {data?.duration >= 20 && !data.ranges_only && <>
          <div className="highlight-row">
            <button className="moment-scan" disabled={!!busy || scanning || changed} onClick={() => run('analyze')}>
              {data.channels ? 'Analisis ulang alur, audio dan video' : 'Analisis alur, audio dan video'}
            </button>
            <span>{changed ? 'Simpan pilihan sebelum analisis.' : 'Pilihan tersimpan dipertahankan.'}</span>
          </div>
          {scanning && <p role="status">Memproses alur cerita, audio dan video di antrean…</p>}
          {['failed', 'cancelled'].includes(status) && <p role="alert">Analisis terhenti. Periksa antrean.</p>}
          <Channels channels={data.channels} />
          {data.channels && data.method === 'rules' && <p>Penilaian memakai dialog tanpa sinyal audio atau visual tambahan.</p>}
        </>}
        {data?.clips.length === 0 && <p>{data.duration < 20
          ? 'Video ini terlalu pendek. Highlight membutuhkan minimal 20 detik.'
          : 'Belum ada percakapan utuh yang cukup jelas selama 20–60 detik. Coba periksa transkrip lewat Pulihkan dialog.'}</p>}
        {data?.clips.length > 0 && <>
          <div className="highlight-row">
            <strong>{data.clips.length} cuplikan · {data.method === 'ollama' ? 'Urutan Qwen'
              : data.clips[0].potential.channels ? 'Analisis multimodal' : 'Berdasarkan dialog'}</strong>
            {data.clips.length > 1 && data.method !== 'ollama' &&
              <button disabled={!!busy || scanning} onClick={() => run('rank')}>
                {busy === 'rank' ? 'Mengurutkan…' : 'Urutkan dengan AI lokal'}
              </button>}
          </div>
          {busy === 'rank' && <p role="status">Qwen sedang membaca cuplikan di perangkat ini. Bisa memakan waktu hingga dua menit.</p>}
          {data.method === 'fallback' && <p role="status">Ollama belum siap atau jawabannya tidak valid. Urutan awal tetap tersedia.</p>}
          <PerformanceRanking key={data.revision} base={queueUrl.slice(0, -'/queue'.length)}
            query={{ project_id: url.split('/').at(-2), revision: data.revision }}
            disabled={!!busy || scanning} report={data.performance}
            setReport={value => setData(old => old === data ? { ...old, performance: value } : old)} />
          <p>Centang cuplikan lalu klik Simpan pilihan untuk mengaktifkan subtitle dan render 9:16. Kontrol CC menyembunyikan subtitle di pratinjau asli. Waktu frasa diperkirakan jika waktu kata tidak tersedia.</p>
          {performanceOrder(data.clips, data.performance?.scores).map(clip => {
            const subtitles = data.selected.includes(clip.id) ? `${url}/${clip.id}/subtitles` : null
            return (
              <div className="highlight-item" key={clip.id}>
                <div className="highlight-row">
                  <label>
                    <input type="checkbox" checked={selected.includes(clip.id)} disabled={!!busy || scanning}
                      onChange={e => {
                        setSaved(false)
                        setSelected(e.target.checked ? [...selected, clip.id] : selected.filter(id => id !== clip.id))
                      }} />
                    {time(clip.start)} – {time(clip.end)} · {Math.round(clip.end - clip.start)} dtk
                  </label>
                  <button aria-expanded={active === clip.id} onClick={() => active === clip.id ? setActive('') : preview(clip, clip.start)}>
                    {active === clip.id ? 'Tutup video' : '▶ Pratinjau'}
                  </button>
                </div>
                <span>{clip.reasons.join(' · ')}{clip.reviewed && ' · Memuat koreksi'}</span>
                <PerformanceEvidence result={data.performance?.scores[clip.id]} />
                <MomentEvidence potential={clip.potential} story={clip.story} onSeek={at => preview(clip, at)} />
                {active === clip.id && <Preview clip={clip} player={player} startAt={startAt} src={`${url}/video?revision=${data.revision}&clip_id=${clip.id}`}
                  trackSrc={subtitles && `${subtitles}.vtt?revision=${data.revision}&timeline=source`} />}
                <p>{clip.text}</p>
                {subtitles && <SubtitleDownloads url={subtitles} revision={data.revision} clip={clip} />}
                {subtitles && <VerticalEditor url={`${url}/${clip.id}/vertical`} revision={data.revision} clip={clip}
                  jobs={jobs} queueUrl={queueUrl} reload={reload}
                  blocked={!!busy || scanning} onProcessing={setBusy} />}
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
