import './Refinement.css'

const labels = {
  story: 'Cerita', opening: 'Pembukaan', captions: 'Subtitle', face: 'Wajah', audio: 'Audio',
}
const verdicts = {
  ready: 'Siap publikasi', review: 'Perlu ditinjau', fix: 'Perlu perbaikan', incomplete: 'Belum lengkap',
}
const score = value => value ?? '—'

export default function Refinement({ job, url }) {
  const change = job.refinement
  if (!change) return null
  const { before, after, state, changes, reason } = change
  if (!before || !after) return <p className="refine-note">{reason}</p>
  const accepted = state === 'accepted'
  const src = `${url}/${job.id}`
  return <details className="refinement">
    <summary>
      {accepted ? 'Perbaikan diterapkan' : 'Versi awal dipertahankan'}
      <strong>{score(before.score)} → {score(after.score)}</strong>
    </summary>
    <p>{changes.join(' · ')}</p>
    {reason && <p>{reason}</p>}
    <table aria-label="Perbandingan kualitas">
      <thead><tr><th>Faktor</th><th>Awal</th><th>Uji</th></tr></thead>
      <tbody>{Object.entries(labels).map(([key, label]) => {
        const old = before.checks[key]?.score
        const value = after.checks[key]?.score
        return <tr key={key}><th scope="row">{label}</th><td>{score(old)}</td>
          <td className={value !== old ? 'refine-changed' : ''}>{score(value)}</td></tr>
      })}</tbody>
    </table>
    <p>{verdicts[before.status]} → {verdicts[after.status]}</p>
    {change.bounds_changed && <p>Rentang sumber (detik)<br />
      {change.original_start}–{change.original_end} → {change.start}–{change.end}</p>}
    {accepted && <>
      <video preload="none" controls playsInline src={`${src}/video?version=original`}
        aria-label={`Klip ${job.rank} sebelum perbaikan`} />
      <div className="original-links">
        <a href={`${src}/video?version=original`}>↓ MP4 awal</a>
        <a href={`${src}/subtitles.srt?version=original`}>↓ SRT awal</a>
      </div>
    </>}
  </details>
}
