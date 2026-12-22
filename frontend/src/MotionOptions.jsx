import { useEffect, useState } from 'react'
import { preset, styles, savedStyles, storageKey } from './motionPresets'
import './MotionOptions.css'

const colors = { lime: 'Limau', gold: 'Emas', sky: 'Biru' }
const intensity = { minimal: 'Minimal · maks. 3', balanced: 'Seimbang · maks. 5', dynamic: 'Dinamis · maks. 8' }

export function CanvasNotice({ status }) {
  const message = {
    active: 'Canvas aktif pada latar judul pembuka.',
    selective: 'Canvas aktif pada latar pilihan. Teks tetap memakai ASS.',
    ass: 'Animasi ASS aktif.',
    memory: 'Otomatis memilih ASS karena RAM tersedia terbatas.',
    cpu: 'Otomatis memilih ASS karena CPU sedang sibuk.',
    unknown: 'Beban perangkat belum terbaca. Animasi memakai ASS.',
    no_overlay: 'Tidak ada grafis yang memenuhi syarat Canvas.',
    fallback: 'Canvas tidak tersedia atau gagal. Latar memakai ASS.',
    outside: 'Bingkai di luar waktu latar Canvas. Pilih waktu grafis untuk memeriksanya.',
    no_title: 'Canvas dilewati karena tidak ada judul yang dapat ditampilkan.',
  }[status]
  return message ? <p role="status">{message}</p> : null
}

export function MotionRenderer({ value, update }) {
  const mode = value.renderer ?? (value.canvas_title ? 'title' : '')
  return <div className="motion-options motion-renderer">
    <label>Animasi grafis
      <select value={mode} onChange={e => {
        const next = e.target.value
        update({ renderer: next === 'title' ? null : next || null,
          ...(value.preset && { canvas_title: next === 'title' }) })
      }}>
        <option value="">Standar · ASS</option>
        <option value="ass">ASS dinamis</option>
        <option value="auto">Otomatis · CPU dan RAM</option>
        <option value="canvas">Canvas selektif</option>
        {value.preset && <option value="title">Canvas hanya untuk judul</option>}
      </select>
    </label>
    {mode && <p>Eksperimen · Pilihan ini tidak disimpan dalam gaya.
      {mode === 'auto' && ' Beban diperiksa saat memproses. Hasil pratinjau dan ekspor bisa berbeda.'}
      {mode === 'ass' && ' Nama muncul dengan garis bergerak. Kata penting mengikuti dialog.'}
      {mode === 'title' && !value.title && ' Aktifkan Kutipan pembuka untuk menampilkan judul.'}
      {['auto', 'canvas'].includes(mode) && ' Canvas dapat menghias judul, nama pertama dan sorotan pertama yang layak.'}
      {mode !== 'ass' && ' Jika Canvas tidak tersedia, aplikasi memakai ASS.'}</p>}
  </div>
}

export default function MotionOptions({ value, change, burn = true, labels = false, single = false }) {
  const [saved, setSaved] = useState(savedStyles)
  const [name, setName] = useState('')
  const [message, setMessage] = useState('')
  const update = fields => change({ ...value, ...fields })

  useEffect(() => {
    const sync = () => setSaved(savedStyles())
    window.addEventListener('clipforge-motion', sync)
    window.addEventListener('storage', sync)
    return () => {
      window.removeEventListener('clipforge-motion', sync)
      window.removeEventListener('storage', sync)
    }
  }, [])

  function store(remove) {
    const key = name.trim()
    const next = savedStyles().filter(row => row.name !== key)
    if (!remove) next.unshift({ name: key, value: { ...value, renderer: null, canvas_title: false } })
    if (next.length > 12) return setMessage('Batas 12 gaya. Pilih lalu hapus satu gaya dahulu.')
    try {
      localStorage.setItem(storageKey, JSON.stringify(next))
      window.dispatchEvent(new Event('clipforge-motion'))
      setMessage(remove ? 'Gaya dihapus.' : 'Gaya tersimpan di peramban ini.')
    } catch {
      setMessage('Peramban tidak mengizinkan penyimpanan gaya.')
    }
  }

  const active = value?.preset
  const exists = saved.some(row => row.name === name.trim())
  return <div className="motion-options">
    <div className="motion-picks" role="group" aria-label="Gaya grafis">
      {!single && <button type="button" aria-pressed={!active} onClick={() => change(null)}>Mati</button>}
      {Object.entries(styles).map(([id, [title]]) => <button key={id} type="button"
        aria-pressed={id === active} onClick={() => change({ ...preset(id), channel: value?.channel ?? '' })}>{title}</button>)}
    </div>
    {saved.length > 0 && <label>Gaya tersimpan
      <select value="" onChange={e => {
        const row = saved[Number(e.target.value)]
        setName(row.name)
        setMessage('')
        change({ ...row.value, renderer: null, canvas_title: false })
      }}>
        <option value="" disabled>Pilih gaya lokal</option>
        {saved.map(({ name }, i) => <option key={name} value={i}>{name}</option>)}
      </select>
    </label>}
    {active && <>
      <p className={'motion-hint tone-' + (value.accent ?? styles[active][2])}>{styles[active][1]}</p>
      <div className="motion-controls">
        <label>Intensitas sorotan
          <select value={value.intensity} onChange={e => update({ intensity: e.target.value })}>
            {Object.entries(intensity).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
        <label>Aksen
          <select value={value.accent ?? ''} onChange={e => update({ accent: e.target.value || null })}>
            <option value="">Ikuti gaya</option>
            {Object.entries(colors).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
        </label>
      </div>
      <div className="motion-picks">
        {Object.entries({ title: 'Kutipan pembuka', emphasis: 'Kata penting', ...(burn && { animate: 'Gerak subtitle' }) })
          .map(([key, title]) => <label key={key}><input type="checkbox" checked={value[key]}
            onChange={e => update({ [key]: e.target.checked })} />{title}</label>)}
      </div>
      <MotionRenderer value={value} update={update} />
      {labels ? <p>Label pembicara menggantikan nama kanal.</p> : <label>Nama kanal · opsional
        <input type="text" maxLength={32} placeholder="Tampil sekali di bagian bawah"
          value={value.channel} onChange={e => update({ channel: e.target.value })} />
      </label>}
      <p>Judul diambil dari ucapan 3 detik pertama. Sorotan mengikuti dialog. Grafis dilewati jika area wajah dan subtitle penuh.</p>
      <details>
        <summary>Simpan gaya di peramban</summary>
        <div className="motion-picks">
          <input type="text" aria-label="Nama gaya" placeholder="Nama gaya" maxLength={32} value={name}
            onChange={e => { setName(e.target.value); setMessage('') }} />
          <button type="button" disabled={!name.trim()} onClick={() => store(false)}>{exists ? 'Perbarui' : 'Simpan'}</button>
          {exists && <button type="button" onClick={() => store(true)}>Hapus</button>}
        </div>
        <span role="status">{message}</span>
      </details>
    </>}
  </div>
}
