import { useState } from 'react'
import axios from 'axios'
import AdaptiveVocabulary from './AdaptiveVocabulary'

const messages = {
  no_speech: 'Detektor tidak menemukan ucapan. Dengarkan audio dan isi teks jika terdengar.',
  unreliable: 'Draf tidak cukup jelas. Coba rentang lain atau tulis hasil pendengaranmu.',
  model_error: 'Whisper small lokal tidak dapat digunakan. Kamu tetap bisa mengisi teks dari audio.',
}

function messageFor(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return 'Periksa waktu dan kosakata. Gunakan maksimal enam kata tunggal dipisahkan koma.'
  return 'Tidak bisa memproses dialog. Periksa koneksi ke backend lokal.'
}

// Only propose changed spellings. The server independently checks every choice.
function words(text) {
  const result = new Map()
  for (const item of text.normalize('NFKC').replaceAll('’', "'").split(/\s+/)) {
    if (/[@/_]|[\p{L}\p{N}]\.[\p{L}\p{N}]/u.test(item)) continue
    for (const [word] of item.matchAll(/[\p{L}\p{N}]+(?:['-][\p{L}\p{N}]+)*/gu)) {
      if (word.length >= 3 && word.length <= 24 && /\p{L}.*\p{L}/u.test(word)) {
        result.set(word.toLowerCase(), word)
      }
    }
  }
  return result
}

export default function DialogueReview({ projectUrl, onSaved, dictionaryEnabled, hasCheckpoint }) {
  const url = `${projectUrl}/dialogue`
  const [open, setOpen] = useState(false)
  const [options, setOptions] = useState([])
  const [selected, setSelected] = useState('')
  const [range, setRange] = useState({ start: 0, end: 5 })
  const [profile, setProfile] = useState('id')
  const [terms, setTerms] = useState('')
  const [preview, setPreview] = useState(null)
  const [text, setText] = useState('')
  const [scope, setScope] = useState('project')
  const [choices, setChoices] = useState(null)
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const current = options[selected]
  const before = preview?.draft || preview?.previous || ''
  const existing = words(before)
  const candidates = [...words(text)].filter(([key]) => !existing.has(key))
  const automatic = scope === 'project' && before.trim() && candidates.length <= 6
  const selectedWords = candidates.filter(([key]) => choices ? choices.includes(key) : automatic)
    .map(([key]) => key)

  function choose(index, items = options) {
    setSelected(index)
    if (items[index]) setRange({ start: items[index].start, end: items[index].end })
    setPreview(null)
    setError('')
  }

  async function run(label, task) {
    setBusy(label)
    setError('')
    try {
      await task()
    } catch (err) {
      setError(messageFor(err))
    } finally {
      setBusy('')
    }
  }

  function toggle() {
    setOpen(!open)
    if (open) return
    setPreview(null)
    setOptions([])
    setSelected('')
    run('Mencari bagian yang terlewat…', async () => {
      const { data } = await axios.get(`${url}/ranges`)
      const items = [...data.gaps, ...data.segments]
      setOptions(items)
      choose(items.length ? '0' : '', items)
      if (!items.length) setRange({ start: 0, end: Math.min(5, data.duration) })
    })
  }

  function listen(event) {
    event.preventDefault()
    const start = Number(range.start)
    const end = Number(range.end)
    if (end <= start || end - start > 25.000001) {
      setError('Pilih durasi lebih dari nol dan maksimal 25 detik.')
      return
    }
    const selection = { start, end, segment_id: current?.id ?? null, profile, terms }
    setPreview(null)
    run('Whisper sedang membaca potongan audio…', async () => {
      const { data } = await axios.post(`${url}/preview`, selection)
      setPreview({ ...data, selection })
      setText(data.draft)
      setScope('project')
      setChoices(null)
    })
  }

  function save() {
    if (hasCheckpoint && !window.confirm('Simpan dialog dan hapus progres transkripsi yang dijeda?')) return
    run('Menyimpan…', async () => {
      const { data } = await axios.post(`${url}/save`, {
        ...preview.selection, revision: preview.revision, text: text.trim(),
        draft: preview.draft, learn: dictionaryEnabled ? scope : 'off',
        learn_terms: dictionaryEnabled && scope !== 'off' ? selectedWords : [],
      })
      setOpen(false)
      onSaved(data)
    })
  }

  return (
    <section className="dialogue-review">
      <button type="button" className="dialogue-toggle" disabled={!!busy} aria-expanded={open} onClick={toggle}>
        {open ? 'Tutup pemulihan' : 'Pulihkan dialog'} <span aria-hidden="true">{open ? '−' : '+'}</span>
      </button>
      {open && <>
        <p>Pilih ucapan yang terlewat atau teks yang salah. Periksa potongan hingga 25 detik dengan mendengarkan audio asli.</p>
        <form onSubmit={listen} onChange={() => { setPreview(null); setError('') }}>
          <fieldset disabled={!!busy}>
            <label>Bagian video
              <select value={selected} onChange={e => choose(e.target.value)}>
                <option value="">Masukkan waktu untuk bagian kosong</option>
                {options.map((s, i) => (
                  <option key={i} value={i}>
                    {s.start}–{s.end} dtk · {s.id == null ? 'Belum ada teks' : s.text.slice(0, 85)}
                  </option>
                ))}
              </select>
            </label>
            <div className="dialogue-controls">
              {['start', 'end'].map(key => <label key={key}>
                {key === 'start' ? 'Mulai' : 'Akhir'} (detik)
                <input type="number" min="0" step="0.001" value={range[key]} required
                  readOnly={current?.id != null}
                  onChange={e => setRange({ ...range, [key]: e.target.value })} />
              </label>)}
              <label>Gaya percakapan
                <select value={profile} onChange={e => setProfile(e.target.value)}>
                  <option value="id">Indonesia informal</option>
                  <option value="jv">Campuran Jawa</option>
                  <option value="su">Campuran Sunda</option>
                </select>
              </label>
              <label>Kosakata tambahan (opsional)
                <input maxLength="160" placeholder="Contoh: mabar, respawn" value={terms}
                  onChange={e => setTerms(e.target.value)} />
              </label>
              <button type="submit">Buat pratinjau</button>
            </div>
          </fieldset>
        </form>
        {preview && <div className="dialogue-draft">
          <audio aria-label="Potongan audio asli" controls src={`data:audio/wav;base64,${preview.audio}`} />
          {preview.previous && <p><strong>Teks lama</strong> · {preview.previous}</p>}
          {preview.hints && <p>Petunjuk untuk Whisper · {preview.hints}</p>}
          {messages[preview.reason] && <p>{messages[preview.reason]}</p>}
          <label>Draf untuk diperiksa
            <textarea value={text} disabled={!!busy} rows="3" maxLength="1200"
              placeholder="Tulis percakapan yang terdengar…" onChange={e => setText(e.target.value)} />
          </label>
          {dictionaryEnabled && candidates.length > 0 && <fieldset className="learn-terms" disabled={!!busy}>
            <label>Kamus adaptif
              <select value={scope} onChange={e => { setScope(e.target.value); setChoices(null) }}>
                <option value="project">Ingat di proyek ini</option>
                <option value="shared">Pakai juga di proyek lain pada perangkat ini</option>
                <option value="off">Lewati untuk koreksi ini</option>
              </select>
            </label>
            {scope !== 'off' && <>
              <p>Pilih hingga 6 kata baru untuk membantu Whisper mengenali ucapan berikutnya.</p>
              <div className="word-options">
                {candidates.map(([key, word]) => (
                  <label key={key}>
                    <input type="checkbox" checked={selectedWords.includes(key)}
                      disabled={selectedWords.length >= 6 && !selectedWords.includes(key)}
                      onChange={e => setChoices(e.target.checked
                        ? [...selectedWords, key] : selectedWords.filter(k => k !== key))} />
                    {word}
                  </label>
                ))}
              </div>
            </>}
          </fieldset>}
          <p>Hanya bagian ini yang akan diubah. Jika transkrip kosong, hasilnya baru mencakup bagian yang kamu simpan.</p>
          <button type="button" disabled={!!busy || !text.trim()} onClick={save}>
            {preview.previous ? 'Simpan koreksi' : 'Tambahkan dialog'}
          </button>
        </div>}
        {busy && <p role="status">{busy}</p>}
        {error && <p role="alert">{error}</p>}
      </>}
      {!open && <AdaptiveVocabulary url={`${projectUrl}/vocabulary`}
        enabled={dictionaryEnabled} onUpdated={onSaved} />}
    </section>
  )
}
