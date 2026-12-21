import { useState } from 'react'
import { complete, questions, summarizeReview } from './reviewSamples'
import { download } from './uploadPackage'
import { saveReview } from './reviewArchive'
import ClipPreview from './ClipPreview'

export function HookReview({ review, url, local, onFinish }) {
  const [answers, setAnswers] = useState({})
  const [index, setIndex] = useState(0)
  const [playing, setPlaying] = useState(false)
  const { samples } = review
  const clip = samples[index]
  const answer = answers[clip.id] || {}
  const last = index === samples.length - 1
  function move(next) {
    setIndex(next)
    setPlaying(false)
  }
  return <section className="quick-results hook-review" aria-label="Uji pembuka tanpa skor">
    <div className="quick-actions">
      <strong aria-live="polite">Cuplikan {index + 1} dari {samples.length}</strong>
      <button type="button" onClick={() => {
        if (!Object.keys(answers).length || window.confirm('Keluar tanpa menyimpan penilaian ini?')) onFinish(null)
      }}>Lewati uji</button>
    </div>
    <p>Urutan diacak. Nilai setiap rentang sekali. Takarir di tepi klip bisa memuat kata di luar potongan.</p>
    <div key={clip.id} className="review-dialogue">
      <small>5 detik pertama</small>
      <div>{clip.intro || 'Tanpa takarir pembuka'}</div>
      <details><summary>Baca seluruh dialog</summary><p>{clip.text}</p></details>
      <small>5 detik terakhir</small>
      <div>{clip.closing || 'Tanpa takarir yang selesai di penutup'}</div>
      <div className="quick-actions">
        {local && <button type="button" onClick={() => setPlaying(!playing)}>
          {playing ? 'Tutup video' : 'Putar klip lokal'}</button>}
        <a href={url + '&t=' + Math.floor(clip.start)} target="_blank" rel="noreferrer">Cek di YouTube ↗</a>
        <small>{Number((clip.end - clip.start).toFixed(3))} dtk</small>
      </div>
      {playing && <ClipPreview clip={clip} src={local} full />}
    </div>
    {Object.entries(questions).map(([key, label]) =>
      <div key={key} role="group" aria-label={label} className="quick-actions review-question">
        <span>{label}</span>
        {[true, false].map(value => <button type="button" key={String(value)}
          aria-pressed={answer[key] === value}
          onClick={() => setAnswers({ ...answers, [clip.id]: { ...answer, [key]: value } })}>
          {value ? 'Ya' : 'Tidak'}
        </button>)}
      </div>)}
    <div className="quick-actions">
      <button type="button" disabled={!index} onClick={() => move(index - 1)}>Kembali</button>
      <button type="button" disabled={!complete(answer)}
        onClick={() => last ? onFinish(summarizeReview(review, answers)) : move(index + 1)}>
        {last ? 'Lihat perbandingan' : 'Berikutnya'}
      </button>
    </div>
  </section>
}

export function ReviewResults({ report }) {
  const [message, setMessage] = useState('')
  const { general, humor } = report.results
  function save() {
    try {
      setMessage(saveReview(report))
    } catch (error) {
      setMessage(error.message)
    }
  }
  const metrics = { intro: 'Pembuka', context: 'Konteks', payoff: 'Punchline', ending: 'Penutup', passed: 'Layak' }
  return <section className="hook-review" aria-label="Hasil uji pembuka">
    <strong>Hasil uji pembuka · {report.reviewed} rentang unik</strong>
    <p>{report.episode?.independent
      ? 'Uji independen. Simpan di peramban ini untuk membandingkan beberapa episode di menu Uji pembuka.'
      : 'Uji biasa. Laporan ini tidak masuk validasi lintas episode.'}</p>
    <table>
      <thead><tr><th>Kriteria</th><th>Umum</th><th>Humor</th></tr></thead>
      <tbody>{Object.entries(metrics).map(([key, label]) => <tr key={key}>
        <th scope="row">{label}</th>
        {[general, humor].map((group, i) => <td key={i}>{group.available
          ? (key === 'passed' ? group.passed : group.counts[key]) + '/' + group.available : '—'}</td>)}
      </tr>)}</tbody>
    </table>
    <p>Layak jika keempat jawaban “Ya”. Tiap kolom mencakup maksimal lima kandidat sebelum penyesuaian pribadi.
      Tanda — berarti tidak ada kandidat. Hasil ini hanya mencerminkan penilaian Anda.</p>
    <details><summary>Lihat rentang yang layak</summary>
      {[general, humor].map((group, i) => <p key={i}>{i ? 'Humor' : 'Umum'} · {group.rows
        .filter(row => row.passed).map(row => '#' + row.rank + ' (' + row.interval_ms.split('-')
          .map(ms => Number(ms) / 1000).join('–') + ' dtk)').join(', ') || 'Belum ada'}</p>)}
    </details>
    <div className="quick-actions">
      {report.episode?.independent && <button type="button" onClick={save}>Simpan di Uji pembuka</button>}
      <button type="button" onClick={() => download(new Blob([JSON.stringify(report, null, 2)],
        { type: 'application/json' }), 'uji-pembuka.json')}>Unduh hasil JSON</button>
      <small>Tanpa tautan, kata kunci, atau transkrip. Unduh JSON untuk cadangan.</small>
      {message && <small role="status">{message} <a href="#review">Buka Uji pembuka</a></small>}
    </div>
  </section>
}
