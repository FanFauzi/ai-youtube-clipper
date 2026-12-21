import { useEffect, useState } from 'react'
import { effects, fonts } from './subtitleTemplates'
import { applyPreset, library, savePreset, textFrom } from './stylePresets'
import './ReferenceStyle.css'

function Scale({ label, value, min, max, step = 1, unit = '%', change }) {
  return <label>{label} · {value}{unit}
    <input type="range" aria-label={label} value={value} min={min} max={max} step={step}
      onChange={e => change(Number(e.target.value))} />
  </label>
}

export default function ReferenceStyle({ settings, at, blocked, pending, queueActive, busy, error,
  analyze, sample, clear, preview, apply, undo }) {
  const [saved, setSaved] = useState(library)
  const [name, setName] = useState('')
  const [draft, setDraft] = useState(null)
  const [stats, setStats] = useState(null)
  const [notice, setNotice] = useState('')
  const [file, setFile] = useState(null)
  const camera = ['portrait', 'gaming'].includes(settings.layout)
  const proposal = draft && applyPreset(settings, draft)
  const text = draft?.text

  useEffect(() => {
    const sync = () => setSaved(library())
    window.addEventListener('storage', sync)
    window.addEventListener('clipforge-styles', sync)
    return () => {
      window.removeEventListener('storage', sync)
      window.removeEventListener('clipforge-styles', sync)
    }
  }, [])

  function update(fields) {
    clear()
    setNotice('')
    setDraft({ ...draft, ...fields })
  }

  function load(preset, title, report = null) {
    clear()
    setNotice('')
    setStats(report)
    setDraft(preset)
    setName(title)
  }

  async function read() {
    if (file.size > 48 * 1024 * 1024) return setNotice('Gunakan video maksimal 48 MiB.')
    load(null, '')
    const report = await analyze(file)
    if (report) load(report.preset, '', report)
  }

  function persist(remove) {
    const exists = saved.some(r => r.name.toLowerCase() === name.trim().toLowerCase())
    if (exists && !window.confirm((remove ? 'Hapus' : 'Timpa') + ' preset “' + name.trim() + '”?')) return
    try {
      savePreset(name, remove ? null : draft)
      window.dispatchEvent(new Event('clipforge-styles'))
      if (remove) setName('')
      setNotice(remove ? 'Preset dihapus.' : 'Preset tersimpan di peramban ini.')
    } catch (err) {
      setNotice(err.message)
    }
  }

  const typography = fields => update({ text: { ...text, ...fields } })
  return <details className="reference-style">
    <summary>Gaya referensi · {saved.length} preset tersimpan</summary>
    <fieldset disabled={blocked} aria-label="Gaya referensi">
      <p>Pilih video yang boleh Anda gunakan. Analisis lokal membaca hingga 8 detik pertama tanpa audio.
        Gunakan cuplikan 2 detik atau lebih, maksimal 48 MiB.</p>
      <div className="ref-source">
        <input aria-label="Video referensi" type="file" accept=".mp4,.webm,.m4v,.mkv,.mov"
          onChange={e => { setFile(e.target.files[0]); load(null, '') }} />
        <button type="button" disabled={!file || queueActive} onClick={read}>Analisis gaya</button>
      </div>
      {queueActive && <small>Tunggu antrean selesai untuk menganalisis atau mencoba pratinjau.</small>}
      {!!saved.length && <select aria-label="Muat preset gaya" value=""
        onChange={e => { const row = saved[Number(e.target.value)]; load(row.preset, row.name) }}>
        <option value="" disabled>Muat preset tanpa membaca video lagi</option>
        {saved.map((row, i) => <option key={row.name} value={i}>{row.name}</option>)}
      </select>}
      {stats?.matched && <div className="ref-readout">
        <strong>Cocok dengan ekspor lokal</strong>
        <p>Pengaturan gaya diambil dari render asli. Audio dan isi dialog tetap milik klip tujuan.</p>
        {stats.manual_zoom && <small>Zoom terjadwal akan diterapkan sebagai zoom otomatis.</small>}
      </div>}
      {stats && !stats.matched && <div className="ref-readout">
        <strong>{stats.frames} bingkai · {stats.seconds} dtk · {stats.cuts} dugaan potongan</strong>
        {stats.typeface
          ? <p>Font terdekat <strong>{stats.typeface.font}</strong> · dibandingkan dari bentuk huruf pada {stats.typeface.frames} bingkai.
            {' '}Coba juga {stats.typeface.alternative} di pratinjau.</p>
          : <p>{stats.preset.text ? 'Bentuk huruf kurang jelas atau font pembanding tidak tersedia. Periksa perkiraan font secara manual.'
            : 'Teks belum terdeteksi secara konsisten. Subtitle klip tetap dipakai.'}</p>}
        <small>Gerak kamera dapat menyerupai zoom. Pudar hanya diukur di tepi sampel.</small>
      </div>}
      {draft && <>
        <strong>Usulan gaya · tinjau sebelum menerapkan</strong>
        <label className="ref-check"><input type="checkbox" checked={!!text}
          onChange={e => update({ text: e.target.checked ? stats?.preset.text ?? textFrom(settings) : null })} />
          Terapkan gaya teks dan tanam subtitle</label>
        {text && <>
          <div className="ref-type" style={{ fontFamily: text.font, color: text.color,
            fontSize: text.size / 2, textTransform: text.style === 'pop' ? 'uppercase' : 'none' }}>
            <span style={{ color: text.style === 'karaoke' ? text.highlight : text.color }}>Contoh</span> dialog</div>
          <div className="ref-grid">
            <label>Font referensi<select value={text.font} onChange={e => typography({ font: e.target.value })}>
              {fonts.map(f => <option key={f}>{f}</option>)}</select></label>
            <label>Animasi teks<select value={text.style} onChange={e => typography({ style: e.target.value })}>
              {Object.entries(effects).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <Scale label="Ukuran teks" value={text.size} min={32} max={64} unit="" change={size => typography({ size })} />
            <Scale label="Posisi teks" value={text.position} min={12} max={85} change={position => typography({ position })} />
            <label>Warna dialog<input type="color" value={text.color} onChange={e => typography({ color: e.target.value })} /></label>
            {text.style === 'karaoke' && <label>Warna kata aktif<input type="color" value={text.highlight}
              onChange={e => typography({ highlight: e.target.value })} /></label>}
          </div>
        </>}
        <div className="ref-grid">
          <Scale label="Saturasi video" value={draft.saturation} min={50} max={150} change={saturation => update({ saturation })} />
          <label>Transisi referensi<select value={draft.transition} onChange={e => update({ transition: e.target.value })}>
            <option value="off">Tanpa pudar</option><option value="black">Pudar hitam</option><option value="white">Pudar putih</option>
          </select></label>
          {draft.transition !== 'off' && <Scale label="Durasi pudar" value={draft.fade} min={.1} max={1} step={.01}
            unit=" dtk" change={fade => update({ fade })} />}
          <label className="ref-check"><input type="checkbox" checked={!!draft.beat}
            onChange={e => update({ beat: e.target.checked ? 3 : null })} />Ikuti tempo potongan</label>
          {draft.beat && <Scale label="Tempo" value={draft.beat} min={1} max={6} step={.1} unit=" dtk"
            change={beat => update({ beat })} />}
          <label className="ref-check"><input type="checkbox" checked={draft.zoom}
            onChange={e => update({ zoom: e.target.checked })} />Zoom otomatis</label>
          {draft.zoom && <Scale label="Zoom referensi" value={draft.amount} min={3} max={25} change={amount => update({ amount })} />}
        </div>
        {draft.zoom && !camera && <p>Zoom hanya berlaku pada tata letak Vertikal dan Gaming.</p>}
        <p>Tempo mengatur panjang frasa subtitle dan pengulangan zoom otomatis. Durasi klip dan urutan dialog tetap sama.
          Penerapan mengganti pengaturan zoom, transisi, tempo dan saturasi klip.</p>
        <div className="ref-source">
          <input aria-label="Nama preset gaya" maxLength={36} placeholder="Nama preset" value={name}
            onChange={e => { setName(e.target.value); setNotice('') }} />
          <button type="button" disabled={!name.trim()} onClick={() => persist(false)}>Simpan preset</button>
          {saved.some(row => row.name === name.trim()) &&
            <button type="button" onClick={() => persist(true)}>Hapus preset</button>}
        </div>
        <div className="command-buttons">
          <button type="button" disabled={queueActive} onClick={() => preview(proposal, at, true)}>Cek gaya · {at} dtk</button>
          <button type="button" disabled={queueActive} onClick={() => preview(proposal, 0, false)}>Coba gaya · 4 dtk</button>
          <button type="button" className="highlight-save" disabled={pending} onClick={() => apply(proposal)}>Terapkan gaya</button>
        </div>
        {pending && <p>Selesaikan perintah teks sebelum menerapkan gaya.</p>}
        {sample?.frame && <img alt="Pratinjau gaya" src={'data:image/jpeg;base64,' + sample.frame.image} />}
        {sample?.src && <video aria-label="Cuplikan gaya" src={sample.src} controls playsInline autoPlay />}
      </>}
      {undo && <div className="command-buttons"><span>Gaya telah diterapkan.</span>
        <button type="button" onClick={undo}>Urungkan gaya</button></div>}
      {busy === 'reference' ? <p role="status">Menganalisis gaya…</p> :
        ['still', 'trial'].includes(busy) && <p role="status">Menyiapkan pratinjau…</p>}
      {notice && <p role="status">{notice}</p>}
      {error && <p role="alert">{error}</p>}
    </fieldset>
  </details>
}
