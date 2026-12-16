import { useEffect, useRef, useState } from 'react'
import axios from 'axios'

const modes = {
  face: 'Mengikuti wajah',
  activity: 'Mengikuti area kontras atau bergerak',
  center: 'Fokus tengah',
  manual: 'Posisi tetap',
  corner: 'Wajah tidak ditemukan. Periksa posisi kamera kiri atas atau atur manual.',
}

const initial = {
  layout: 'portrait', auto: true, x: 0.5, y: 0.5, zoom: 1,
  full_game: true, game_x: 0.5, burn: true, compact: false,
}

function Slider({ name, value, onChange, min = 0, max = 1, step = 0.01, unit = '%' }) {
  return (
    <label className="crop-slider">
      {name}
      <output>{unit === '%' ? Math.round(value * 100) : Number(value.toFixed(2))}{unit}</output>
      <input type="range" min={min} max={max} step={step} value={value}
        aria-label={name} onChange={event => onChange(Number(event.target.value))} />
    </label>
  )
}

export default function VerticalEditor({ url, revision, clip, blocked, onProcessing }) {
  const [open, setOpen] = useState(false)
  const [settings, setSettings] = useState(initial)
  const [at, setAt] = useState(1)
  const [preview, setPreview] = useState(null)
  const [render, setRender] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const request = useRef(null)
  const gaming = settings.layout === 'gaming'
  const current = preview && preview.settings === settings && at === preview.at

  useEffect(() => () => {
    if (render) URL.revokeObjectURL(render.url)
  }, [render])

  useEffect(() => () => request.current?.abort(), [])

  function change(fields) {
    setSettings({ ...settings, ...fields })
    setError('')
  }

  function focus(auto) {
    if (!auto && current) {
      const [x, y] = preview.position
      change({ auto, x, y, zoom: preview.zoom })
    } else {
      change({ auto })
    }
  }

  async function processVideo(action) {
    const exporting = action === 'render'
    request.current = new AbortController()
    setBusy(action)
    onProcessing(action)
    setError('')
    try {
      const { data } = await axios.post(`${url}/${action}`, settings, {
        signal: request.current.signal,
        params: { revision, at: exporting ? undefined : at },
        responseType: exporting ? 'blob' : 'json',
      })
      if (exporting) {
        setRender({ url: URL.createObjectURL(data), settings })
      } else {
        setPreview({ ...data, settings, at })
      }
    } catch (err) {
      if (axios.isCancel(err)) return
      let response = err.response?.data
      if (response instanceof Blob) {
        try { response = JSON.parse(await response.text()) } catch { response = null }
      }
      setError(typeof response?.detail === 'string' ? response.detail
        : 'Video tidak dapat diproses. Periksa backend lokal dan coba lagi.')
    } finally {
      setBusy('')
      onProcessing('')
    }
  }

  function toggle() {
    if (!open && !preview) processVideo('preview')
    setOpen(!open)
  }

  return (
    <section className="vertical-editor">
      <button type="button" className="crop-toggle" aria-expanded={open} disabled={blocked} onClick={toggle}>
        {open ? 'Tutup pengaturan 9:16' : 'Atur video 9:16 dan render MP4'} <span>{open ? '−' : '+'}</span>
      </button>
      {open && <>
        <div className="crop-grid">
          <div className="crop-view">
            <div className="crop-frame">
              {preview ? <img alt={`Pratinjau vertikal pada detik ${preview.at}`}
                src={`data:image/jpeg;base64,${preview.image}`} /> : '9:16'}
            </div>
            {preview && <p>{current ? modes[preview.kind] : 'Pengaturan berubah. Perbarui pratinjau.'}</p>}
          </div>
          <fieldset disabled={blocked}>
            <legend>Tata letak · 720 × 1280</legend>
            <div className="crop-modes">
              <button aria-pressed={!gaming} onClick={() => change({ layout: 'portrait', auto: true })}>Vertikal</button>
              <button aria-pressed={gaming} onClick={() => change({ layout: 'gaming', auto: true })}>Gaming</button>
            </div>
            {gaming && <p>Kamera di atas, gameplay di bawah. Sesuaikan posisi kamera jika letaknya berbeda.</p>}
            <label><input type="checkbox" checked={settings.auto} onChange={e => focus(e.target.checked)} />
              {gaming ? 'Cari wajah untuk panel kamera' : 'Ikuti wajah atau gerakan'}</label>
            {!settings.auto && <>
              <Slider name="Posisi horizontal" value={settings.x} onChange={x => change({ x })} />
              <Slider name="Posisi vertikal" value={settings.y} onChange={y => change({ y })} />
              <Slider name="Perbesaran" min={1} max={8} step={0.01} value={settings.zoom} unit="×"
                onChange={zoom => change({ zoom })} />
            </>}
            {gaming && <>
              <label><input type="checkbox" checked={settings.full_game}
                onChange={e => change({ full_game: e.target.checked })} />Tampilkan seluruh layar game</label>
              {!settings.full_game && <Slider name="Posisi gameplay" value={settings.game_x}
                onChange={game_x => change({ game_x })} />}
            </>}
            <label><input type="checkbox" checked={settings.burn}
              onChange={e => change({ burn: e.target.checked })} />Tanam subtitle di video</label>
            <label><input type="checkbox" checked={settings.compact}
              onChange={e => change({ compact: e.target.checked })} />Utamakan MP4 lebih kecil (render lebih lama)</label>
            <Slider name="Waktu pratinjau" value={at} max={Math.floor((clip.end - clip.start - .1) * 10) / 10}
              step={0.1} unit=" dtk" onChange={setAt} />
            <div className="crop-actions">
              <button onClick={() => processVideo('preview')}>Perbarui pratinjau</button>
              <button className="highlight-save" onClick={() => processVideo('render')}>Render MP4</button>
            </div>
          </fieldset>
        </div>
        {busy && <p role="status">{busy === 'preview' ? 'Menyiapkan pratinjau…' : 'Merender video di perangkat ini. Biarkan panel tetap terbuka…'}</p>}
        {error && <p role="alert">{error}</p>}
        {render && <div className="crop-result">
          <video src={render.url} playsInline controls aria-label="Hasil render vertikal" />
          <div>
            <strong>{render.settings === settings ? 'MP4 siap diunduh' : 'Hasil pengaturan sebelumnya'}</strong>
            <p>Unduh sebelum menutup daftar highlight.</p>
            <a href={render.url} download={`highlight-${clip.id}-${render.settings.layout}.mp4`}>↓ Unduh MP4</a>
          </div>
        </div>}
      </>}
    </section>
  )
}
