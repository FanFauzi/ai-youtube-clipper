import { useState } from 'react'
import './AutoClips.css'

const cameraNames = {
  face: 'Wajah', activity: 'Gerakan', center: 'Tengah', corner: 'Sudut kiri atas',
}

function timestamp(value) {
  const seconds = Math.floor(value)
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}

export function AutoSettings({ config, onChange }) {
  function update(values) {
    onChange({ ...config, ...values })
  }
  return <section className="auto-settings" aria-label="Pengaturan klip otomatis">
    <div>
      <h2>Klip otomatis</h2>
      <label className="auto-switch">
        <input type="checkbox" checked={config.enabled} onChange={e => update({ enabled: e.target.checked })} />
        Proses otomatis setelah upload
      </label>
      <p>Transkripsi adaptif, pilihan highlight, smart crop 9:16 dan subtitle tertanam.
        Hasil tersedia di proyek untuk ditinjau sebelum dipublikasikan.</p>
    </div>
    <label>Maksimal
      <select value={config.count} onChange={e => update({ count: Number(e.target.value) })}>
        {[1, 2, 3, 4, 5].map(n => <option value={n} key={n}>{n} klip</option>)}
      </select>
    </label>
    <label>Tata letak
      <select value={config.layout} onChange={e => update({ layout: e.target.value })}>
        <option value="portrait">Vertikal</option>
        <option value="gaming">Gaming</option>
      </select>
    </label>
  </section>
}

function ClipCard({ job, url }) {
  const [show, setShow] = useState(false)
  const src = `${url}/${job.id}`
  return <article className="auto-clip">
    <div className="auto-clip-top">
      <strong>Klip {job.rank}</strong>
      <span>{timestamp(job.start)} – {timestamp(job.end)}</span>
      <span>{Math.round(job.end - job.start)} dtk</span>
    </div>
    <details>
      <summary>Potensi viral <strong>{job.potential.score}/100</strong></summary>
      <dl>{Object.entries(job.potential.factors).map(([label, value]) =>
        <div key={label}><dt>{label}</dt><dd>+{value}</dd></div>)}</dl>
    </details>
    {job.download ? <>
      <p>Fokus · {cameraNames[job.camera] || 'Otomatis'}</p>
      {job.camera === 'corner' && <p>Wajah belum terdeteksi. Periksa posisi kamera.</p>}
      {show && <video playsInline controls autoPlay src={`${src}/video`} aria-label={`Pratinjau klip ${job.rank}`} />}
      <div className="auto-actions">
        <button onClick={() => setShow(!show)}>{show ? 'Tutup' : 'Putar'}</button>
        <a href={`${src}/video`}>↓ MP4</a>
        <a href={`${src}/subtitles.srt`}>↓ SRT</a>
      </div>
    </> : <p>{job.error || ({ running: 'Merender…', waiting: 'Menunggu render', cancelled: 'Dibatalkan' })[job.state]}</p>}
  </article>
}

export function ClipResults({ jobs, url }) {
  const selection = jobs.filter(job => job.kind === 'select' && job.automatic)
    .sort((a, b) => b.id - a.id)[0]
  const renders = jobs.filter(job => job.batch && job.potential)
  const batch = Math.max(selection?.id || 0, ...renders.map(job => job.batch))
  if (!batch) return null
  const clips = renders.filter(job => job.batch === batch).sort((a, b) => a.rank - b.rank)
  const plan = selection?.id === batch ? selection : null
  if (!clips.length && !plan) return null
  return <section className="auto-results" aria-label="Hasil klip otomatis">
    <h4>Klip otomatis {clips.length > 0 && <span>· {clips.filter(job => job.download).length} dari {plan?.found || clips.length} siap</span>}</h4>
    {plan?.state === 'waiting' && <p>Menunggu pemilihan highlight…</p>}
    {plan?.state === 'running' && <p>Menilai percakapan dan memilih highlight…</p>}
    {plan?.state === 'failed' && <p role="alert">{plan.error}</p>}
    {plan?.state === 'cancelled' && <p>Pemilihan dibatalkan. Hasil sebelumnya tersedia di riwayat.</p>}
    {plan?.found === 0 && <p>Belum ada percakapan utuh berdurasi 20–60 detik yang memenuhi kriteria. Tinjau transkrip atau pilih video lain.</p>}
    {plan?.found > 0 && plan.found < plan.automatic.count &&
      <p>Ditemukan {plan.found} momen berbeda yang memenuhi kriteria dari target {plan.automatic.count} klip.</p>}
    {!!clips.length && <>
      <p>Skor berdasarkan isi dan tempo percakapan. Angka ini bukan persentase peluang viral.</p>
      <div className="auto-grid">{clips.map(job => <ClipCard key={job.id} job={job} url={url} />)}</div>
    </>}
  </section>
}
