import { useRef, useState } from 'react'
import MomentEvidence, { Channels } from './MomentEvidence'
import ClipQuality from './ClipQuality'
import PrepareUpload from './PrepareUpload'
import Refinement from './Refinement'
import SubtitleOptions from './SubtitleOptions'
import { defaults } from './subtitleTemplates'
import BatchOptions from './BatchOptions'
import RetryRender from './RetryRender'
import { maxBatch, ranks } from './batchPlan'
import './AutoClips.css'

const cameraNames = {
  screen: 'Layar utuh',
  face: 'Wajah', activity: 'Gerakan', center: 'Tengah', corner: 'Sudut kiri atas', split: 'Podcast dua sisi',
}

function timestamp(value) {
  const seconds = Math.floor(value)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

export function AutoSettings({ config, onChange }) {
  function update(values) {
    onChange({ ...config, ...values })
  }
  const captions = config.captions ?? defaults
  return <section className="auto-settings" aria-label="Pengaturan klip otomatis">
    <div>
      <h2>Klip otomatis</h2>
      <label className="auto-switch">
        <input type="checkbox" checked={config.enabled} onChange={e => update({ enabled: e.target.checked })} />
        Proses otomatis setelah upload atau impor
      </label>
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
      resolution={config.resolution} layout={config.layout} effects={config.effects} change={update} />
  </section>
}

function ClipCard({ job, url, reload }) {
  const [show, setShow] = useState(false)
  const player = useRef(null)
  const target = useRef(0)
  function seek(at) {
    target.current = Math.max(0, at - job.start - 1)
    if (!player.current) return setShow(true)
    player.current.currentTime = target.current
    player.current.play().catch(() => {})
  }
  const src = `${url}/${job.id}`
  return <article className={job.best ? 'auto-clip quality-first' : 'auto-clip'}>
    {job.best && <span className="quality-best">{job.quality.status === 'ready'
      ? 'Rekomendasi terbaik' : 'Prioritas tinjauan'}</span>}
    <div className="auto-clip-top">
      <strong>Klip {job.rank} · {job.resolution ?? 720}p</strong>
      <span>{timestamp(job.start)} – {timestamp(job.end)}</span>
      <span>{Math.round(job.end - job.start)} dtk</span>
    </div>
    {job.custom_template && <p>Template khusus</p>}
    <ClipQuality job={job} onSeek={seconds => seek(job.start + seconds)} />
    <Refinement job={job} url={url} />
    <MomentEvidence potential={job.potential} story={job.story} onSeek={job.download ? seek : null} />
    {job.download ? <>
      <p>Fokus · {cameraNames[job.camera] || 'Otomatis'}</p>
      {job.camera === 'corner' && <p>Wajah belum terdeteksi. Periksa posisi kamera.</p>}
      {show && <video className="chosen-video" ref={player} playsInline controls autoPlay src={`${src}/video`}
        onLoadedMetadata={e => { e.currentTarget.currentTime = target.current }}
        aria-label={`Pratinjau klip ${job.rank}`} />}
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

export function ClipResults({ jobs, url, reload }) {
  const selection = jobs.filter(job => job.kind === 'select' && job.automatic)
    .sort((a, b) => b.id - a.id)[0]
  const renders = jobs.filter(job => job.batch && job.potential)
  const batch = Math.max(selection?.id || 0, ...renders.map(job => job.batch))
  if (!batch) return null
  const clips = renders.filter(job => job.batch === batch)
    .sort((a, b) => (a.quality_rank ?? Infinity) - (b.quality_rank ?? Infinity) || a.rank - b.rank)
  const pending = clips.some(job => ['waiting', 'running'].includes(job.state))
  const evaluated = clips.some(job => job.quality)
  const plan = selection?.id === batch ? selection : null
  const requested = plan?.automatic.count ?? clips[0]?.requested
  const failed = clips.filter(job => job.state === 'failed').length
  if (!clips.length && !plan) return null
  return <section className="auto-results" aria-label="Hasil klip otomatis">
    <h4>Klip otomatis {clips.length > 0 && <span>· {clips.filter(job => job.download).length} dari {plan?.found || clips.length} selesai</span>}</h4>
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
      {!clips[0].potential.channels && <p>Skor hanya menggunakan transkrip.</p>}
      <Channels channels={clips[0].potential.channels} />
      <div className="auto-grid">{clips.map(job => <ClipCard key={job.id} job={job} url={url} reload={reload} />)}</div>
    </>}
  </section>
}
