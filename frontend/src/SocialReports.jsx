import { useState } from 'react'
import axios from 'axios'
import './SocialReports.css'

const platforms = { youtube: 'YouTube', facebook: 'Facebook', tiktok: 'TikTok' }
const metrics = { views: 'Tayangan', likes: 'Suka', comments: 'Komentar', shares: 'Dibagikan' }
const format = n => Number.isFinite(n) ? n.toLocaleString('id-ID') : '—'
const stamp = date => date.toLocaleDateString('sv-SE')
const day = seconds => new Date(seconds * 1000)
const when = post => post.due || post.updated
const today = () => new Date()
const timeText = date => date.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' })

export function Calendar({ posts, labels, onDate, onPost }) {
  const [date, setDate] = useState(today)
  const [platform, setPlatform] = useState('')
  const year = date.getFullYear()
  const month = date.getMonth()
  const offset = (new Date(year, month, 1).getDay() + 6) % 7
  const count = new Date(year, month + 1, 0).getDate()
  const items = posts.filter(p => !platform || p.content.targets.includes(platform))
  const byDate = {}
  for (const post of items) {
    const key = stamp(day(when(post)))
    byDate[key] ||= []
    byDate[key].push(post)
  }
  const selected = byDate[stamp(date)] || []
  const isToday = stamp(date) === stamp(today())
  return <section className="sm-panel sm-calendar">
    <div className="sm-row"><h2>Kalender konten</h2>
      <PlatformFilter value={platform} change={setPlatform} />
    </div>
    <div className="sm-calendar-tools sm-row">
      <strong>{date.toLocaleDateString('id-ID', { month: 'long', year: 'numeric' })}</strong>
      <div className="sm-row">
        <button aria-label="Bulan sebelumnya" onClick={() => setDate(new Date(year, month - 1, 1))}>‹</button>
        <button onClick={() => setDate(today())}>Hari ini</button>
        <button aria-label="Bulan berikutnya" onClick={() => setDate(new Date(year, month + 1, 1))}>›</button>
      </div>
    </div>
    <div className="sm-week">
      {['Sen', 'Sel', 'Rab', 'Kam', 'Jum', 'Sab', 'Min'].map(d => <span key={d}>{d}</span>)}
      {Array.from({ length: Math.ceil((count + offset) / 7) * 7 }, (_, index) => {
        const n = index + 1 - offset
        if (n < 1 || n > count) return <div key={n} />
        const current = new Date(year, month, n)
        const entries = byDate[stamp(current)] || []
        return <button key={n} aria-pressed={n === date.getDate()} onClick={() => setDate(current)}
          aria-label={stamp(current) + ' · ' + entries.length + ' postingan'}
          className={stamp(today()) === stamp(current) ? 'sm-today' : ''}>
          <span>{n}{entries.length > 0 && <b>{entries.length}</b>}</span>
          {entries.slice(0, 2).map(p => <small key={p.id} className={p.state}>{p.content.title || p.source}</small>)}
        </button>
      })}
    </div>
    <p>Waktu lokal · Draf mengikuti tanggal rencana atau edit terakhir. Hanya status Terjadwal yang akan dikirim otomatis.</p>
    <div className="sm-row sm-day">
      <strong>{date.toLocaleDateString('id-ID', { dateStyle: 'full' })}</strong>
      {(isToday || date > today()) && <button className="sm-primary" onClick={() => onDate(stamp(date))}>+ Postingan baru</button>}
    </div>
    {!selected.length && <p>Belum ada postingan untuk tanggal ini.</p>}
    {selected.sort((a, b) => when(a) - when(b)).map(p => <button key={p.id} className="sm-event" onClick={() => onPost(p)}>
      <span>{timeText(day(when(p)))}</span>
      <span>{p.content.title || p.source}<small>{p.content.targets.map(k => platforms[k]).join(' · ')}</small></span>
      <span>{labels[p.state]} ↗</span>
    </button>)}
  </section>
}

function PlatformFilter({ value, change }) {
  return <select aria-label="Filter platform" value={value} onChange={e => change(e.target.value)}>
    <option value="">Semua platform</option>
    {Object.entries(platforms).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
  </select>
}

function HookStats({ post, platform, item, base, busy, run }) {
  const history = item.observations || {}
  const ages = Object.keys(history).sort((a, b) => Number(b) - Number(a))
  const [age, setAge] = useState(ages[0])
  const snapshot = history[age]
  const [percent, setPercent] = useState(snapshot?.retention ?? '')
  if (!item.profile) return <small>Belum ada pembuka dari hasil render.</small>
  if (item.profile.version === 1) return <small>Profil lama. Perbarui statistik dengan MP4 dan SRT asli tersedia.</small>
  if (!snapshot || !['published', 'posted'].includes(item.state) ||
      (platform === 'tiktok' && item.video_ids?.length !== 1)) {
    return <small>{item.profile.hook} · Belum memenuhi syarat perbandingan.</small>
  }
  function save(value) {
    run(() => axios.put(base + '/posts/' + post.id + '/retention',
      { revision: post.revision, platform, age, percent: value }, { headers: { 'X-Clipforge': 'social' } }),
    value === null ? 'Retensi dihapus.' : 'Retensi disimpan. Bandingkan kembali kandidat untuk memperbarui skor.')
  }
  return <details className="sm-retention">
    <summary>{item.profile.hook} · {snapshot.retention == null ? 'Isi retensi' : format(snapshot.retention) + '% ditonton'}</summary>
    {ages.length > 1 && <select aria-label="Umur kiriman" value={age} onChange={e => {
      setAge(e.target.value)
      setPercent(history[e.target.value].retention ?? '')
    }}>{ages.map(a => <option key={a} value={a}>{a}–&lt;{2 * a} hari</option>)}</select>}
    <small>Rata-rata persentase video yang ditonton dari dasbor {platforms[platform]}.
      Gunakan data per {day(snapshot.at).toLocaleString('id-ID')} saat umur kiriman {age} hingga kurang dari {2 * age} hari.</small>
    {snapshot.retention_at && <small>Data manual per {day(snapshot.retention_at).toLocaleString('id-ID')}</small>}
    <form onSubmit={e => { e.preventDefault(); save(Number(percent)) }}>
      <input aria-label="Rata-rata ditonton (%)" type="number" min="0" max="1000" step=".01"
        required value={percent} placeholder="%" onChange={e => setPercent(e.target.value)} />
      <button disabled={busy || percent === ''}>Simpan</button>
      {snapshot.retention != null && <button type="button" disabled={busy} onClick={() => save(null)}>Hapus</button>}
    </form>
  </details>
}

function HookValidation({ base, platform, busy }) {
  const [report, setReport] = useState(null)
  const [loading, setLoading] = useState(false)
  async function validate() {
    setLoading(true)
    try {
      const { data } = await axios.get(base + '/validation', { params: { platform } })
      setReport(data)
    } catch {
      setReport({ error: true })
    } finally {
      setLoading(false)
    }
  }
  if (!platform) return <p>Pilih satu platform untuk menguji skor hook dengan riwayat publikasi.</p>
  const names = { ...metrics, retention: 'Retensi' }
  return <div className="sm-validation">
    <button disabled={busy || loading} onClick={validate}>{loading ? 'Menghitung…' : 'Uji skor hook'}</button>
    <div role="status">
      {report && (report.error ? <p>Gagal membaca riwayat lokal. Coba lagi.</p> :
        !report.connected ? <p>Hubungkan akun {platforms[platform]} terlebih dahulu.</p> : <>
          <p><strong>{platforms[platform]} · Semua tanggal · Akun aktif</strong></p>
          <p>{report.published} kiriman publik dari render Clipforge · {report.sources} video sumber teridentifikasi
            {' · '}{report.eligible} klip dengan metrik yang memenuhi syarat · {report.retention} dengan retensi</p>
          <p>{Object.entries(report.hooks).map(([hook, n]) => hook + ' ' + n).join(' · ') ||
            'Belum ada pembuka teridentifikasi. Perbarui statistik jika berkas ekspor tersedia.'}</p>
          <p>Pada pengukuran terakhir, {report.early} kiriman berusia kurang dari 24 jam dan {report.low_views} di bawah {report.min_views} tayangan. Keduanya dapat mencakup kiriman yang sama.</p>
          {report.next_check && <p>Perbarui statistik mulai {day(report.next_check).toLocaleString('id-ID')} untuk memeriksa kiriman yang mencapai usia 24 jam.</p>}
          {report.signal_sources && <p>Sumber dengan metrik yang memenuhi syarat · {Object.entries(report.signal_sources)
            .map(([key, count]) => names[key] + ' ' + count).join(' · ')}</p>}
          {!report.test.episodes ? <p>Belum cukup data untuk mengukur akurasi. Perlu dua klip berbeda hook dari
            satu video baru dan riwayat sebelumnya dari minimal {report.min_sources} sumber untuk tiap kelompok pembanding.</p> : <>
            <p>Ketepatan memilih klip dengan performa lebih tinggi pada {report.test.episodes} video uji.
              Skor seri mendapat setengah poin. Hasil ini mengukur kecocokan historis.</p>
            {Object.entries(report.test.signals).filter(([, s]) => s.pairs).map(([key, s]) =>
              <p key={key}>{names[key]} · {s.pairs} pasang · Awal {format(100 * s.base / s.pairs)}%
                {' · '}Disesuaikan {format(100 * s.adjusted / s.pairs)}%</p>)}
          </>}
        </>)}
    </div>
  </div>
}

export function Insights({ posts, base, labels, busy, run }) {
  const [platform, setPlatform] = useState('')
  const [period, setPeriod] = useState('0')
  const [metric, setMetric] = useState('views')
  const [progress, setProgress] = useState('')
  const cutoff = today()
  cutoff.setHours(0, 0, 0, 0)
  cutoff.setDate(cutoff.getDate() - Number(period) + 1)
  const rows = posts.filter(p => p.state === 'finished').flatMap(post =>
    Object.entries(post.deliveries).map(([key, item]) => ({ post, key, item, time: day(item.sent_at || when(post)) }))
  ).filter(r => r.item.remote && (!platform || r.key === platform) && (period === '0' || r.time >= cutoff))
  const totals = {}
  for (const key of Object.keys(metrics)) {
    const values = rows.map(r => r.item.metrics?.[key]).filter(Number.isFinite)
    totals[key] = { value: values.length ? values.reduce((a, b) => a + b, 0) : null, count: values.length }
  }
  const max = Math.max(1, ...rows.map(r => r.item.metrics?.[metric] || 0))
  async function sync() {
    const ids = [...new Set(rows.map(r => r.post.id))]
    let failed = 0
    try {
      for (const [i, id] of ids.entries()) {
        setProgress((i + 1) + ' / ' + ids.length)
        try {
          await axios.post(base + '/posts/' + id + '/insights', {}, {
            params: { platform: platform || undefined }, headers: { 'X-Clipforge': 'social' },
          })
        } catch { failed++ }
      }
    } finally {
      setProgress('')
    }
    if (failed) throw new Error('sync')
  }
  return <section className="sm-panel sm-insights">
    <div className="sm-row"><h2>Performa postingan</h2>
      <button className="sm-primary" disabled={busy || !rows.length}
        onClick={() => run(sync, 'Sinkronisasi selesai. Periksa ketersediaan data setiap tujuan.')}>
        {progress || 'Perbarui statistik'}
      </button>
    </div>
    <div className="sm-row sm-filters">
      <PlatformFilter value={platform} change={setPlatform} />
      <select aria-label="Periode kirim" value={period} onChange={e => setPeriod(e.target.value)}>
        <option value="0">Semua tanggal kirim</option><option value="7">7 hari terakhir</option>
        <option value="30">30 hari terakhir</option><option value="90">90 hari terakhir</option>
      </select>
    </div>
    <div className="sm-totals">
      {Object.entries(metrics).map(([key, name]) => <button key={key} aria-pressed={metric === key} onClick={() => setMetric(key)}>
        {name}<strong>{format(totals[key].value)}</strong>
        <small>{totals[key].count} dari {rows.length} kiriman</small>
      </button>)}
    </div>
    <p>Angka kumulatif untuk kiriman pada periode terpilih. Definisi tayangan berbeda tiap platform. Tanda — berarti data belum tersedia.</p>
    <HookValidation key={platform + posts.map(p => p.id + '-' + p.revision).join(',')}
      base={base} platform={platform} busy={busy} />
    <details className="sm-retention">
      <summary>Performa hook dan retensi</summary>
      <p>Perbarui statistik klip publik yang dikirim dari hasil render Clipforge. Sistem membandingkan rasio suka,
        komentar dan bagikan per tayangan. Isi rata-rata persentase ditonton secara manual jika tersedia.
        Kosongkan jika tidak diketahui. Nilai di atas 100% dihitung sebagai 100% untuk skor.</p>
      <p>Gunakan satu video publik per tujuan, minimal 100 tayangan dan usia kiriman 1 hingga kurang dari 64 hari.
        Bandingkan kandidat di Cari momen cepat atau Cari highlight. Menghapus postingan lokal juga menghapus
        riwayatnya dari pembanding.</p>
    </details>
    {!rows.length ? <p className="sm-empty">Belum ada kiriman dengan ID platform pada periode ini.</p> :
      <div className="sm-table"><table>
        <thead><tr><th>Kiriman</th>{Object.values(metrics).map(name => <th key={name}>{name}</th>)}</tr></thead>
        <tbody>{rows.sort((a, b) => (b.item.metrics?.[metric] ?? -1) - (a.item.metrics?.[metric] ?? -1)).map(({ post, key, item, time }) =>
          <tr key={post.id + key}><td><strong>{post.content.title}</strong>
            <small>{platforms[key]} · {labels[item.state]} · {time.toLocaleDateString('id-ID')}</small>
            {item.measured_at && <small>Diukur {day(item.measured_at).toLocaleString('id-ID')}</small>}
            {item.stats_error && <small className="sm-warn">{item.stats_error}</small>}
            <HookStats key={post.revision} post={post} platform={key} item={item} base={base} busy={busy} run={run} />
            <div className="sm-bar"><div style={{ width: ((item.metrics?.[metric] || 0) / max * 100) + '%' }} /></div>
          </td>
          {Object.keys(metrics).map(k => <td key={k} className={metric === k ? 'sm-highlight' : ''}>{format(item.metrics?.[k])}</td>)}
        </tr>)}</tbody>
      </table></div>}
  </section>
}
