import { useState } from 'react'
import { copyHints, descriptionFor, termChoice, uploadFields } from './uploadCopy'
import { polishDescription } from './polishDescription'
import './PrepareUpload.css'

const angles = { reference: 'Contoh Anda', learned: 'Model lokal', question: 'Pertanyaan', setup: 'Simpan kejutan', quote: 'Kutipan', tip: 'Tips' }

function HookChoices({ variants, draft, apply }) {
  const [index, setIndex] = useState(0)
  const variant = variants[index] ?? variants[0]
  const fields = uploadFields(variant)
  return <section className="publish-hooks" aria-label="Saran dari subtitle">
    <div className="publish-chips">
      {variants.map(({ kind }, i) => <button key={kind} aria-pressed={index === i}
        onClick={() => setIndex(i)}>{angles[kind]}</button>)}
    </div>
    {variant.kind === 'reference' && <small>Deskripsi dari contoh Anda yang cocok dengan video, waktu, dan subtitle. Periksa kesesuaian potongan.</small>}
    {variant.kind === 'learned' && <small>Model memilih kalimat dari subtitle klip ini. Periksa ejaan, nama, dan konteks sebelum mengunggah.</small>}
    <div className="publish-preview" aria-live="polite">
      <strong>{fields.title}</strong>
      <p>{fields.description}</p>
      <small>{fields.hashtags}</small>
      {fields.tags && <small>Tag · {fields.tags}</small>}
    </div>
    <div className="publish-chips">
      <button disabled={fields.title === draft.title} onClick={() => apply({ title: fields.title })}>Pakai judul</button>
      <button disabled={fields.description === draft.description}
        onClick={() => apply({ description: fields.description })}>Pakai deskripsi</button>
      <button disabled={Object.keys(fields).every(key => fields[key] === draft[key])}
        onClick={() => apply(fields)}>Pakai 4 isian</button>
    </div>
    <small>“Pakai 4 isian” mengganti judul, deskripsi, hashtag, dan tag.</small>
  </section>
}

function KeywordInput({ name, label, placeholder, choices, draft, change, copy }) {
  const limit = name === 'hashtags' ? 300 : 500
  const value = draft[name]
  return <div>
    <div className="publish-row">
      <label htmlFor={'upload-' + name}>{label}</label>
      <small>{value.length}/{limit}</small>
      <button className="publish-link" disabled={!value.trim()} onClick={() => copy(value.trim(), label)}>Salin</button>
    </div>
    <input id={'upload-' + name} value={value} onChange={e => change(name, e.target.value)}
      placeholder={placeholder} maxLength={limit} />
    <div className="publish-chips" role="group" aria-label={'Saran ' + label}>
      {choices.map(term => {
        const next = termChoice(value, name, term)
        return <button key={term} aria-pressed={next.selected} disabled={next.value.length > limit}
          onClick={() => change(name, next.value)}>{term}</button>
      })}
    </div>
  </div>
}

export default function UploadDetails({ draft, data, edit, saved, fromProject = false }) {
  const [previous, setPrevious] = useState(null)
  const [feedback, setFeedback] = useState('')
  const [preview, setPreview] = useState(null)
  const showPreview = preview && preview.source === draft.description && preview.saved === saved
  const tooLong = showPreview && descriptionFor({ ...draft, description: preview.text }).length > 5000
  const project = fromProject && data.draft && uploadFields(data.draft)
  const differs = project && Object.keys(project).some(key => draft[key] !== project[key])
  const undo = previous && previous.saved === saved

  function previewEdit() {
    const text = polishDescription(draft.description)
    setPreview({ source: draft.description, text, saved })
  }

  function change(key, value) {
    if (key === 'description') setPreview(null)
    if (undo && key in previous.fields) setPrevious(null)
    setFeedback('')
    edit({ [key]: value })
  }

  function apply(fields) {
    setPreview(null)
    setPrevious({ saved, fields: Object.fromEntries(Object.keys(fields).map(key => [key, draft[key]])) })
    setFeedback('')
    edit(fields)
  }

  function field(key) {
    return { value: draft[key], onChange: e => change(key, e.target.value) }
  }

  async function copy(value, label) {
    try {
      await navigator.clipboard.writeText(value)
      setFeedback(label + ' disalin.')
    } catch {
      setFeedback('Akses papan klip ditolak. Silakan salin teks secara manual.')
    }
  }

  return <>
    {!!data.variants?.length && <HookChoices variants={data.variants} draft={draft} apply={apply} />}
    {(differs || undo) && <div className="publish-chips">
      {differs && <button onClick={() => apply(project)}>Pakai 4 isian dari proyek</button>}
      {undo && <button className="publish-link" onClick={() => {
        setPreview(null)
        edit(previous.fields)
        setPrevious(null)
        setFeedback('')
      }}>Urungkan</button>}
    </div>}
    <div>
      <div className="publish-row"><label htmlFor="upload-title">Judul</label>
        <small>{draft.title.length}/100</small>
        <button className="publish-link" disabled={!draft.title.trim()} onClick={() => copy(draft.title.trim(), 'Judul')}>Salin judul</button>
      </div>
      <input id="upload-title" {...field('title')} maxLength={100} />
      {data.suggestions?.length > 1 && <select className="publish-suggest" aria-label="Saran judul" value=""
        onChange={e => change('title', e.target.value)}>
        <option value="" disabled>Pilih saran judul lain</option>
        {data.suggestions.map(title => <option key={title} value={title}>{title}</option>)}
      </select>}
    </div>
    <div>
      <div className="publish-row"><label htmlFor="upload-description">Deskripsi</label>
        <small>{descriptionFor(draft).length}/5000</small>
        <button className="publish-link" disabled={!draft.description.trim()}
          onClick={() => copy(descriptionFor(draft), 'Deskripsi dan hashtag')}>Salin + hashtag</button>
      </div>
      <textarea id="upload-description" rows="8" {...field('description')} maxLength={5000} />
      {showPreview ? <section className="publish-hooks" aria-label="Pratinjau deskripsi" aria-live="polite">
        {preview.text === preview.source ? <small>Tidak ada perubahan yang disarankan untuk teks ini.</small> : <>
          <div className="publish-preview"><strong>Usulan perbaikan</strong><p>{preview.text}</p></div>
          <small>Periksa kembali gaya bahasa dan makna sebelum menerapkan.</small>
          {tooLong && <small role="alert">Persingkat teks atau hashtag agar muat dalam 5.000 karakter.</small>}
        </>}
        <div className="publish-chips">
          {preview.text !== preview.source && <button type="button" disabled={tooLong}
            onClick={() => apply({ description: preview.text })}>Terapkan deskripsi</button>}
          <button type="button" onClick={() => setPreview(null)}>Tutup pratinjau</button>
        </div>
      </section> : <button type="button" className="publish-link" disabled={!draft.description.trim()}
        onClick={previewEdit}>Rapikan deskripsi</button>}
    </div>
    {!!data.topics?.tags?.length && <p>Klik kata kunci untuk menambah atau menghapusnya.
      Semua topik klip tersedia, termasuk bagian akhir.</p>}
    <KeywordInput name="hashtags" label="Hashtag" placeholder="#Shorts #Gaming"
      choices={['#Shorts', ...(data.topics?.hashtags || [])]} draft={draft} change={change} copy={copy} />
    <KeywordInput name="tags" label="Tag video" placeholder="Pisahkan dengan koma"
      choices={data.topics?.tags || []} draft={draft} change={change} copy={copy} />
    {copyHints(draft).map(hint => <p className="publish-hint" key={hint}>{hint}</p>)}
    {feedback && <small role="status">{feedback}</small>}
  </>
}
