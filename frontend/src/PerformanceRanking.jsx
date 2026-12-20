import { useState } from 'react'
import axios from 'axios'
import './PerformanceRanking.css'

const platforms = { youtube: 'YouTube', facebook: 'Facebook', tiktok: 'TikTok' }
const metrics = { likes: 'Suka', comments: 'Komentar', shares: 'Dibagikan', retention: 'Rata-rata ditonton' }
const number = n => n.toLocaleString('id-ID', { maximumFractionDigits: 2 })
const change = n => (n > 0 ? '+' : '') + number(n)

export function PerformanceRanking({ base, query, report, setReport, disabled }) {
  const [platform, setPlatform] = useState('youtube')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function compare() {
    setError('')
    setBusy(true)
    try {
      const { data } = await axios.post(base + '/social/performance', { ...query, platform },
        { headers: { 'X-Clipforge': 'social' } })
      setReport(data)
    } catch (err) {
      const detail = err.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Perbandingan gagal. Periksa koneksi backend lokal.')
    } finally {
      setBusy(false)
    }
  }

  return <details className="perf-rank">
    <summary>Performa hook · {report && Object.keys(report.scores).length ?
      platforms[report.platform] : 'Urutan awal'}</summary>
    <p>Bandingkan pembuka lima detik pertama dengan kiriman publik dari akun terhubung.
      Urutan usulan dapat berubah hingga tiga posisi. Pilihan klip dan antrean tetap sama.</p>
    <div className="perf-actions">
      <select aria-label="Platform pembanding" value={platform} disabled={busy || disabled}
        onChange={e => { setPlatform(e.target.value); setReport(null); setError('') }}>
        {Object.entries(platforms).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
      </select>
      <button type="button" disabled={busy || disabled} onClick={compare}>
        {busy ? 'Membandingkan…' : 'Bandingkan & urutkan'}</button>
      {report && <button type="button" disabled={busy || disabled} onClick={() => setReport(null)}>Urutan awal</button>}
    </div>
    {error && <p role="alert">{error}</p>}
    {report && <p role="status">{!report.connected ? 'Hubungkan akun ' + platforms[report.platform] + ' di Media sosial.' :
      report.clips + ' klip dari ' + report.sources + ' sumber lain. ' + (Object.keys(report.scores).length
        ? Object.keys(report.scores).length + ' kandidat punya pembanding. Lihat rincian di setiap kandidat.'
        : 'Pembanding belum cukup. Urutan awal dipertahankan.')}</p>}
    <small>Minimal 100 tayangan per kiriman dan tiga sumber untuk masing-masing jenis pembuka dan kelompok pembanding.
      Durasi berselisih maksimal lima detik. Perbarui data di Media sosial → Statistik.
      Penyesuaian maksimal ±8 poin. Ini perkiraan dari riwayat akun.</small>
  </details>
}

export function PerformanceEvidence({ result }) {
  if (!result) return null
  return <details className="perf-detail">
    <summary>{result.hook} · {number(result.base)} → {number(result.score)}/100 ({change(result.delta)})</summary>
    <p>Median rasio per sumber untuk pembuka ini dibandingkan dengan pembuka lain.
      Umur dihitung sejak klip dikirim.</p>
    {Object.entries(result.evidence).map(([key, row]) =>
      <p key={key}><b>{metrics[key]} · {change(row.points)} poin</b><br />
        {number(row.same)}% vs {number(row.other)}% · {row.sources} vs {row.controls} sumber ·
        {' '}{row.age} hingga kurang dari {row.age * 2} hari</p>)}
    {!result.evidence.retention && <small>Retensi belum cukup untuk dibandingkan.</small>}
  </details>
}
