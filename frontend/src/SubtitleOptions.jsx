import { useEffect, useState } from 'react'
import { appearance, effects, fonts, readTemplates, storeTemplate, templates } from './subtitleTemplates'
import './SubtitleOptions.css'

function Sample({ look, style }) {
  return <div className="sub-sample" aria-label="Contoh posisi subtitle">
    <div style={{ top: look.position + '%', color: look.color, fontFamily: look.font,
      fontSize: (look.size / 7.2) + 'cqw', textTransform: style === 'pop' ? 'uppercase' : 'none' }}>
      <span style={{ color: style === 'karaoke' ? look.highlight : look.color }}>Coba</span> lihat!
    </div>
  </div>
}

export default function SubtitleOptions({ settings, change }) {
  const [saved, setSaved] = useState(readTemplates)
  const [name, setName] = useState('')
  const [notice, setNotice] = useState('')
  const look = appearance(settings)
  const chosen = row => settings.style === row.style && (row.subtitle === null ? !settings.subtitle :
    settings.subtitle && Object.keys(row.subtitle).every(key => look[key] === row.subtitle[key]))
  const current = [...templates, ...saved].find(chosen)
  const disabled = settings.burn === false

  useEffect(() => {
    const sync = () => setSaved(readTemplates())
    window.addEventListener('storage', sync)
    window.addEventListener('clipforge-templates', sync)
    return () => {
      window.removeEventListener('storage', sync)
      window.removeEventListener('clipforge-templates', sync)
    }
  }, [])

  function update(fields) {
    setNotice('')
    change({ subtitle: { ...look, ...fields } })
  }

  function apply(row) {
    change({ style: row?.style ?? 'clean', subtitle: row?.subtitle ?? null })
    setNotice('')
    setName(saved.includes(row) ? row.name : '')
  }

  function persist(title, value) {
    const existing = saved.some(row => row.name.toLowerCase() === title.trim().toLowerCase())
    if (!value && !window.confirm('Hapus template “' + title + '” dari peramban ini?')) return
    if (value && existing && !window.confirm('Timpa template “' + title.trim() + '”?')) return
    try {
      storeTemplate(title, value)
      window.dispatchEvent(new Event('clipforge-templates'))
      setNotice(value ? 'Template disimpan di peramban ini.' : 'Template dihapus dari peramban ini.')
      setName('')
    } catch (error) {
      setNotice(error.message)
    }
  }

  return <div className="sub-options">
    {!disabled && <>
      <div className="sub-label">Template subtitle</div>
      <div className="sub-presets">
        <button type="button" aria-pressed={!settings.subtitle && settings.style === 'clean'}
          onClick={() => apply(null)}>Bawaan</button>
        {templates.map(row => <button key={row.name} type="button" aria-pressed={!!chosen(row)}
          onClick={() => apply(row)}>{row.name}</button>)}
      </div>
      {saved.length > 0 && <div className="sub-library">
        <select aria-label="Template tersimpan" value="" onChange={e => apply(saved[Number(e.target.value)])}>
          <option value="" disabled>Muat template saya ({saved.length})</option>
          {saved.map((row, i) => <option key={row.name} value={i}>{row.name}</option>)}
        </select>
        {saved.some(row => row.name === name) &&
          <button type="button" onClick={() => persist(name, null)}>Hapus</button>}
      </div>}
      <label>Gaya subtitle
        <select value={settings.style} onChange={e => { change({ style: e.target.value }); setNotice('') }}>
          {Object.entries(effects).map(([key, text]) => <option key={key} value={key}>{text}</option>)}
        </select>
      </label>
      {settings.style === 'karaoke' && <small>Waktu sorotan kata diperkirakan dari durasi frasa.</small>}
      <details className="sub-details">
        <summary>Atur tampilan dan simpan · {current?.name || (settings.subtitle ? 'Kustom' : 'Bawaan')}</summary>
        <div className="sub-fields">
          <div className="sub-example">
            <Sample look={look} style={settings.style} />
            <small>Ilustrasi posisi. Periksa bingkai asli di editor 9:16.</small>
          </div>
          <div className="sub-controls">
            <label>Font
              <select value={look.font} onChange={e => update({ font: e.target.value })}>
                {fonts.map(font => <option key={font}>{font}</option>)}
              </select>
            </label>
            <label>Ukuran · {look.size}
              <input aria-label="Ukuran font" type="range" min="32" max="64" value={look.size}
                onChange={e => update({ size: Number(e.target.value) })} />
            </label>
            <label>Posisi dari atas · {look.position}%
              <input aria-label="Posisi subtitle" type="range" min="12" max="85" value={look.position}
                onChange={e => update({ position: Number(e.target.value) })} />
            </label>
            <label>Batas baris
              <select value={look.lines} onChange={e => update({ lines: Number(e.target.value) })}>
                {[1, 2, 3].map(n => <option key={n} value={n}>{n} baris</option>)}
              </select>
            </label>
            <div className="sub-colors">
              <label>Teks<input aria-label="Warna teks" type="color" value={look.color}
                onChange={e => update({ color: e.target.value })} /></label>
              {settings.style === 'karaoke' && <label>Sorotan<input aria-label="Warna sorotan" type="color"
                value={look.highlight} onChange={e => update({ highlight: e.target.value })} /></label>}
            </div>
          </div>
        </div>
        <div className="sub-library">
          <input type="text" placeholder="Nama template" aria-label="Nama template" maxLength={36}
            value={name} onChange={e => { setName(e.target.value); setNotice('') }} />
          <button type="button" disabled={!name.trim()} onClick={() => persist(name, settings)}>Simpan template</button>
        </div>
      </details>
      {notice && <small role="status">{notice}</small>}
    </>}
    <label className="sub-progress"><input type="checkbox" checked={settings.progress_bar}
      onChange={e => change({ progress_bar: e.target.checked })} />Garis progres</label>
  </div>
}
