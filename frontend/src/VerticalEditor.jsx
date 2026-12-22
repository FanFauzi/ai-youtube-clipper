import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import ClipQuality from './ClipQuality'
import PrepareUpload from './PrepareUpload'
import SubtitleOptions from './SubtitleOptions'
import OutputResolution from './OutputResolution'
import ClipEffects from './ClipEffects'
import MotionGraphics from './MotionGraphics.jsx'
import { graphicsProblem } from './motionGraphics'
import CommandEditor from './CommandEditor'
import ReferenceStyle from './ReferenceStyle'
import { focusAt, maxPoints, setFocus } from './focusPoints'
import { CanvasNotice } from './MotionOptions'
import CaptionPolicy, { CaptionNotice } from './CaptionPolicy'
import { defaults } from './subtitleTemplates'

const modes = {
  screen: 'Layar utuh dengan latar buram',
  split: 'Sisi kiri di atas, sisi kanan di bawah',
  face: 'Mengikuti wajah',
  activity: 'Mengikuti area kontras atau bergerak',
  center: 'Fokus tengah',
  manual: 'Posisi tetap',
  corner: 'Wajah tidak ditemukan. Periksa posisi kamera kiri atas atau atur manual.',
}

const initial = {
  layout: 'portrait', auto: true, x: 0.5, y: 0.5, zoom: 1,
  full_game: true, game_x: 0.5, burn: true, detect_embedded: true, compact: false, resolution: 720, focus_points: [], ...defaults,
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

export default function VerticalEditor({ url, revision, clip, blocked, onProcessing, jobs, queueUrl, reload }) {
  const [open, setOpen] = useState(false)
  const [settings, setSettings] = useState(initial)
  const [at, setAt] = useState(1)
  const [preview, setPreview] = useState(null)
  const [sample, setSample] = useState(null)
  const [command, setCommand] = useState('')
  const [previous, setPrevious] = useState(null)
  const [musicName, setMusicName] = useState('')
  const [render, setRender] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const request = useRef(null)
  const viewer = useRef(null)
  const player = useRef(null)
  const gaming = settings.layout === 'gaming'
  const split = settings.layout === 'split'
  const screen = settings.layout === 'screen'
  const current = preview && preview.settings === settings && at === preview.at
  const playing = sample && !sample.trial && sample.settings === settings && at === sample.at
  const duration = Math.floor((clip.end - clip.start) * 10 + 1e-6) / 10
  const graphicsError = graphicsProblem(settings.graphics, duration)
  const points = settings.focus_points
  const position = focusAt(points, at, settings)
  const marked = points.some(point => point.at === at)
  const full = points.length >= maxPoints && !marked

  const job = jobs?.find(item => item.id === render?.id)
  const queueActive = jobs?.some(item => ['running', 'waiting', 'cancelling'].includes(item.state))
  const downloading = job?.download && `${queueUrl}/${job.id}/video`
  const sampleSrc = sample?.src

  useEffect(() => () => request.current?.abort(), [])
  useEffect(() => () => { if (sampleSrc) URL.revokeObjectURL(sampleSrc) }, [sampleSrc])

  function change(fields) {
    setPrevious(null)
    const next = { ...settings, ...fields }
    if (['screen', 'split'].includes(next.layout) && next.effects) {
      next.effects = { ...next.effects, zoom: 'off' }
    }
    setSettings(next)
    setSample(null)
    setError('')
  }

  function editCommand(text) {
    setCommand(text)
    if (sample?.trial) setSample(null)
    setError('')
  }

  function applyCommand(proposal, reference = false) {
    setPrevious({ settings, at, reference })
    setCommand('')
    setSettings(proposal)
    setError('')
    if (sample?.trial && sample.reference !== reference) {
      setSample(null)
    } else if (sample?.frame) {
      setAt(sample.at)
      setPreview({ ...sample.frame, at: sample.at, settings: proposal })
      setSample(null)
    } else if (sample?.trial) {
      setAt(sample.at)
      setSample({ ...sample, trial: false, settings: proposal })
    } else setSample(null)
  }

  function undoCommand() {
    setSettings(previous.settings)
    setAt(previous.at)
    setPrevious(null)
    setSample(null)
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

  function move(fields) {
    if (!points.length) return change(fields)
    change({ focus_points: setFocus(points, at, { ...position, ...fields }) })
  }

  async function processVideo(action, file, config = settings, from = at, reference = false) {
    if (graphicsError && action !== 'music') return setError(graphicsError)
    const exporting = action === 'render'
    const trial = action === 'trial'
    const sampling = trial || action === 'sample'
    const uploading = action === 'music' || action === 'reference'
    request.current = new AbortController()
    setBusy(action)
    onProcessing(action)
    setError('')
    try {
      let payload = config.auto ? { ...config, focus_points: [] } : config
      if (uploading) {
        if (action === 'music' && file.size > 12 * 1024 * 1024) return setError('Musik maksimal 12 MiB.')
        payload = new FormData()
        payload.append('file', file)
      }
      const endpoint = exporting ? 'queue' : sampling ? 'sample' : action === 'still' ? 'preview' : action
      const { data, headers } = await axios.post(`${url}/${endpoint}`, payload, {
        signal: request.current.signal,
        responseType: sampling ? 'blob' : 'json',
        params: { revision, at: exporting || uploading ? undefined : from },
      })
      if (action === 'reference') return data
      if (uploading) {
        setMusicName(file.name)
        change({ effects: { ...settings.effects, music: 'off', track: data.track } })
      } else if (action === 'still') {
        setSample({ frame: data, at: from, trial: true, reference })
      } else if (sampling) {
        setSample({ src: URL.createObjectURL(data), canvasStatus: headers?.['x-canvas-status'], at: from, settings: config, trial, reference })
      } else if (exporting) {
        setRender({ id: data.id, settings })
        await reload()
      } else {
        setSample(null)
        setPreview({ ...data, settings: config, at: from })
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
    if (open) setSample(null)
    if (!open && !preview && !queueActive) processVideo('preview')
    setOpen(!open)
  }

  function showGraphics(action, time) {
    const start = Math.min(time, duration - .1)
    setAt(start)
    processVideo(action, null, settings, start)
    viewer.current?.scrollIntoView({ block: 'nearest' })
  }

  return (
    <section className="vertical-editor">
      <button type="button" className="crop-toggle" aria-expanded={open} disabled={blocked} onClick={toggle}>
        {open ? 'Tutup pengaturan 9:16' : 'Atur video 9:16 dan render MP4'} <span>{open ? '−' : '+'}</span>
      </button>
      {open && <>
        <CommandEditor settings={settings} duration={duration} at={at} command={command} edit={editCommand}
          sample={sample?.trial && !sample.reference ? sample : null} apply={applyCommand}
          undo={previous && !previous.reference && undoCommand}
          preview={(proposal, start, still) => processVideo(still ? 'still' : 'trial', null, proposal, start)}
          blocked={blocked || !!busy} queueActive={queueActive} status={busy} error={error} />
        <ReferenceStyle settings={settings} at={at} blocked={blocked || !!busy} pending={!!command.trim()}
          queueActive={queueActive} busy={busy} error={error} analyze={file => processVideo('reference', file)}
          sample={sample?.trial && sample.reference ? sample : null}
          clear={() => { if (sample?.reference && sample.trial) setSample(null); setError('') }}
          preview={(proposal, start, still) => processVideo(still ? 'still' : 'trial', null, proposal, start, true)}
          apply={proposal => applyCommand(proposal, true)} undo={previous?.reference && undoCommand} />
        <div className="crop-grid">
          <div className="crop-view" ref={viewer}>
            <div className="crop-frame">
              {playing ? <video src={sample.src} aria-label="Cuplikan efek dan audio" controls playsInline autoPlay /> :
                preview ? <img alt={`Pratinjau vertikal pada detik ${preview.at}`}
                src={`data:image/jpeg;base64,${preview.image}`} /> : '9:16'}
            </div>
            {playing ? <p>Cuplikan 720p dari detik {at}. Hasil akhir mengikuti Resolusi MP4.</p> :
              preview && <p>{current ? (preview.kind === 'manual' && points.length > 1
              ? 'Mengikuti titik fokus manual' : preview.streamer ? 'Mengikuti wajah di sudut layar' : modes[preview.kind]) : 'Pengaturan berubah. Perbarui pratinjau.'}</p>}
            {(playing || current) && <CanvasNotice status={playing ? sample.canvasStatus : preview.canvas_status} />}
            {current && <CaptionNotice action={preview.caption_action} />}
          </div>
          <fieldset disabled={blocked}>
            <legend>Tata letak · 9:16</legend>
            <OutputResolution resolution={settings.resolution} change={change}
              fastEncode={settings.fast_encode} compact={!!settings.compact} />
            <div className="crop-modes">
              <button aria-pressed={settings.layout === 'portrait'} onClick={() => change({ layout: 'portrait', auto: true })}>Vertikal</button>
              <button aria-pressed={screen} onClick={() => change({ layout: 'screen', auto: true })}>Layar utuh</button>
              <button aria-pressed={gaming} onClick={() => change({ layout: 'gaming', auto: true })}>Gaming</button>
              <button aria-pressed={split} onClick={() => change({ layout: 'split', auto: true })}>Podcast</button>
            </div>
            {gaming && <p>Kamera di atas, gameplay di bawah. Sesuaikan posisi kamera jika letaknya berbeda.</p>}
            {screen ? <p>Seluruh tampilan video dipertahankan untuk tutorial atau presentasi.</p> :
              split ? <p>Untuk dua pembicara dalam satu gambar lebar. Potongan kiri di atas, kanan di bawah.</p> :
              <label><input type="checkbox" checked={settings.auto} onChange={e => focus(e.target.checked)} />
                {gaming ? 'Cari wajah untuk panel kamera' : 'Ikuti wajah atau gerakan'}</label>}
            <Slider name="Waktu pratinjau" value={at} max={Math.floor((clip.end - clip.start - .1) * 10) / 10}
              step={0.1} unit=" dtk" onChange={setAt} />
            <MotionGraphics value={settings.graphics} text={clip.text} duration={duration} at={at}
              change={graphics => change({ graphics })} burn={settings.burn} problem={graphicsError}
              report={preview?.settings === settings ? preview.graphics : null} show={showGraphics}
              queueActive={queueActive} />
            <ClipEffects value={settings.effects} layout={settings.layout} at={at}
              duration={duration} change={effects => change({ effects })}
              onUpload={file => processVideo('music', file)} musicName={musicName} sample={() => processVideo('sample')}
              queueActive={queueActive} />
            {!settings.auto && <>
              <fieldset disabled={full}>
                <Slider name="Posisi horizontal" value={position.x} onChange={x => move({ x })} />
                <Slider name="Posisi vertikal" value={position.y} onChange={y => move({ y })} />
              </fieldset>
              <div className="focus-timeline">
                <strong>Titik fokus · {points.length}/{maxPoints}</strong>
                <p>{full ? 'Pilih titik yang sudah ada atau hapus satu titik untuk mengatur posisi baru.'
                  : points.length ? 'Geser waktu lalu atur posisi untuk menyimpan titik berikutnya. Kamera bergerak di antara titik.'
                  : 'Atur posisi tetap atau tandai posisi pertama untuk mengikuti perpindahan subjek.'}</p>
                <div className="crop-modes">
                  {points.map(point => <button type="button" key={point.at} aria-pressed={point.at === at}
                    onClick={() => setAt(point.at)}>{point.at.toFixed(1)} dtk</button>)}
                </div>
                {marked ? <button type="button" onClick={() => change({
                  ...position, focus_points: points.filter(p => p.at !== at),
                })}>Hapus titik ini</button> :
                  <button type="button" disabled={full} onClick={() => change({
                    focus_points: setFocus(points, at, position),
                  })}>Tandai posisi pada {at.toFixed(1)} dtk</button>}
              </div>
              <Slider name="Perbesaran" min={1} max={8} step={0.01} value={settings.zoom} unit="×"
                onChange={zoom => change({ zoom })} />
            </>}
            {gaming && <>
              <label><input type="checkbox" checked={settings.full_game}
                onChange={e => change({ full_game: e.target.checked })} />Tampilkan seluruh layar game</label>
              {!settings.full_game && <Slider name="Posisi gameplay" value={settings.game_x}
                onChange={game_x => change({ game_x })} />}
            </>}
            <CaptionPolicy value={!settings.burn ? 'source' : settings.detect_embedded ? 'auto' : 'add'}
              change={mode => change({ burn: mode !== 'source', detect_embedded: mode === 'auto' })} />
            <SubtitleOptions settings={settings} change={change} />
            <div className="crop-actions">
              <button onClick={() => processVideo('preview')}>Perbarui pratinjau</button>
              <button className="highlight-save" disabled={!!command.trim() || !!graphicsError} onClick={() => processVideo('render')}>Antrekan render MP4</button>
            </div>
            {!!command.trim() && <p>Terapkan atau batalkan perintah teks sebelum render.</p>}
            {graphicsError && <p role="alert">{graphicsError}</p>}
          </fieldset>
        </div>
        {busy && !['trial', 'still', 'reference'].includes(busy) && <p role="status">{busy === 'music' ? 'Menyiapkan musik…' :
          busy === 'render' ? 'Menambahkan ke antrean…' : 'Menyiapkan pratinjau…'}</p>}
        {['waiting', 'running'].includes(job?.state) && <p role="status">Render ada di antrean. Panel boleh ditutup.</p>}
        {job?.error && <p role="alert">{job.error}</p>}
        {error && <p role="alert">{error}</p>}
        {downloading && <div className="crop-result">
          <video ref={player} src={downloading} playsInline controls aria-label="Hasil render vertikal" />
          <div>
            <strong>{render.settings === settings ? 'MP4 siap diunduh' : 'Hasil pengaturan sebelumnya'}</strong>
            <CanvasNotice status={job?.canvas_status} />
            <p>Video juga tersedia di riwayat antrean.</p>
            <a href={downloading} download={`highlight-${clip.id}-${render.settings.layout}.mp4`}>↓ Unduh MP4</a>
            <PrepareUpload job={job} url={queueUrl} />
          </div>
        </div>}
        {downloading && <ClipQuality job={job} onSeek={seconds => {
          player.current.currentTime = Math.max(0, seconds - 1)
          player.current.play().catch(() => {})
        }} />}
      </>}
    </section>
  )
}
