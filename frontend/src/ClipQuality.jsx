import './ClipQuality.css'

const verdicts = {
  ready: 'Siap publikasi', review: 'Perlu ditinjau', fix: 'Perlu perbaikan', incomplete: 'Evaluasi belum lengkap',
}
const names = {
  story: 'Keutuhan cerita', opening: 'Pembukaan', captions: 'Subtitle',
  face: 'Posisi wajah', audio: 'Kejernihan audio',
}

export default function ClipQuality({ job, onSeek }) {
  const report = job?.quality
  if (!report) return null
  const { score, checks, status, errors } = report
  return <details className={`clip-quality quality-${status}`}>
    <summary>
      Kualitas {score != null && <strong>{score}/100</strong>}
      <span>{verdicts[status]}</span>
    </summary>
    {errors.map(message => <p key={message} className="quality-alert">{message}</p>)}
    {Object.entries(checks).map(([key, item]) => <div className="quality-line" key={key}>
      <div><b>{names[key]}</b><span>{item.score == null ? 'Belum dinilai' : item.score + '/100'}</span></div>
      {item.score != null && <meter min="0" max="100" value={item.score} aria-label={names[key]} />}
      <p className={item.flag ? 'quality-alert' : ''}>{item.note}</p>
      {item.at != null && onSeek && <button type="button"
        aria-label={`Periksa ${names[key]} di detik ${item.at.toFixed(1)} klip`}
        onClick={() => onSeek(item.at)}>▶ {item.at.toFixed(1).replace('.', ',')} dtk</button>}
    </div>)}
    <p>Penilaian otomatis. Periksa isi, ejaan, dan izin penggunaan sebelum publikasi.</p>
  </details>
}
