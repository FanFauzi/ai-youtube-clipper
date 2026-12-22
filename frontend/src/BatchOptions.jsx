import { useState } from 'react'
import SubtitleOptions from './SubtitleOptions'
import OutputResolution from './OutputResolution'
import CaptionPolicy from './CaptionPolicy'
import MotionOptions from './MotionOptions'
import { styles } from './motionPresets'
import ClipEffects from './ClipEffects'
import { effects } from './subtitleTemplates'
import './BatchOptions.css'

export default function BatchOptions({ items, captions, overrides = {}, economy, resolution, fastEncode, layout,
  effects: preset, motion, motions = {}, captionMode = 'add', change, automatic }) {
  const [editing, setEditing] = useState(null)
  const count = items.filter(item => overrides[item.id] || motions[item.id]).length
  const selected = items.find(item => item.id === editing)
  const custom = selected && overrides[selected.id]

  function setGraphic(value) {
    const next = { ...motions }
    if (value === undefined) delete next[selected.id]
    else next[selected.id] = value || 'off'
    change({ motions: next })
  }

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
    <OutputResolution fastEncode={fastEncode} resolution={resolution} change={change} />
    <CaptionPolicy value={captionMode} change={captionMode => change({ captionMode })} />
    <ClipEffects value={preset} layout={layout} change={effects => change({ effects })} />
    <details className="batch-motion">
      <summary>Grafis otomatis · {motion ? styles[motion.preset][0] : 'Mati'}</summary>
      <MotionOptions value={motion} change={motion => change({ motion })} />
    </details>
    {automatic && resolution === 1080 && <p>Impor YouTube biasa dibatasi hingga 720p. Untuk sumber 1080p, unggah video lokal atau pilih unduhan 1080p di Cari momen cepat.</p>}
    <label className="batch-economy">
      <input type="checkbox" checked={economy} onChange={e => change({ economy: e.target.checked })} />
      Hemat CPU dan RAM saat render
    </label>
    <p>{economy ? 'Satu thread per tahap render. Waktu proses bisa lebih lama.' :
      'Jumlah thread mengikuti pengaturan antrean.'} Klip diproses bergiliran saat RAM mencukupi.</p>
    {items.length > 0 && <details>
      <summary>Atur template dan grafis per klip · {count} khusus dari {items.length}</summary>
      <p>{automatic ? 'Nomor mengikuti urutan pemilihan awal. Jika momen yang layak lebih sedikit, nomor sisanya dilewati.' :
        'Nomor mengikuti urutan pilihan render. Pengaturan khusus tetap mengikuti waktu klip saat pilihan berubah.'}
        {' '}Klip khusus menyimpan salinan gaya dan garis progres. Klip lainnya mengikuti pengaturan kelompok.</p>
      <div className="batch-list">
        {items.map(({ id, label }, i) => {
          const look = overrides[id]
          const graphic = motions[id] ?? motion
          return <button key={id} type="button" aria-pressed={id === editing}
            onClick={() => setEditing(editing === id ? null : id)}>
            <b>Klip {i + 1}{label && ' · ' + label}</b>
            <span>{look ? effects[look.style] + (look.subtitle ? ' · ' + look.subtitle.font : '') : 'Ikuti kelompok'}</span>
            <span>Grafis · {styles[graphic?.preset]?.[0] ?? 'Mati'}{motions[id] && ' · khusus'}</span>
          </button>
        })}
      </div>
      {selected && <div key={selected.id} className="batch-edit">
        <strong>Subtitle klip {items.indexOf(selected) + 1}{selected.label && ' · ' + selected.label}</strong>
        {custom && <button type="button" onClick={() => update(null)}>Ikuti kelompok lagi</button>}
        <SubtitleOptions settings={custom ?? captions} change={update} />
        <strong>Grafis klip {items.indexOf(selected) + 1} · {motions[selected.id] ? 'Khusus' : 'Ikuti kelompok'}</strong>
        {motions[selected.id] && <button type="button" onClick={() => setGraphic(undefined)}>Ikuti grafis kelompok</button>}
        <MotionOptions value={motions[selected.id] ?? motion} change={setGraphic} />
      </div>}
    </details>}
  </div>
}
