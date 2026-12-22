import { useMemo } from 'react'
import { newLabel, suggestions } from './motionGraphics'
import MotionOptions, { MotionRenderer } from './MotionOptions'
import { preset } from './motionPresets'
import { termChoice } from './uploadCopy'
import './MotionGraphics.css'

const kinds = { title: 'Judul', label: 'Nama', keyword: 'Sorotan' }
const accents = { lime: 'Limau', gold: 'Emas', sky: 'Biru' }

export default function MotionGraphics({ value, text, duration, at, change, burn, problem, report, show, queueActive }) {
  const ideas = useMemo(() => suggestions(text), [text])
  const update = fields => change({ ...value, ...fields })
  const label = (index, fields) => update({
    labels: value.labels.map((item, i) => i === index ? { ...item, ...fields } : item),
  })
  return <details className="motion-graphics">
    <summary>Grafis bergerak · {value ? 'Aktif' : 'Nonaktif'}</summary>
    {!value ? <>
      <p>Tambahkan judul, label pembicara dan sorotan dari dialog. Posisi disesuaikan dengan subtitle dan wajah yang terdeteksi.</p>
      <button type="button" onClick={() => change({ automatic: preset('podcast'), labels: [] })}>Grafis otomatis</button>
      <button type="button" onClick={() => change({ title: ideas.title, title_seconds: 2.5,
        labels: [], keywords: '', animate: true, accent: 'lime' })}>Atur manual</button>
    </> : <div className="motion-fields">
      {value.automatic ? <MotionOptions single burn={burn} labels={!!value.labels.length}
        value={value.automatic} change={automatic => update({ automatic })} /> : <>
      <MotionRenderer value={value} update={update} />
      <label>Judul pembuka
        <input value={value.title} maxLength={64} placeholder="Kosongkan untuk melewati judul"
          onChange={e => update({ title: e.target.value })} />
      </label>
      {value.title && <label>Durasi judul · {value.title_seconds} dtk
        <input type="range" min="1" max="5" step="0.1" value={value.title_seconds}
          onChange={e => update({ title_seconds: Number(e.target.value) })} />
      </label>}
      <div className="crop-modes" role="group" aria-label="Warna grafis">
        {Object.entries(accents).map(([key, name]) => <button type="button" key={key} className={'mg-' + key}
          aria-pressed={value.accent === key} onClick={() => update({ accent: key })}>{name}</button>)}
      </div>
      </>}
      <strong>Label pembicara · {value.labels.length}/8</strong>
      {value.labels.map((item, i) => <div className="motion-label" key={i}>
        <label>Nama {i+1}<input value={item.name} maxLength={32} placeholder="Nama pembicara"
          onChange={e => label(i, { name: e.target.value })} /></label>
        <button type="button" aria-label={'Hapus label ' + (i+1)}
          onClick={() => update({ labels: value.labels.filter((_, j) => j !== i) })}>Hapus</button>
        {['start', 'end'].map(key => <label key={key}>{key === 'start' ? 'Mulai' : 'Selesai'} (dtk)
          <input type="number" min="0" max={duration} step=".1" value={item[key]}
            onChange={e => label(i, { [key]: e.target.value === '' ? '' : Number(e.target.value) })} />
        </label>)}
      </div>)}
      <button type="button" disabled={value.labels.length >= 8 || duration < .5}
        onClick={() => update({ labels: [...value.labels, newLabel(at, duration)] })}>+ Label pada {at} dtk</button>
      {!value.automatic && <>
      <label>Kata penting · pisahkan dengan koma
        <input value={value.keywords} maxLength={180} placeholder="Contoh: kopi hitam, olahraga"
          onChange={e => update({ keywords: e.target.value })} />
      </label>
      <div className="crop-modes" role="group" aria-label="Kata dari dialog">
        {ideas.keywords.map(term => {
          const next = termChoice(value.keywords, 'tags', term)
          return <button type="button" key={term} aria-pressed={next.selected}
            disabled={next.value.length > 180 || next.value.split(',').length > 8}
            onClick={() => update({ keywords: next.value })}>{term}</button>
        })}
      </div>
      {burn && <label className="motion-check"><input type="checkbox" checked={value.animate}
        onChange={e => update({ animate: e.target.checked })} />Animasikan subtitle mengikuti dialog</label>}
      </>}
      <p>Waktu sorotan diperkirakan jika waktu kata tidak tersedia. Pilih Cek bingkai untuk melihat waktu tampil dan grafis yang dilewati. Periksa posisi saat adegan berganti.</p>
      {problem && <p role="alert">{problem}</p>}
      <div className="crop-actions">
        <button type="button" disabled={!!problem || queueActive} onClick={() => show('preview', at)}>Cek bingkai</button>
        <button type="button" disabled={!!problem || queueActive} onClick={() => show('sample', 0)}>▶ Pembuka 4 dtk</button>
        {at > 0 && <button type="button" disabled={!!problem || queueActive}
          onClick={() => show('sample', Math.max(0, at - .5))}>▶ Gerak sekitar {at} dtk</button>}
      </div>
      {report && <div className="motion-events">
        <strong>Waktu grafis · {report.events.length} tampil</strong>
        {report.hidden > 0 && <p>{report.hidden} grafis dilewati karena area penuh.</p>}
        {report.events.some(e => e.warning) && <p role="status">Periksa grafis bertanda ⚠.
          Perpanjang waktu tampil atau pendekkan teks. Mode eksperimen mengurangi gerak pada grafis ini.</p>}
        {!report.faces && <p>Wajah tidak terdeteksi. Periksa bingkai secara manual.</p>}
        {value.keywords?.trim() && !report.events.some(e => e.kind === 'keyword') &&
          <p>Sorotan belum tampil. Periksa kata di dialog dan ruang yang tersedia.</p>}
        <div className="crop-modes">{report.events.map((e, i) =>
          <button key={i} type="button" disabled={queueActive}
            onClick={() => show('preview', Math.round((e.at+e.end)*5)/10)}>
            {e.warning === 'short' && '⚠ Terlalu singkat · '}{e.warning === 'narrow' && '⚠ Teks rapat · '}
            {kinds[e.kind]} · {e.at.toFixed(1)} dtk{e.text && ' · ' + e.text}
          </button>)}</div>
      </div>}
      <button type="button" onClick={() => change(null)}>Matikan grafis</button>
    </div>}
  </details>
}
