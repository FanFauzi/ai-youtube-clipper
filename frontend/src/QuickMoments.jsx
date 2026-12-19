import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import { linkError, normalizeLink } from './videoLinkUtils'
import './QuickMoments.css'

function timestamp(seconds) {
  return Math.floor(seconds / 60) + ':' + String(Math.floor(seconds % 60)).padStart(2, '0')
}

function seconds(value) {
  if (!value.trim()) return null
  const parts = value.trim().split(':')
  if (!/^\d{1,4}(:[0-5]\d){0,2}$/.test(value.trim())) throw Error('Isi waktu dalam detik, mm:ss, atau jj:mm:ss.')
  return parts.reduce((n, part) => n * 60 + Number(part), 0)
}

export function RenderOptions({ settings, change }) {
  return <div className="quick-render">
    <label>Gaya subtitle
      <select value={settings.style} onChange={e => change({ style: e.target.value })}>
        <option value="clean">Bersih</option>
        <option value="pop">Pop kapital</option>
        <option value="karaoke">Sorot kata</option>
      </select>
    </label>
    <label className="quick-check"><input type="checkbox" checked={settings.progress_bar}
      onChange={e => change({ progress_bar: e.target.checked })} />Garis progres</label>
    {settings.style === 'karaoke' && <small>Waktu sorotan kata diperkirakan dari durasi frasa.</small>}
  </div>
}

export default function QuickMoments({ link, base, onImport, initialLayout, saving }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [ids, setIds] = useState([])
  const [reuse, setReuse] = useState(false)
  const [settings, setSettings] = useState({ layout: initialLayout, style: 'clean', progress_bar: false, max_resolution: 720 })
  const request = useRef(null)
  useEffect(() => () => request.current?.abort(), [])
  const change = fields => setSettings(old => ({ ...old, ...fields }))

  async function search(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setData(null)
    setError('')
    try {
      const start = seconds(fields.get('start')) ?? 0
      const end = seconds(fields.get('end'))
      if (start >= 7200 || (end !== null && (end <= start || end > 7200))) throw Error('Periksa rentang waktu. Maksimal 2 jam.')
      const file = fields.get('srt')
      if (file?.size > 1000000) throw Error('Ukuran SRT maksimal 1 MB.')
      if (file?.name && !file.size) throw Error('Berkas SRT kosong.')
      const srt = file?.size ? await file.text() : null
      const before = performance.now()
      const result = await axios.post(base + '/moments/preview', {
        source_url: normalizeLink(link), seconds: Number(fields.get('duration')),
        duration_mode: fields.get('duration_mode'),
        start, end, topic: fields.get('topic'), hook: fields.get('hook'), srt,
      }, { signal: controller.signal })
      setData({ ...result.data, requestedEnd: end, elapsed: ((performance.now() - before) / 1000).toFixed(1) })
      setReuse(Boolean(result.data.local))
      setIds(result.data.clips.slice(0, Number(fields.get('count'))).map(clip => clip.id))
    } catch (err) {
      if (!axios.isCancel(err)) setError(axios.isAxiosError(err) ? linkError(err) : err.message)
    } finally {
      setBusy(false)
    }
  }

  return <section className="quick-panel" aria-label="Cari momen cepat">
    <p>Cari dari takarir sebelum mengunduh video. Gunakan impor biasa jika Anda memerlukan transkripsi Whisper atau analisis suara dan gambar.</p>
    <form onSubmit={search} onChange={() => { setData(null); setError('') }}>
      <fieldset disabled={busy || saving}>
        <label className="quick-topic">Kata kunci
          <input name="topic" placeholder="Contoh: momen lucu, tips, subtitle" maxLength={100} />
        </label>
        <label>Target durasi
          <select name="duration" defaultValue="30">{[15, 30, 60].map(n => <option key={n} value={n}>{n} detik</option>)}</select>
        </label>
        <label>Pilih teratas
          <select name="count" defaultValue="3">{Array.from({ length: 10 }, (_, i) => <option key={i} value={i+1}>{i+1} klip</option>)}</select>
        </label>
        <label>Mulai<input name="start" placeholder="00:00" maxLength={8} /></label>
        <label>Sampai<input name="end" placeholder="Akhir" maxLength={8} /></label>
        <label className="quick-file">SRT sendiri · opsional<input name="srt" type="file" accept=".srt" /></label>
        <label className="quick-topic">Fokus pembuka
          <select name="hook" defaultValue="auto">
            <option value="auto">Otomatis dari kata kunci</option>
            <option value="humor">Humor · konteks dan punchline</option>
            <option value="general">Umum</option>
          </select>
        </label>
        <label className="quick-topic">Mode durasi
          <select name="duration_mode" defaultValue="fixed">
            <option value="fixed">Tepat sesuai target</option>
            <option value="flexible">Fleksibel mengikuti dialog</option>
          </select>
        </label>
      </fieldset>
      <p>Kata “lucu” mengaktifkan humor secara otomatis. Durasi tepat dapat memotong dialog.
        Pilih Fleksibel jika klip boleh berakhir lebih awal setelah lelucon.</p>
      <div className="form-footer">
        <p>Gunakan video yang boleh Anda proses. Batas 2 jam dan 500 MB. Waktu boleh diisi dalam menit:detik.</p>
        {busy ? <button type="button" onClick={() => request.current?.abort()}>Batalkan</button> :
          <button type="submit" disabled={saving}>Cari momen</button>}
      </div>
    </form>
    {busy && <p role="status">Membaca takarir dan menilai kandidat…</p>}
    {error && <p className="error-banner" role="alert">{error}</p>}
    {data && <div className="quick-results">
      <strong role="status">{data.clips.length} kandidat · {data.elapsed} dtk · {data.source}{data.cached && ' · dari cache'}</strong>
      {data.source === 'SRT' && <p className={data.requestedEnd > data.duration ? 'quick-warning' : undefined}>
        SRT berakhir pada {timestamp(data.duration)}.
        {data.requestedEnd > data.duration && <> Bagian setelahnya hingga {timestamp(data.requestedEnd)} belum dicari.
          Gunakan SRT lengkap, kosongkan pilihan SRT untuk mencoba takarir YouTube, atau pilih impor biasa dengan Whisper.</>}
      </p>}
      {data.humor && <p>Fokus humor · Kandidat memerlukan pengantar dan indikasi tawa atau perubahan arah cerita.
        Periksa dialog aslinya melalui tautan waktu. Tanda tawa bisa keliru.</p>}
      {data.clips.length === 0 ? <p>{data.humor
        ? 'Belum ada lelucon dengan konteks yang cukup. Coba perluas rentang, longgarkan kata kunci, atau pilih fokus Umum.'
        : 'Belum ada momen yang sesuai. Coba kata lain, rentang lebih panjang, atau durasi lebih pendek.'}</p> : <>
        <p>Skor editorial dari teks. Pilih hingga 10 klip.</p>
        <div className="quick-list">
          {data.clips.map((clip, index) => <div key={clip.id} className="quick-item">
            <label><input type="checkbox" checked={ids.includes(clip.id)}
              disabled={saving || (ids.length >= 10 && !ids.includes(clip.id))}
              onChange={e => setIds(e.target.checked ? [...ids, clip.id] : ids.filter(id => id !== clip.id))} />
              <b>#{index+1} · {clip.potential.score}/100 · {clip.fixed_seconds ?? Number((clip.end - clip.start).toFixed(3))} dtk</b>
              <strong>{clip.hook ? '“' + clip.hook.opening + '”' : clip.title}</strong>
            </label>
            <a href={data.url + '&t=' + Math.floor(clip.start)} target="_blank" rel="noreferrer">
              {timestamp(clip.start)} – {timestamp(clip.end)} ↗
            </a>
            {clip.hook && <div className="quick-payoff">
              {clip.hook.setup_at > clip.start && <span>Pengantar lelucon mulai pada {timestamp(clip.hook.setup_at)}</span>}
              <b>{clip.hook.laughter ? 'Indikasi tawa' : 'Perubahan arah'} · {timestamp(clip.hook.at)}</b>
              <span>{clip.hook.reaction}</span>
            </div>}
            <small>{clip.reasons.join(' · ')}</small>
            <details><summary>Baca kutipan dan rincian skor</summary>
              <p>{clip.text}</p>
              <small>{Object.entries(clip.potential.factors).filter(([, value]) => value > 0).map(([name, value]) => name + ' +' + value).join(' · ')}</small>
            </details>
          </div>)}
        </div>
        {data.local && <label className="quick-check"><input type="checkbox" checked={reuse} disabled={saving}
          onChange={e => setReuse(e.target.checked)} />Gunakan salinan lokal dari “{data.local.title}” tanpa mengunduh ulang</label>}
        <fieldset disabled={saving} className="quick-options">
          {!reuse && <label>Unduhan
            <select value={settings.max_resolution} onChange={e => change({ max_resolution: Number(e.target.value) })}>
              <option value="720">Standar · maks. 720p</option>
              <option value="480">Hemat data · maks. 480p</option>
            </select>
          </label>}
          <label>Tata letak
            <select value={settings.layout} onChange={e => change({ layout: e.target.value })}>
              <option value="portrait">Vertikal</option>
              <option value="screen">Layar utuh · tutorial</option>
              <option value="gaming">Gaming</option>
              <option value="split">Podcast dua sisi</option>
            </select>
          </label>
          <RenderOptions settings={settings} change={change} />
        </fieldset>
        {!reuse && settings.max_resolution === 480 && <p>Unduhan lebih kecil dapat mengurangi ketajaman wajah dan teks saat dipotong vertikal.</p>}
        {settings.layout === 'split' && <p>Cocok untuk dua orang dalam satu bingkai lebar. Sisi kiri di atas, sisi kanan di bawah.</p>}
        <div className="form-footer">
          <p>{reuse ? 'Video disalin dari proyek lama dengan kualitas yang sama.' : 'Video lengkap diunduh satu kali untuk render.'} Takarir dipakai tanpa Whisper. Tidak ada publikasi otomatis.</p>
          <button type="button" disabled={!ids.length || saving}
            onClick={() => onImport({ ticket: data.ticket, ids, ...settings, reuse_project: reuse ? data.local.id : null })}>
            {saving ? 'Menyimpan…' : 'Impor & render ' + ids.length + ' klip' +
              (data.clips[0].fixed_seconds ? ' × ' + data.clips[0].fixed_seconds + ' dtk' : '')}
          </button>
        </div>
      </>}
    </div>}
  </section>
}
