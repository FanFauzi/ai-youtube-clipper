import { useState } from 'react'
import axios from 'axios'
import './JobQueue.css'
import ClipQuality from './ClipQuality'
import PrepareUpload from './PrepareUpload'
import Refinement from './Refinement'
import { ImportProgress } from './VideoLink'
import { automaticSettings } from './videoLinkUtils'
import RetryRender from './RetryRender'

const titles = { import: 'Impor video', transcribe: 'Transkripsi', render: 'Render MP4', focus: 'Fokus streamer', select: 'Seleksi dan skor highlight' }
const states = { running: 'Berjalan', waiting: 'Menunggu', failed: 'Gagal', done: 'Selesai', paused: 'Dijeda', cancelled: 'Dibatalkan', cancelling: 'Membatalkan…' }

function finish(seconds) {
  if (!seconds) return 'Menghitung ulang…'
  const clock = new Date(Date.now() + seconds * 1000).toLocaleTimeString('id-ID', {
    hour: '2-digit', minute: '2-digit',
  })
  return seconds < 60 ? 'Kurang dari 1 menit' : `±${Math.ceil(seconds / 60)} mnt · selesai sekitar ${clock}`
}

export default function JobQueue({ url, data, reload, videos, automation }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  if (!data) return null
  const active = data.jobs.filter(job => ['running', 'waiting', 'cancelling'].includes(job.state))
  const recent = data.jobs.slice(active.length)
  const held = data.available_mb < data.reserve_mb && active.some(job => job.state === 'waiting')

  async function submit(task) {
    setError('')
    setBusy(true)
    try {
      await task()
    } catch (e) {
      const detail = e.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Antrean belum diperbarui. Coba lagi.')
    } finally {
      await reload()
      setBusy(false)
    }
  }

  function save(event) {
    event.preventDefault()
    const settings = new FormData(event.currentTarget)
    submit(() => axios.put(`${url}/limits`, {
      threads: Number(settings.get('threads')), reserve_mb: Number(settings.get('reserve_mb')),
    }))
  }

  function addVideos() {
    submit(async () => {
      const failed = []
      for (const video of videos) {
        try {
          const project = `${url.replace(/queue$/, 'projects')}/${video.id}`
          if (automation.enabled) {
            await axios.post(`${project}/auto-clips`, automaticSettings(automation))
          } else {
            await axios.post(`${project}/transcribe`)
          }
        } catch {
          failed.push(video.title)
        }
      }
      if (failed.length) setError(`Belum masuk antrean · ${failed.join(', ')}`)
    })
  }

  function row(job, index) {
    const waiting = job.state === 'waiting'
    const importing = job.kind === 'import' && job.state === 'running'
    return <li key={job.id} className={`work-row work-${job.state}`}>
      <span className="work-index">{waiting || job.state === 'running' ? index + 1 : `#${job.id}`}</span>
      <div className="work-name"><strong>{job.title}</strong>
        <span>{titles[job.kind]} {job.resolution && `${job.resolution}p `}{job.clip_id && `· ${job.export_clip_id || job.clip_id}`} · {states[job.state]} {job.threads && `· ${job.threads} thread`}</span>
        {job.automatic && <span>Klip otomatis · {job.found ?? job.automatic.count} klip · {job.automatic.layout === 'gaming' ? 'Gaming' : 'Vertikal'}</span>}
        {job.potential && <span>Klip {job.rank} · Potensi viral {job.potential.score}/100</span>}
        {job.economy && <span>Mode hemat · 1 thread render</span>}
        {job.custom_template && <span>Template khusus</span>}
        {importing && <ImportProgress progress={job.progress} />}
        <ClipQuality job={job} />
        <Refinement job={job} url={url} />
        {job.error && <span className="work-error">{job.error}</span>}
      </div>
      {!importing && (waiting || job.state === 'running') && <span className="work-eta">
        {waiting && held ? 'Menunggu RAM' : finish(job.eta_seconds)}
      </span>}
      {(waiting || importing) && <button disabled={busy} onClick={() => submit(() => axios.delete(`${url}/${job.id}`))}
        aria-label={importing ? `Batalkan impor ${job.title}` : `Keluarkan ${job.title} dari antrean`}>{importing ? 'Batalkan impor' : 'Keluarkan'}</button>}
      {job.download && <a href={`${url}/${job.id}/video`}>↓ Unduh MP4</a>}
      {job.download && job.has_subtitles && <a href={`${url}/${job.id}/subtitles.srt`}>↓ SRT</a>}
      {job.download && <PrepareUpload job={job} url={url} />}
      {job.kind === 'render' && job.state === 'failed' && <RetryRender job={job} url={url} reload={reload} />}
    </li>
  }

  return <section className="work-queue" aria-label="Antrean pekerjaan">
    <div className="work-heading">
      <div><h2>Antrean pekerjaan <span>{active.length}</span></h2>
        <p>{data.threads} thread · RAM backend {data.process_mb.toLocaleString('id-ID')} MiB · Tersedia {data.available_mb.toLocaleString('id-ID')} MiB</p>
      </div>
      {videos.length > 1 && <button disabled={busy} onClick={addVideos}>
        Antrekan {videos.length} video baru · {automation.enabled ? 'Klip otomatis' : 'Adaptif'}
      </button>}
    </div>
    {held && <p role="status">Pekerjaan berikutnya dimulai saat RAM tersedia mencapai {data.reserve_mb} MiB.</p>}
    {!!active.length && <ol>{active.map(row)}</ol>}
    {error && <p className="work-error" role="alert">{error}</p>}
    <details>
      <summary>Pengaturan CPU dan RAM</summary>
      <form key={`${data.threads}-${data.reserve_mb}`} onSubmit={save}>
        <label>Thread CPU per tahap
          <select name="threads" defaultValue={data.threads}>
            {[1, 2, 3, 4].map(n => <option key={n}>{n}</option>)}
          </select>
        </label>
        <label>RAM tersedia sebelum mulai (MiB)
          <input name="reserve_mb" type="number" min="256" max="16384" required defaultValue={data.reserve_mb} />
        </label>
        <button disabled={busy}>Simpan</button>
      </form>
      <p>Antrean memproses satu pekerjaan sekaligus dan memeriksa RAM setiap lima detik saat menunggu.
        Mode hemat memakai satu thread render. Batas di atas berlaku untuk tahap lainnya.</p>
    </details>
    {!!recent.length && <details className="work-history">
      <summary>Riwayat dan hasil MP4 ({recent.length})</summary>
      <ul>{recent.map(row)}</ul>
    </details>}
  </section>
}
