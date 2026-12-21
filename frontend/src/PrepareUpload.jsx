import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import axios from 'axios'
import { download, drawThumbnail, jpeg, uploadPackage } from './uploadPackage'
import { validateCopy } from './uploadCopy'
import UploadDetails from './UploadDetails'

function UploadDialog({ job, base, close }) {
  const dialog = useRef(null)
  const video = useRef(null)
  const canvas = useRef(null)
  const [data, setData] = useState(null)
  const [draft, setDraft] = useState(null)
  const [duration, setDuration] = useState(0)
  const [frameTime, setFrameTime] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [videoError, setVideoError] = useState(false)

  useEffect(() => {
    const modal = dialog.current
    modal.showModal()
    const controller = new AbortController()
    axios.get(base + '/upload', { signal: controller.signal }).then(({ data }) => {
      setData(data)
      setDraft(data.draft)
    }).catch(e => {
      if (!axios.isCancel(e)) setError('Draf gagal dimuat. Periksa backend dan hasil render.')
    })
    return () => {
      controller.abort()
      modal.close()
    }
  }, [base])

  const seconds = Math.max(0, duration - 0.05) * (draft?.frame ?? 0)
  const ready = !videoError && duration > 0 && frameTime !== null && Math.abs(frameTime - seconds) < 0.001
  useEffect(() => {
    if (!duration) return
    const player = video.current
    player.currentTime = seconds
  }, [duration, seconds])

  useEffect(() => {
    if (ready) drawThumbnail(canvas.current, video.current, draft.headline, draft.position)
  }, [ready, draft?.headline, draft?.position, seconds])

  const dirty = JSON.stringify(draft) !== JSON.stringify(data?.draft ?? null)
  const problem = draft && validateCopy(draft)
  const incomplete = !draft?.title.trim() || !draft?.description.trim()
  const filename = 'klip-' + job.id

  function dismiss() {
    if (!busy && (!dirty || window.confirm('Tutup tanpa menyimpan perubahan draf?'))) close()
  }

  function edit(fields) {
    setDraft(old => ({ ...old, ...fields }))
    setError('')
    setNotice('')
  }

  function change(key, value) {
    edit({ [key]: value })
  }

  function field(key) {
    return { value: draft[key], onChange: e => change(key, e.target.value) }
  }

  async function run(action) {
    setBusy(true)
    setNotice('')
    setError('')
    try {
      if (action === 'save') {
        const result = await axios.put(base + '/upload', draft)
        setData({ ...data, draft: result.data, saved: true })
        setDraft(result.data)
        setNotice('Draf tersimpan.')
      } else {
        const image = await jpeg(canvas.current)
        if (action === 'jpg') download(image, filename + '.jpg')
        else {
          const zip = await uploadPackage(base, draft, image, seconds, data.has_subtitles)
          download(zip, filename + '.zip')
          setNotice('Paket siap diunduh.')
        }
      }
    } catch (e) {
      setError(action === 'save' ? 'Draf gagal disimpan. Periksa isian dan koneksi backend.'
        : 'Unduhan gagal. ' + e.message)
    } finally {
      setBusy(false)
    }
  }

  return <dialog ref={dialog} className="publish" aria-labelledby="publish-title"
    onCancel={event => { event.preventDefault(); dismiss() }}>
    <header>
      <div><h2 id="publish-title">Siapkan unggahan</h2>
        <p>{job.title} · {job.rank ? 'Klip ' + job.rank : 'Render #' + job.id}</p></div>
      <button className="publish-close" disabled={busy} aria-label="Tutup editor unggahan" onClick={dismiss}>×</button>
    </header>
    {!draft && !error && <p role="status">Menyiapkan draf…</p>}
    {draft && <div className="publish-body">
      <fieldset disabled={busy} className="publish-cover">
        <div className="publish-row"><h3>Thumbnail</h3>
          <button className="publish-link" disabled={!ready} onClick={() => run('jpg')}>↓ Unduh JPG</button>
        </div>
        <div className="publish-stage">
          <video hidden muted playsInline preload="auto" crossOrigin="anonymous" src={base + '/video'} ref={video}
            onLoadedMetadata={e => setDuration(e.currentTarget.duration)}
            onSeeked={e => setFrameTime(e.currentTarget.currentTime)}
            onError={() => setVideoError(true)} />
          <canvas ref={canvas} width="1080" height="1920" aria-label="Pratinjau thumbnail" />
          {!ready && <span>{videoError ? 'Video gagal dibuka. Periksa hasil MP4.' : 'Memuat bingkai…'}</span>}
        </div>
        <label><span className="publish-row">Pilih bingkai <output>{seconds.toFixed(1)} / {duration.toFixed(1)} dtk</output></span>
          <input type="range" min="0" max="1" step="0.001" value={draft.frame} disabled={!duration}
            onChange={e => change('frame', Number(e.target.value))} />
        </label>
        <label>Teks thumbnail
          <input {...field('headline')} maxLength={58} placeholder="Kosongkan untuk bingkai asli" />
        </label>
        <div className="publish-positions" role="group" aria-label="Posisi teks">
          {Object.entries({ top: 'Atas', middle: 'Tengah', bottom: 'Bawah' }).map(([key, name]) =>
            <button key={key} disabled={!draft.headline.trim()} aria-pressed={draft.position === key}
              onClick={() => change('position', key)}>{name}</button>)}
        </div>
      </fieldset>
      <fieldset disabled={busy} className="publish-copy">
        <div className="publish-row"><h3>Detail video</h3><small>{dirty ? 'Perubahan belum disimpan' : data.saved ? 'Draf tersimpan' : 'Draf otomatis'}</small></div>
        <UploadDetails draft={draft} data={data} edit={edit} saved={data.draft} />
        <div className="publish-options">
          <label>Visibilitas<select {...field('visibility')}>
            <option value="">Pilih nanti</option><option>Pribadi</option><option>Tidak publik</option><option>Publik</option>
          </select></label>
          <label>Penonton<select {...field('audience')}>
            <option value="">Pilih nanti</option><option>Untuk anak-anak</option><option>Bukan untuk anak-anak</option>
          </select></label>
        </div>
        <p>{data.has_subtitles ? 'Periksa kembali kutipan dari subtitle.' : 'Subtitle tidak tersedia. Lengkapi teks dari judul proyek.'} Pastikan Anda punya izin menggunakan video dan audio. Simpan draf sebelum membuat postingan baru di Media sosial.</p>
      </fieldset>
    </div>}
    <footer>
      <div aria-live="polite">
        {error || problem ? <span role="alert">{error || problem}</span>
          : draft && <>{notice || (incomplete ? 'Isi judul dan deskripsi untuk mengunduh ZIP.' : 'MP4 · JPG · TXT · JSON' + (data.has_subtitles ? ' · SRT' : ''))}</>}
      </div>
      {draft && <>
        <button disabled={busy || !!problem} onClick={() => run('save')}>Simpan draf</button>
        <button className="publish-primary" disabled={busy || !ready || !!problem || incomplete}
          onClick={() => run('zip')}>{busy ? 'Memproses…' : '↓ Unduh paket ZIP'}</button>
      </>}
    </footer>
  </dialog>
}

export default function PrepareUpload({ job, url }) {
  const [open, setOpen] = useState(false)
  return <>
    <button type="button" className="publish-trigger" onClick={() => setOpen(true)}>Siapkan unggahan</button>
    {open && createPortal(<UploadDialog job={job} base={url + '/' + job.id} close={() => setOpen(false)} />, document.body)}
  </>
}
