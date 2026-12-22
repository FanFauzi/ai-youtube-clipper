import { useEffect, useRef, useState } from 'react'
import MomentEvidence, { Channels } from './MomentEvidence'
import ClipQuality from './ClipQuality'
import PrepareUpload from './PrepareUpload'
import Refinement from './Refinement'
import SubtitleOptions from './SubtitleOptions'
import { defaults } from './subtitleTemplates'
import { CanvasNotice } from './MotionOptions'
import { CaptionNotice } from './CaptionPolicy'
import BatchOptions from './BatchOptions'
import RetryRender from './RetryRender'
import { maxBatch, ranks } from './batchPlan'
import { resultGroups } from './projectWorkspace'
import './AutoClips.css'

const cameraNames = {
  screen: 'Layar utuh',
  face: 'Wajah', activity: 'Gerakan', center: 'Tengah', corner: 'Sudut kiri atas', split: 'Podcast dua sisi',
}

function timestamp(value) {
  const seconds = Math.floor(value)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

export function AutoSettings({ config, onChange, manual = false }) {
  function update(values) {
    onChange({ ...config, ...values })
  }
  const captions = config.captions ?? defaults
  return <section className="auto-settings" aria-label="Pengaturan klip otomatis">
    <div>
      {!manual && <label className="auto-switch">
        <input type="checkbox" checked={config.enabled} onChange={e => update({ enabled: e.target.checked })} />
        Proses otomatis setelah unggah atau impor
      </label>}
      <label className="auto-switch">
        <input type="checkbox" checked={config.refine} onChange={e => update({ refine: e.target.checked })} />
        Perbaiki klip secara otomatis
      </label>
      <p>{config.refine ? 'Maksimal satu render ulang jika ada perbaikan yang bisa diuji. Versi awal tetap tersedia.'
        : 'Hasil render pertama langsung dinilai tanpa perbaikan tambahan.'}</p>
    </div>
    <label>Maksimal
      <select value={config.count} onChange={e => update({ count: Number(e.target.value) })}>
        {ranks(maxBatch).map(n => <option value={n} key={n}>{n} klip</option>)}
      </select>
    </label>
    <label>Tata letak
      <select value={config.layout} onChange={e => update({ layout: e.target.value })}>
        <option value="portrait">Vertikal</option>
        <option value="gaming">Gaming</option>
      </select>
    </label>
    <details className="auto-subtitles">
      <summary>Subtitle untuk klip otomatis</summary>
      <SubtitleOptions settings={captions} change={fields => update({ captions: { ...captions, ...fields } })} />
    </details>
    <BatchOptions automatic items={ranks(config.count).map(id => ({ id }))}
      captions={captions} overrides={config.overrides} economy={config.economy}
      captionMode={config.captionMode} motion={config.motion} motions={config.motions}
      fastEncode={config.fastEncode} resolution={config.resolution} layout={config.layout} effects={config.effects} change={update} />
  </section>
}

function ClipCard({ job, url, reload, focused }) {
  const card = useRef(null)
  useEffect(() => {
    if (focused) card.current?.scrollIntoView({ block: 'center' })
  }, [focused])
  const [show, setShow] = useState(false)
  const player = useRef(null)
  const target = useRef(0)
  function seek(at) {
    target.current = Math.max(0, at - job.start - 1)
    if (!player.current) return setShow(true)
    player.current.currentTime = target.current
    player.current.play().catch(() => {})
  }
  const timed = Number.isFinite(job.start) && Number.isFinite(job.end)
  const label = job.rank ? 'Klip ' + job.rank : 'Render #' + job.id
  const src = `${url}/${job.id}`
  return <article ref={card} data-focused={focused || undefined} className={job.best ? 'auto-clip quality-first' : 'auto-clip'}>
    {job.best && <span className="quality-best">{job.quality.status === 'ready'
      ? 'Rekomendasi terbaik' : 'Prioritas tinjauan'}</span>}
    <div className="auto-clip-top">
      <strong>{label} · {job.resolution ?? 720}p</strong>
      {timed && <><span>{timestamp(job.start)} – {timestamp(job.end)}</span>
      <span>{Math.round(job.end - job.start)} dtk</span></>}
    </div>
    {job.custom_template && <p>Template khusus</p>}
    <ClipQuality job={job} onSeek={timed && job.download ? seconds => seek(job.start + seconds) : null} />
    <Refinement job={job} url={url} />
    {job.potential && <MomentEvidence potential={job.potential} story={job.story} onSeek={timed && job.download ? seek : null} />}
    {job.download ? <>
      <p>Fokus · {job.streamer ? 'Wajah di sudut layar' : cameraNames[job.camera] || 'Otomatis'}</p>
      <CanvasNotice status={job.canvas_status} />
      <CaptionNotice action={job.caption_action} />
      {job.camera === 'corner' && <p>Wajah belum terdeteksi. Periksa posisi kamera.</p>}
      {show && <video className="chosen-video" ref={player} playsInline controls autoPlay src={`${src}/video`}
        onLoadedMetadata={e => { e.currentTarget.currentTime = target.current }}
        aria-label={`Pratinjau ${label}`} />}
      <div className="auto-actions">
        <button onClick={() => { target.current = 0; setShow(!show) }}>{show ? 'Tutup' : 'Putar'}</button>
        <a href={`${src}/video`}>↓ MP4</a>
        {job.has_subtitles && <a href={`${src}/subtitles.srt`}>↓ SRT</a>}
        <PrepareUpload job={job} url={url} />
      </div>
    </> : <p>{job.error || ({ running: 'Merender dan menilai klip…', waiting: 'Menunggu render', cancelled: 'Dibatalkan' })[job.state]}</p>}
    {job.state === 'failed' && <RetryRender job={job} url={url} reload={reload} />}
  </article>
}

export function ClipResults({ jobs, url, reload, renderId }) {
  const [selected, setSelected] = useState('')
  const groups = resultGroups(jobs)
  const target = renderId && groups.find(group => group.clips.some(job => String(job.id) === renderId))
  const current = groups.find(group => String(group.id) === selected) || target || groups[0]
  if (!current) return null
  const { clips, plan } = current
  const pending = clips.some(job => ['waiting', 'running'].includes(job.state))
  const evaluated = clips.some(job => job.quality)
  const requested = plan?.automatic.count ?? clips[0]?.requested
  const failed = clips.filter(job => job.state === 'failed').length
  return <section className="auto-results" aria-label="Hasil klip">
    {renderId && !target && <p role="status">Render ini sudah tidak tersedia. Menampilkan hasil terbaru.</p>}
    {groups.length > 1 && <label className="result-select">Riwayat render
      <select value={String(current.id)} onChange={e => setSelected(e.target.value)}>
        {groups.map(group => <option key={group.id} value={group.id}>
          {group.id === 'manual' ? 'Render manual' : 'Batch #' + group.id} · {group.clips.length} klip
        </option>)}
      </select>
    </label>}
    <h4>{current.id === 'manual' ? 'Render manual' : 'Hasil klip'} {clips.length > 0 && <span>· {clips.filter(job => job.download).length} dari {plan?.found || clips.length} selesai</span>}</h4>
    {plan?.state === 'waiting' && <p>Menunggu pemilihan highlight…</p>}
    {plan?.state === 'running' && <p>Meninjau suara, gambar, dan alur cerita…</p>}
    {plan?.state === 'failed' && <p role="alert">{plan.error}</p>}
    {plan?.state === 'cancelled' && <p>Pemilihan dibatalkan. Hasil sebelumnya tersedia di riwayat.</p>}
    {plan?.found === 0 && <p>Belum ada percakapan utuh berdurasi 20–60 detik yang memenuhi kriteria. Tinjau transkrip atau pilih video lain.</p>}
    {clips.length > 0 && clips.length < requested &&
      <p>Ditemukan {clips.length} momen berbeda yang memenuhi kriteria dari target {requested} klip.</p>}
    {failed > 0 && <p>{failed} render gagal. Ulangi dari kartu klip yang gagal untuk mempertahankan hasil lainnya.</p>}
    {!!clips.length && <>
      {pending ? <p role="status">Peringkat kualitas muncul setelah seluruh render selesai.</p> :
        evaluated && <p>Urutan mengikuti kelayakan publikasi, lalu skor kualitas. Nomor klip mengikuti urutan awal.</p>}
      {!pending && evaluated && !clips.some(job => job.best) &&
        <p>Belum ada rekomendasi. Periksa hasil evaluasi tiap klip.</p>}
      {clips[0].potential && !clips[0].potential.channels && <p>Skor hanya menggunakan transkrip.</p>}
      <Channels channels={clips[0].potential?.channels} />
      <div className="auto-grid">{clips.map(job => <ClipCard key={job.id} job={job} focused={String(job.id) === renderId} url={url} reload={reload} />)}</div>
    </>}
  </section>
}
