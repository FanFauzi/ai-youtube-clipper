import { useState } from 'react'
import SubtitleOptions from './SubtitleOptions'
import OutputResolution from './OutputResolution'
import ClipEffects from './ClipEffects'
import { effects } from './subtitleTemplates'
import './BatchOptions.css'

export default function BatchOptions({ items, captions, overrides = {}, economy, resolution, layout,
  effects: preset, change, automatic }) {
  const [editing, setEditing] = useState(null)
  const count = items.filter(item => overrides[item.id]).length
  const selected = items.find(item => item.id === editing)
  const custom = selected && overrides[selected.id]

  function update(fields) {
    const next = { ...overrides }
    if (fields) {
      const { style, subtitle, progress_bar } = custom ?? captions
      next[selected.id] = { style, subtitle, progress_bar, ...fields }
    } else {
      delete next[selected.id]
    }
    change({ overrides: next })
  }

  return <div className="batch-options">
    <OutputResolution resolution={resolution} change={change} />
    <ClipEffects value={preset} layout={layout} change={effects => change({ effects })} />
    {automatic && resolution === 1080 && <p>Impor YouTube biasa dibatasi hingga 720p. Untuk sumber 1080p, unggah video lokal atau pilih unduhan 1080p di Cari momen cepat.</p>}
    <label className="batch-economy">
      <input type="checkbox" checked={economy} onChange={e => change({ economy: e.target.checked })} />
      Hemat CPU dan RAM saat render
    </label>
    <p>{economy ? 'Satu thread per tahap render. Waktu proses bisa lebih lama.' :
      'Jumlah thread mengikuti pengaturan antrean.'} Klip diproses bergiliran saat RAM mencukupi.</p>
    {items.length > 0 && <details>
      <summary>Atur template per klip · {count} khusus dari {items.length}</summary>
      <p>{automatic ? 'Nomor mengikuti urutan pemilihan awal. Jika momen yang layak lebih sedikit, nomor sisanya dilewati.' :
        'Nomor mengikuti urutan pilihan render. Pengaturan khusus tetap mengikuti waktu klip saat pilihan berubah.'}
        {' '}Klip khusus menyimpan salinan gaya dan garis progres. Klip lainnya mengikuti pengaturan kelompok.</p>
      <div className="batch-list">
        {items.map(({ id, label }, i) => {
          const look = overrides[id]
          return <button key={id} type="button" aria-pressed={id === editing}
            onClick={() => setEditing(editing === id ? null : id)}>
            <b>Klip {i + 1}{label && ' · ' + label}</b>
            <span>{look ? effects[look.style] + (look.subtitle ? ' · ' + look.subtitle.font : '') : 'Ikuti kelompok'}</span>
          </button>
        })}
      </div>
      {selected && <div key={selected.id} className="batch-edit">
        <strong>Subtitle klip {items.indexOf(selected) + 1}{selected.label && ' · ' + selected.label}</strong>
        {custom && <button type="button" onClick={() => update(null)}>Ikuti kelompok lagi</button>}
        <SubtitleOptions settings={custom ?? captions} change={update} />
      </div>}
    </details>}
  </div>
}
