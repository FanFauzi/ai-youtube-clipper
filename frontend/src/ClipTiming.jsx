import axios from 'axios'
import { useState } from 'react'

const stamp = ms => Math.floor(ms / 60000) + ':' + ((ms % 60000) / 1000).toFixed(3).padStart(6, '0')

export default function ClipTiming({ base, data, clip, saving, lock, apply }) {
  const [a, b] = clip.id.split('-').map(Number)
  const [start, setStart] = useState(a)
  const [end, setEnd] = useState(b)
  const [shift, setShift] = useState(clip.subtitle_ms || 0)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const { left, right, latest, earliest } = clip.timing
  const fixed = Boolean(clip.fixed_seconds)
  const minimum = clip.editorial ? 60000 : 5000
  const maximum = clip.editorial ? 120000 : 60000
  const min = fixed ? Math.max(left, earliest - (b-a)) : Math.max(left, end-maximum)
  const max = fixed ? Math.min(latest, right - (b-a)) : Math.min(latest, end-minimum)
  async function request(audio) {
    setBusy(true)
    lock(true)
    setMessage('')
    const payload = { ticket: data.ticket, clip_id: clip.id }
    try {
      if (audio) {
        const r = data.audio?.[clip.id] ?? (await axios.post(base + '/moments/local/' + data.local.id + '/audio', payload)).data
        setStart(r.start_ms)
        setEnd(r.end_ms)
        setMessage([
          r.start_ms === a && r.end_ms === b ? 'Pertahankan batas awal.' : 'Saran siap ditinjau.',
          r.quiet_start ? 'Awal tenang.' : 'Awal bersuara.',
          r.quiet_end ? 'Akhir tenang.' : 'Akhir bersuara.',
          r.reaction_rise == null ? '' : r.reaction_rise ? 'Volume naik di sekitar reaksi.' : 'Tidak ada kenaikan volume yang jelas.',
        ].join(' '))
      } else {
        const { data: result } = await axios.post(base + '/moments/timing',
          { ...payload, start_ms: start, end_ms: end, subtitle_ms: shift })
        apply(result)
      }
    } catch (err) {
      const detail = err.response?.data?.detail
      setMessage(typeof detail === 'string' ? detail : 'Gagal memeriksa waktu. Cari momen lagi.')
    } finally {
      setBusy(false)
      lock(false)
    }
  }
  return <details className="quick-timing">
    <summary>Atur waktu klip dan subtitle</summary>
    <fieldset disabled={busy || saving}>
      <strong>{stamp(start)} – {stamp(end)} · {(end-start)/1000} dtk {fixed && '· terkunci'}</strong>
      <label>Mulai<input type="range" min={min} max={max} step="1" value={start}
        onChange={e => {
          const value = Number(e.target.value)
          setStart(value)
          if (fixed) setEnd(value + b-a)
          setMessage('')
        }} /></label>
      {!fixed && <label>Akhir<input type="range" min={Math.max(earliest, start+minimum)}
        max={Math.min(right, start+maximum)} step="1" value={end}
        onChange={e => { setEnd(Number(e.target.value)); setMessage('') }} /></label>}
      <label>Geser subtitle · {shift} ms<input type="range" min="-2000" max="2000" step="10"
        value={shift} onChange={e => setShift(Number(e.target.value))} /></label>
      <small>Nilai positif menunda teks. Terapkan untuk meninjau rentang baru sebelum impor.</small>
      <div className="quick-actions">
        {data.local && <button type="button" onClick={() => request(true)}>Cari jeda audio</button>}
        <button type="button" onClick={() => { setStart(a); setEnd(b); setShift(clip.subtitle_ms || 0); setMessage('') }}>Batal</button>
        <button type="button" disabled={start === a && end === b && shift === (clip.subtitle_ms || 0)}
          onClick={() => request(false)}>Terapkan waktu</button>
      </div>
      <small role="status">{busy ? 'Memeriksa…' : message}</small>
    </fieldset>
  </details>
}
