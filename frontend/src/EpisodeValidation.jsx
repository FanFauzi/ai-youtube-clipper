import { useState } from 'react'
import { episodeKey, evaluatePreferences, readReview } from './episodeEvaluation'
import { loadArchive, removeReview } from './reviewArchive'
import { readHistory } from './momentRatings'
import { download } from './uploadPackage'

const percent = value => value === null ? '—' : (value * 100).toFixed(1).replace('.', ',') + '%'

function Comparison({ title, result }) {
  const { training, pairs, tested, original, personal } = result
  return <div>
    <b>{title} · {training} episode latihan · {pairs} pasangan</b>
    {!result.eligible && <p>Perlu laporan baru dengan minimal dua kandidat untuk membandingkan urutan.</p>}
    {!result.active && <p>Belum cukup perbedaan pada klip Cocok dan Kurang cocok dari episode latihan lain.</p>}
    {tested > 0 && <>
      <table>
        <thead><tr><th>Hasil di {tested} episode</th><th>Awal</th><th>Pribadi</th></tr></thead>
        <tbody>
          <tr><th scope="row">Pembuka #1 menarik</th><td>{original.intro}/{tested}</td><td>{personal.intro}/{tested}</td></tr>
          <tr><th scope="row">Klip #1 layak</th><td>{original.first}/{tested}</td><td>{personal.first}/{tested}</td></tr>
          <tr><th scope="row">Ada klip layak di 3 teratas</th><td>{original.topThree}/{tested}</td><td>{personal.topThree}/{tested}</td></tr>
          <tr><th scope="row">Urutan tepat</th><td>{percent(original.order)}</td><td>{percent(personal.order)}</td></tr>
        </tbody>
      </table>
      <p>Urutan berubah di {result.changed} episode. Kelayakan posisi pertama membaik di {result.wins} episode
        dan menurun di {result.losses} episode.</p>
    </>}
  </div>
}

function Result({ group }) {
  const { cohort, episodes, conflicts, paired, general, humor, delta } = group
  return <section className="hook-review">
    <strong>{cohort}</strong>
    {conflicts > 0 && <p className="quick-warning">{conflicts} episode dengan laporan berbeda dikeluarkan.
      Pilih satu uji yang ditetapkan sebelumnya per episode.</p>}
    {episodes > 0 && <>
      <p>{episodes} episode unik · {group.unique} rentang dinilai · {paired} episode menyediakan kedua fokus</p>
      <table>
        <thead><tr><th>Ukuran</th><th>Umum</th><th>Humor</th></tr></thead>
        <tbody>
          <tr><th scope="row">Episode dengan kandidat</th><td>{general.covered}</td><td>{humor.covered}</td></tr>
          {Object.entries({ intro: 'Pembuka menarik', context: 'Konteks jelas', payoff: 'Punchline sesuai', ending: 'Penutup tuntas' })
            .map(([key, label]) => <tr key={key}><th scope="row">{label}</th>{[general, humor].map((mode, i) =>
              <td key={i}>{mode.available ? mode.counts[key] + '/' + mode.available : '—'}</td>)}</tr>)}
          <tr><th scope="row">Klip layak</th>{[general, humor].map((mode, i) =>
            <td key={i}>{mode.available ? mode.passed + '/' + mode.available : '—'}</td>)}</tr>
          <tr><th scope="row">Episode dengan klip layak di 3 teratas</th>{[general, humor].map((mode, i) =>
            <td key={i}>{mode.covered ? mode.topThree + '/' + mode.covered : '—'}</td>)}</tr>
          <tr><th scope="row">Baru layak di #4 atau #5</th><td>{general.missed}</td><td>{humor.missed}</td></tr>
          <tr><th scope="row">Tanpa klip layak</th><td>{general.noMatch}</td><td>{humor.noMatch}</td></tr>
          <tr><th scope="row">Urutan tepat</th>{[general, humor].map((mode, i) =>
            <td key={i}>{percent(mode.order)} ({mode.informative} ep.)</td>)}</tr>
        </tbody>
      </table>
      {paired ? <p>Pada episode dengan kedua fokus, proporsi layak lebih tinggi untuk Humor di {group.humorWins} episode,
        untuk Umum di {group.generalWins} episode, dan seri di {group.ties} episode.
        Selisih rata-rata Humor dikurangi Umum sebesar {(delta * 100).toFixed(1).replace('.', ',')} poin persentase.</p>
        : <p>Belum ada episode dengan kedua fokus untuk dibandingkan.</p>}
      {group.comparison && <details>
        <summary>Bandingkan dengan urutan pribadi</summary>
        <p>Hanya laporan baru dengan ciri klip dapat diuji. Semua episode dalam berkas uji dikeluarkan dari latihan.</p>
        <Comparison title="Umum" result={group.comparison.general} />
        <Comparison title="Humor" result={group.comparison.humor} />
      </details>}
    </>}
  </section>
}

export default function EpisodeValidation() {
  const [archive, setArchive] = useState(loadArchive)
  const [files, setFiles] = useState([])
  const [groups, setGroups] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  function remove(id) {
    if (!window.confirm('Hapus laporan ini dari peramban? Penilaian latihan tetap tersimpan.')) return
    try {
      removeReview(id)
      setArchive(loadArchive())
      setGroups(null)
      setError('')
    } catch {
      setError('Gagal menghapus laporan dari peramban.')
    }
  }

  async function load(input) {
    const selected = Array.from(input.files)
    input.value = ''
    setError('')
    setGroups(null)
    setFiles([])
    if (selected.length > 50) return setError('Pilih maksimal 50 laporan sekaligus.')
    setBusy(true)
    const items = await Promise.all(selected.map(async file => {
      try {
        if (file.size > 65536) throw Error('Laporan melebihi 64 KB.')
        return { name: file.name, report: readReview(JSON.parse(await file.text())) }
      } catch (e) {
        return { name: file.name, error: e instanceof SyntaxError ? 'JSON tidak valid.' : e.message }
      }
    }))
    setFiles(items)
    setBusy(false)
  }

  async function evaluate(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    setBusy(true)
    setError('')
    try {
      const selected = archive.entries.filter(item => item.review && fields.has(item.id)).map(item => item.review)
      for (const [i, file] of files.entries()) {
        if (file.report?.episode) selected.push(file.report)
        if (file.report?.legacy && fields.has('new-' + i)) {
          const key = await episodeKey(fields.get('video-' + i).trim())
          selected.push({ ...file.report, episode: key })
        }
      }
      if (!selected.length) throw Error('Belum ada laporan episode independen yang dikonfirmasi.')
      setGroups(await evaluatePreferences(selected, readHistory()))
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  return <section className="quick-panel episode-validation">
    <h2>Validasi pembuka lintas episode</h2>
    <p>Pilih hasil tersimpan atau laporan JSON dari uji tanpa skor. Gunakan episode yang belum dipakai untuk pengembangan.
      Hindari unggahan ulang dari rekaman yang sama. Berkas dibaca di peramban ini.</p>
    <p>Untuk menguji urutan pribadi, beri nilai Cocok dan Kurang cocok di pencarian biasa pada episode latihan.
      Gunakan setelan yang sama saat menilai episode lain tanpa melihat skor.</p>
    {archive.error && <p className="quick-warning">{archive.error}</p>}
    <label>Tambahkan laporan JSON dari perangkat
      <input type="file" multiple accept=".json,application/json" disabled={busy} onChange={e => load(e.target)} />
    </label>
    {(archive.entries.length > 0 || files.length > 0) && <form onSubmit={evaluate} onChange={() => { setGroups(null); setError('') }}>
      {archive.entries.length > 0 && <details className="review-archive">
        <summary>Arsip peramban · {archive.entries.length} laporan</summary>
        <p>Laporan yang dicentang ikut dihitung. Kode pendek menandai episode yang sama.</p>
        {archive.entries.map(({ id, review, data, date }) => <div className="quick-actions" key={id}>
          {review ? <label className="quick-check">
            <input type="checkbox" name={id} defaultChecked disabled={busy} />
            <span>{new Date(date).toLocaleDateString('id-ID')} · {review.episode.slice(0, 8)}
              <br />{review.cohort} · {review.unique} klip</span>
          </label> : <span>Laporan rusak, tidak dihitung.</span>}
          {review && <button type="button" onClick={() => download(new Blob([JSON.stringify(data, null, 2)],
            { type: 'application/json' }), 'uji-pembuka-' + review.episode.slice(0, 8) + '.json')}>Unduh JSON</button>}
          <button type="button" disabled={busy} onClick={() => remove(id)}>Hapus</button>
        </div>)}
      </details>}
      {files.map(({ name, report, error }, i) => <div key={i}>
        <b>{name}</b> · {error || (report.episode ? 'Independen' : report.legacy ? 'Laporan lama' : 'Di luar uji independen')}
        {report?.legacy && <div className="quick-actions">
          <label>ID video YouTube<input disabled={busy} name={'video-' + i} maxLength={11} placeholder="11 karakter" /></label>
          <label className="quick-check"><input type="checkbox" name={'new-' + i} disabled={busy} />
            Saya menilai episode ini secara independen sebelum dipakai untuk pengembangan</label>
        </div>}
      </div>)}
      <div className="quick-actions">
        <button type="submit" disabled={busy}>Hitung hasil validasi</button>
        {files.length > 0 && <button type="button" disabled={busy} onClick={() => { setGroups(null); setFiles([]); setError('') }}>
          Lepas berkas impor
        </button>}
      </div>
    </form>}
    {error && <p role="alert" className="quick-warning">{error}</p>}
    {groups && <div aria-live="polite">
      <p>Satu suara per episode untuk tiap setelan. Laporan duplikat dihitung sekali.
        Urutan tepat mengukur seberapa sering klip layak berada di atas klip yang gagal pada daftar yang sama.
        Tanda — berarti tidak ada pasangan yang bisa dinilai.</p>
      {groups.map(group => <Result key={group.cohort} group={group} />)}
      <div className="quick-actions">
        <button type="button" onClick={() => download(new Blob([JSON.stringify(groups, null, 2)],
          { type: 'application/json' }), 'validasi-episode.json')}>Unduh rekap JSON</button>
        <small>Peringkat aplikasi tetap. Hasil ini tidak mengukur retensi penonton.</small>
      </div>
    </div>}
  </section>
}
