import './MomentEvidence.css'

const names = {
  volume: 'intensitas suara', laugh: 'tawa', shout: 'teriakan',
  cut: 'pergantian adegan', expression: 'perubahan ekspresi',
}

function timestamp(seconds) {
  const tenths = Math.round(seconds * 10)
  return `${Math.floor(tenths / 600)}:${String(Math.floor(tenths / 10) % 60).padStart(2, '0')},${tenths % 10}`
}

export function Channels({ channels }) {
  if (!channels) return null
  const missing = Object.keys(names).filter(key => !channels.includes(key))
  return <p className="moment-channels">{missing.length
    ? `Sinyal yang belum tersedia · ${missing.map(key => names[key]).join(', ')}.`
    : 'Analisis aktif · Intensitas suara, tawa, teriakan, adegan, dan ekspresi.'}</p>
}

const roles = { setup: 'Pembukaan', conflict: 'Konflik', climax: 'Klimaks', ending: 'Penutup' }

function Story({ story, onSeek }) {
  if (!story) return null
  const hasEnding = story.beats.some(beat => beat.role === 'ending')
  return <section className="clip-story" aria-label="Alur cerita">
    <div>Alur cerita <span>· {story.method === 'qwen' ? 'Qwen lokal' : 'Aturan lokal'}</span></div>
    {story.beats.length > 0 && <ol>
      {story.beats.map(({ role, at }) => <li key={role}>
        <button type="button" disabled={!onSeek} onClick={() => onSeek(at)}
          aria-label={`Putar ${roles[role]} pada ${timestamp(at)} di video sumber`}>
          {roles[role]} <time>▶ {timestamp(at)}</time>
        </button>
      </li>)}
    </ol>}
    {(story.warning || !hasEnding) && <p>{story.warning || 'Penutup belum teridentifikasi. Periksa akhir klip.'}</p>}
  </section>
}

export default function MomentEvidence({ potential, story, onSeek }) {
  return <>
    <Story story={story} onSeek={onSeek} />
    <details className="moment-evidence">
      <summary>Potensi viral <strong>{potential.score}/100</strong></summary>
      <dl>{Object.entries(potential.factors).map(([label, value]) => {
        const event = potential.events?.find(item => item.label === label)
        const mark = event && timestamp(event.at)
        return <div key={label}>
          <dt>{label} {event && (onSeek
            ? <button type="button" aria-label={`Putar ${label} pada ${mark} di video sumber`}
                onClick={() => onSeek(event.at)}>▶ {mark}</button>
            : mark)}</dt>
          <dd>+{value}</dd>
        </div>
      })}</dl>
      {potential.events?.length > 0 && <p>Waktu di video sumber. Pemutaran dimulai satu detik sebelum sinyal.</p>}
      {potential.events?.length === 0 && <p>Tidak ada sinyal yang menambah poin di cuplikan ini.</p>}
      {potential.text_factors && <details>
        <summary>Skor awal dialog · {potential.text_score}/100</summary>
        <dl>{Object.entries(potential.text_factors).map(([name, points]) =>
          <div key={name}><dt>{name}</dt><dd>+{points}</dd></div>)}</dl>
      </details>}
    </details>
  </>
}
