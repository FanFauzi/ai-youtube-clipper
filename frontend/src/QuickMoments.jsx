import { useEffect, useRef, useState } from 'react'
import axios from 'axios'
import { linkError, normalizeLink } from './videoLinkUtils'
import { byAudio, byRating, readHistory, reasons, updateRating } from './momentRatings'
import { PerformanceRanking, PerformanceEvidence } from './PerformanceRanking'
import { performanceOrder } from './performanceOrder'
import SubtitleOptions from './SubtitleOptions'
import { defaults } from './subtitleTemplates'
import BatchOptions from './BatchOptions'
import { cohortKey, fitPreferences, preferenceOrder, trainingProgress, trainingSignal } from './hookPreferences'
import { episodeKey } from './episodeEvaluation'
import { checkIntervals, prepareReview } from './reviewSamples'
import { HookReview, ReviewResults } from './HookReview'
import ClipPreview from './ClipPreview'
import ClipTiming from './ClipTiming'
import { maxBatch, ranks, renderPlan } from './batchPlan'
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

function TrainingStatus({ history, data }) {
  const mode = data.humor ? 'humor' : 'general'
  const { positive, negative, usable } = trainingProgress(history, data.training, mode, data.video)
  const advice = usable ? 'Bisa dipakai untuk episode lain dengan setelan yang sama.'
    : positive && negative ? 'Ciri kedua kelompok masih sama. Coba nilai klip dengan pembuka atau penutup berbeda.'
      : 'Nilai kedua jenis klip sesuai selera Anda agar pilihan bisa dibandingkan.'
  return <small role="status">Latihan episode ini · {positive} Cocok · {negative} Kurang cocok. {advice}</small>
}

function Rating({ value, change }) {
  const negative = Boolean(value && value !== 'yes')
  return <>
    <button type="button" aria-pressed={value === 'yes'}
      onClick={() => change(value === 'yes' ? null : 'yes')}>Cocok</button>
    <button type="button" aria-pressed={negative}
      onClick={() => change(negative ? null : 'no')}>Kurang cocok</button>
    {negative && <select aria-label="Alasan kurang cocok" value={value} onChange={e => change(e.target.value)}>
      <option value="no">Alasan · opsional</option>
      {Object.entries(reasons).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
    </select>}
  </>
}

export default function QuickMoments({ link, base, onImport, initialLayout, saving }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [duration, setDuration] = useState('30')
  const quality = duration === 'quality'
  const flexible = quality || duration.startsWith('flexible-')
  const target = quality ? 60 : Number(duration.split('-').at(-1))
  const [ids, setIds] = useState([])
  const [batch, setBatch] = useState({ economy: true, overrides: {} })
  const [reuse, setReuse] = useState(false)
  const [ranges, setRanges] = useState(false)
  const [playing, setPlaying] = useState(null)
  const [reviewing, setReviewing] = useState(false)
  const [editing, setEditing] = useState(false)
  const [history, setHistory] = useState(readHistory)
  const { ratings } = history
  const [saved, setSaved] = useState(true)
  const [compare, setCompare] = useState(false)
  const [preferRated, setPreferRated] = useState(false)
  const reviewed = data?.reviewReport?.results[data.humor ? 'humor' : 'general'].rows
  const report = data?.performance
  const ordered = performanceOrder(data?.clips || [], report?.scores)
  const audioOrder = byAudio(ordered, data?.audio, report?.scores)
  const displayed = data?.personal ? preferenceOrder(data.clips, data.profile)
    : data?.priority ? byRating(audioOrder, data.priority, data.video) : audioOrder
  const [settings, setSettings] = useState({ layout: initialLayout, ...defaults, max_resolution: 720 })
  const request = useRef(null)
  useEffect(() => () => request.current?.abort(), [])
  const change = fields => setSettings(old => ({ ...old, ...fields }))

  function rate(clip, value) {
    const signal = data.training && !clip.track
      ? trainingSignal(data.training, data.humor ? 'humor' : 'general', clip) : null
    const next = updateRating(ratings, data.video + ':' + clip.id, value, history.signals, signal)
    setHistory(next)
    setSaved(next.saved)
  }

  async function compareAudio() {
    if (data.audio) return setData({ ...data, audio: null })
    const audio = {}
    setReviewing(true)
    setError('')
    const controller = new AbortController()
    request.current = controller
    try {
      for (const clip of displayed.slice(0, 5)) {
        const result = await axios.post(base + '/moments/local/' + data.local.id + '/audio',
          { ticket: data.ticket, clip_id: clip.id }, { signal: controller.signal })
        audio[clip.id] = result.data
      }
      setData(old => old?.ticket === data.ticket ? { ...old, audio } : old)
    } catch (err) {
      if (!axios.isCancel(err)) setError('Pemeriksaan audio belum lengkap. Urutan dipertahankan.')
    } finally {
      setReviewing(false)
    }
  }

  function applyTiming(previous, { ticket, clip, track }) {
    setPlaying(null)
    setData(old => old?.ticket !== data.ticket ? old : ({ ...old, ticket, performance: null, audio: null, personal: false, profile: null,
      clips: old.clips.map(c => c.id === previous ? { ...clip, track } : c) }))
    setIds(old => old.map(id => id === previous ? clip.id : id))
    setBatch(old => {
      if (previous === clip.id) return old
      const overrides = { ...old.overrides }
      if (overrides[previous]) overrides[clip.id] = overrides[previous]
      delete overrides[previous]
      return { ...old, overrides }
    })
  }

  async function search(event) {
    event.preventDefault()
    const fields = new FormData(event.currentTarget)
    const controller = new AbortController()
    request.current = controller
    setBusy(true)
    setData(null)
    setPlaying(null)
    setBatch(old => ({ ...old, overrides: {} }))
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
      const query = {
        source_url: normalizeLink(link), seconds: target,
        duration_mode: quality ? 'quality' : flexible ? 'flexible' : 'fixed', refine_hooks: fields.has('refine_hooks'),
        start, end, topic: fields.get('topic'), hook: quality ? 'general' : fields.get('hook'), srt,
      }
      const preview = async hook => (await axios.post(base + '/moments/preview', { ...query, hook },
        { signal: controller.signal })).data
      const primary = await preview(query.hook)
      const video = new URL(primary.url).searchParams.get('v')
      const clips = preferRated ? byRating(primary.clips, ratings, video) : primary.clips
      const fixedSeconds = flexible ? null : target
      checkIntervals(clips, fixedSeconds, quality)
      if (quality && !primary.editorial) throw Error('Backend belum mendukung model klip 60–120 detik.')
      let review = null
      if (fields.has('compare_hooks')) {
        try {
          const other = await preview(primary.humor ? 'general' : 'humor')
          const comparison = prepareReview(primary, other, query)
          const independent = fields.has('independent')
          comparison.episode = independent ? { independent, key: await episodeKey(video) } : { independent }
          if (comparison.samples.length) review = comparison
          else setError('Kedua fokus belum menemukan kandidat untuk dinilai.')
        } catch (err) {
          if (axios.isCancel(err)) throw err
          setError('Perbandingan tidak tersedia. Hasil pencarian utama tetap bisa digunakan.')
        }
      }
      const setup = { seconds: target, duration_mode: query.duration_mode, refine_hooks: query.refine_hooks }
      const profile = quality || preferRated ? null : fitPreferences(history, cohortKey(setup),
        primary.humor ? 'humor' : 'general', new Set([video]))
      setData({ ...primary, review, video, clips, profile, personal: false,
        training: quality || fields.has('independent') ? null : setup, refined: fields.has('refine_hooks'), priority: preferRated ? ratings : null,
        fixedSeconds, requestedEnd: end, elapsed: ((performance.now() - before) / 1000).toFixed(1) })
      setReuse(Boolean(primary.local))
      setRanges(false)
      setIds(clips.filter(clip => !clip.hook?.inferred).slice(0, Number(fields.get('count'))).map(clip => clip.id))
    } catch (err) {
      const detail = err.response?.data?.detail
      if (quality && Array.isArray(detail) && detail.some(item => item.loc?.includes('duration_mode'))) {
        setError('Backend belum mengenali mode 60–120 detik. Mulai ulang backend setelah antrean selesai.')
      } else if (!axios.isCancel(err)) setError(axios.isAxiosError(err) ? linkError(err) : err.message)
    } finally {
      setBusy(false)
    }
  }

  return <section className="quick-panel" aria-label="Cari momen cepat">
    <p>Cari dari takarir sebelum mengunduh video. Pilih impor biasa untuk transkripsi Whisper.</p>
    <form onSubmit={search} onChange={() => { setData(null); setError('') }}>
      <fieldset disabled={busy || saving || reviewing || editing || !!data?.review}>
        <label className="quick-topic">Kata kunci
          <input name="topic" placeholder="Contoh: momen lucu, tips, subtitle" maxLength={100} />
        </label>
        <label>Durasi klip
          <select name="duration" value={duration} onChange={e => setDuration(e.target.value)}>
            <option value="quality">Hook dan konteks · 60–120 detik (uji coba)</option>
            <optgroup label="Durasi tetap">
              {[15, 30, 60].map(n => <option key={n} value={n}>Tepat {n} detik</option>)}
            </optgroup>
            <optgroup label="Mengikuti dialog · durasi bervariasi">
              <option value="flexible-15">Fleksibel · pendek</option>
              <option value="flexible-30">Fleksibel · sedang</option>
              <option value="flexible-60">Fleksibel · panjang</option>
            </optgroup>
          </select>
        </label>
        <label>Pilih teratas
          <select name="count" defaultValue="3">{ranks(maxBatch).map(n => <option key={n} value={n}>{n} klip</option>)}</select>
        </label>
        {!quality && <label className="quick-topic">Fokus pembuka
          <select name="hook" defaultValue="auto">
            <option value="auto">Otomatis dari kata kunci</option>
            <option value="humor">Humor · konteks dan punchline</option>
            <option value="general">Umum</option>
          </select>
        </label>}
        <details className="quick-advanced">
          <summary>Opsi pencarian · waktu, SRT dan uji pembuka</summary>
          <div className="quick-extra">
        <label>Mulai<input name="start" placeholder="00:00" maxLength={8} /></label>
        <label>Sampai<input name="end" placeholder="Akhir" maxLength={8} /></label>
        <label className="quick-file">SRT sendiri · opsional<input name="srt" type="file" accept=".srt" /></label>
        {!quality && <label className="quick-check quick-topic"><input name="refine_hooks" type="checkbox" />
          Utamakan batas dialog dan variasi topik · uji coba</label>}
        <label className="quick-check quick-topic"><input type="checkbox" checked={preferRated}
          onChange={e => setPreferRated(e.target.checked)} />Dahulukan klip yang saya nilai cocok</label>
        {!quality && <><label className="quick-check quick-topic"><input name="compare_hooks" type="checkbox" checked={compare} onChange={e => setCompare(e.target.checked)} />
          Uji Umum dan Humor tanpa melihat skor</label>
        <p className="quick-topic">Dua pencarian pada takarir yang sama. Nilai hingga lima klip per fokus.
          Hanya fokus pilihan Anda yang masuk daftar render.</p>
        {compare && <>
          <label className="quick-check quick-topic"><input name="independent" type="checkbox" />
            Uji independen · episode ini belum dipakai untuk pengembangan</label>
          <p className="quick-topic">Centang sebelum menilai untuk menyertakan kode episode dalam laporan.
            Kode yang sama membantu mengenali video yang diuji berulang.</p>
        </>}
        </>}
          </div>
        </details>
      </fieldset>
      {quality ? <p>Model lokal menilai pembuka 3 detik, emosi atau manfaat, serta keutuhan cerita dari takarir.
        Durasi mengikuti dialog dalam 60–120 detik. Periksa ekspresi dan penutup di video asli.</p> :
      <p className={flexible ? 'quick-warning' : undefined}>{flexible
        ? 'Fleksibel mengikuti dialog. ' + target + ' detik hanya acuan pencarian. Lelucon dapat berakhir jauh lebih cepat.'
        : 'Setiap klip akan berdurasi tepat ' + target + ' detik, termasuk pada fokus Humor. Dialog bisa terpotong.'}
        {' '}Kata “lucu” mengaktifkan fokus humor.</p>}
      <div className="form-footer">
        <p>Gunakan video yang boleh Anda proses. Batas 2 jam dan 500 MB. Waktu boleh diisi dalam menit:detik.</p>
        {busy ? <button type="button" onClick={() => request.current?.abort()}>Batalkan</button> :
          <button type="submit" disabled={saving || reviewing || editing || !!data?.review}>Cari momen</button>}
      </div>
    </form>
    {busy && <p role="status">Membaca takarir dan menilai kandidat…</p>}
    {error && <p className="error-banner" role="alert">{error}</p>}
    {data?.review && <HookReview review={data.review} url={data.url}
      local={data.local && base + '/moments/local/' + data.local.id + '/video?video_id=' + data.video}
      onFinish={reviewReport => setData({ ...data, review: null, reviewReport })} />}
    {data && !data.review && <div className="quick-results">
      {data.reviewReport && <ReviewResults report={data.reviewReport} />}
      <strong role="status">{data.clips.length} kandidat · {data.elapsed} dtk · {data.source}
        {data.cached && (data.ranked_cached ? ' · hasil tersimpan' : ' · takarir tersimpan')}</strong>
      {data.source === 'SRT' && <p className={data.requestedEnd > data.duration ? 'quick-warning' : undefined}>
        SRT berakhir pada {timestamp(data.duration)}.
        {data.requestedEnd > data.duration && <> Bagian setelahnya hingga {timestamp(data.requestedEnd)} belum dicari.
          Gunakan SRT lengkap, kosongkan pilihan SRT untuk mencoba takarir YouTube, atau pilih impor biasa dengan Whisper.</>}
      </p>}
      {data.editorial && <p>Uji coba dengan label usulan. Skor membantu memilih klip dan belum mengukur retensi.
        Untuk Facebook Reels, pilih klip maksimal 90 detik.</p>}
      {data.humor && (data.clips[0]?.hook?.inferred
        ? <p className="quick-warning">Belum ada kandidat humor yang kuat. Berikut percakapan dengan perubahan arah
          tanpa penanda tawa. Tinjau konteks dan punchline, lalu centang klip yang cocok.</p>
        : <p>Fokus humor · Kandidat memerlukan pengantar dan indikasi tawa atau perubahan arah cerita.
          Periksa dialog aslinya melalui tautan waktu. Tanda tawa bisa keliru.</p>)}
      {data.clips.length === 0 ? <p>{data.humor
        ? data.refined
          ? 'Belum ada lelucon dengan konteks yang cukup. Coba perluas rentang, longgarkan kata kunci, atau pilih fokus Umum.'
          : 'Centang “Utamakan batas dialog dan variasi topik” lalu cari lagi untuk memeriksa percakapan tanpa penanda tawa.'
        : 'Belum ada momen yang sesuai. Coba kata lain, rentang lebih panjang, atau durasi lebih pendek.'}</p> : <>
        <p>Skor menilai teks. Urutan juga mempertimbangkan kata kunci dan opsi pencarian. Pilih hingga 10 dari maksimal 30 klip.</p>
        {data.profile && <details className="perf-rank">
          <summary>Urutan pribadi · {data.personal ? 'Aktif' : 'Uji coba'}</summary>
          <p>Belajar dari pasangan Cocok dan Kurang cocok di episode lain dengan fokus, durasi dan batas dialog yang sama.
            Hanya lima teratas yang dibandingkan. Skor asli, waktu dan centang render tetap.</p>
          {data.profile.active ? <>
            <p>{data.profile.episodes} episode latihan · {data.profile.pairs} pasangan. Klip pilihan Anda
              memiliki ciri berikut · {data.profile.traits.join(', ')}.</p>
            <div className="perf-actions">
              <button type="button" disabled={saving || reviewing || editing || !!report || !!data.audio}
                onClick={() => setData({ ...data, personal: !data.personal })}>
                {data.personal ? 'Pulihkan urutan awal' : 'Coba urutan pribadi'}
              </button>
            </div>
            {(report || data.audio) && <small>Pulihkan urutan awal dari performa atau audio terlebih dahulu.</small>}
          </> : <small>Belum ada perbedaan yang bisa dipelajari. Nilai minimal satu klip Cocok dan satu Kurang cocok
            di episode latihan yang sama, lalu cari episode lain.</small>}
        </details>}
        <PerformanceRanking key={data.ticket} base={base} query={{ ticket: data.ticket }}
          disabled={saving || reviewing || editing || data.personal} report={report}
          setReport={value => setData(old => old?.ticket === data.ticket ? { ...old, performance: value, audio: null, personal: false } : old)} />
        {data.local && data.clips[0].timing && <div className="quick-actions">
          <button type="button" disabled={saving || reviewing || editing || data.personal} onClick={compareAudio}>
            {reviewing ? 'Memeriksa suara…' : data.audio ? 'Pulihkan urutan sebelum audio' : 'Bandingkan audio 5 teratas'}
          </button>
          <small>Jeda, suara pembuka dan kenaikan volume di sekitar reaksi membantu membedakan skor berdekatan.
            Pilihan render dan waktu tetap.</small>
        </div>}
        <div className="quick-actions">
          {data.training ? <TrainingStatus data={data} history={history} />
            : <small>Penilaian di sini hanya berlaku untuk rentang yang sama.</small>}
          <small>Maksimal 100 penilaian tersimpan di peramban ini.</small>
          {Object.keys(ratings).length > 0 && <button type="button" onClick={() => {
            if (!window.confirm('Hapus semua penilaian klip di peramban ini?')) return
            const next = updateRating({}, null, null)
            setHistory(next)
            setData({ ...data, personal: false, profile: null, priority: null })
            setSaved(next.saved)
          }}>Hapus semua penilaian</button>}
        </div>
        {!saved && <p className="quick-warning" role="alert">Penyimpanan peramban gagal. Perubahan hanya berlaku sementara.</p>}
        <div className="quick-list">
          {displayed.map((clip, index) => <div key={clip.id} className="quick-item">
            <label><input type="checkbox" checked={ids.includes(clip.id)}
              disabled={saving || (ids.length >= maxBatch && !ids.includes(clip.id))}
              onChange={e => setIds(e.target.checked ? [...ids, clip.id] : ids.filter(id => id !== clip.id))} />
              <b>#{index+1} · {report?.scores[clip.id]?.score ?? clip.potential.score}/100 · {Number((clip.end - clip.start).toFixed(3))} dtk</b>
              <strong>{clip.intro ? '“' + clip.intro + '”' : clip.title}</strong>
            </label>
            <a href={data.url + '&t=' + Math.floor(clip.start)} target="_blank" rel="noreferrer">
              {timestamp(clip.start)} – {timestamp(clip.end)} ↗
            </a>
            <small>{clip.editorial ? (clip.intro ? 'Perkiraan 3 detik pertama dari takarir' : 'Periksa pembuka setelah perubahan waktu')
              : clip.intro ? 'Takarir pada 5 detik pertama' : 'Tidak ada takarir pada 5 detik pertama'}</small>
            {data.personal && index < 5 && <small>Urutan pribadi · posisi awal #{data.clips.indexOf(clip) + 1}</small>}
            {reviewed?.some(row => row.interval_ms === clip.id && row.passed) &&
              <small><b>Layak menurut uji Anda · 4/4</b></small>}
            <PerformanceEvidence result={report?.scores[clip.id]} />
            {clip.hook && <div className="quick-payoff">
              {clip.hook.setup_at > clip.start && <span>Pengantar · {timestamp(clip.hook.setup_at)} · {clip.hook.opening}</span>}
              <b>{clip.hook.inferred ? 'Kontras dialog · perlu ditinjau' : clip.hook.laughter ? 'Indikasi tawa' : 'Perubahan arah'} · {timestamp(clip.hook.at)}</b>
              <span>{clip.hook.reaction}</span>
              {clip.end - clip.hook.payoff_end >= 20 && <small className="quick-warning">
                Masih ada {Math.round(clip.end - clip.hook.payoff_end)} detik setelah bagian ini. Periksa penutup klip.
              </small>}
            </div>}
            {clip.hook?.topic_change && <small className="quick-warning">Topik mungkin berganti setelah reaksi.</small>}
            {clip.closing && <small>Takarir yang selesai dalam 5 detik terakhir · “{clip.closing}”</small>}
            {clip.cuts_caption && <small className="quick-warning">Akhir klip berada di tengah takarir. Periksa penutupnya.</small>}
            {clip.track && <small>Waktu diterapkan · subtitle {clip.subtitle_ms} ms
              {data.local && ' · periksa dengan Putar pembuka atau Putar penutup'}</small>}
            {data.audio?.[clip.id] && <small>Penyesuaian urutan dari audio · {data.audio[clip.id].points} poin
              {data.audio[clip.id].reaction_rise && ' · volume naik di sekitar reaksi'}</small>}
            {clip.timing && <ClipTiming key={data.ticket} base={base} clip={clip} data={data}
              saving={saving || reviewing || editing} lock={setEditing} apply={result => applyTiming(clip.id, result)} />}
            <small>{clip.reasons.join(' · ')}</small>
            <div className="quick-actions">
              {data.local ? ['pembuka', 'penutup'].map(part => {
                const active = playing?.id === clip.id && playing.part === part
                return <button key={part} type="button" aria-expanded={active}
                  onClick={() => setPlaying(active ? null : { id: clip.id, part })}>
                  {active ? 'Tutup ' + part : 'Putar ' + part + ' · 5 dtk'}</button>
              }) : <a href={data.url + '&t=' + Math.floor(Math.max(clip.start, clip.end - 5))}
                target="_blank" rel="noreferrer">Cek penutup di YouTube ↗</a>}
              <Rating value={ratings[data.video + ':' + clip.id]} change={value => rate(clip, value)} />
            </div>
            {playing?.id === clip.id && data.local &&
              <ClipPreview key={playing.part} clip={clip} closing={playing.part === 'penutup'}
                src={base + '/moments/local/' + data.local.id + '/video?video_id=' + data.video} />}
            <details><summary>Baca kutipan dan rincian skor</summary>
              <p>{clip.text}</p>
              <small>{Object.entries(clip.potential.factors).filter(([, value]) => value > 0).map(([name, value]) => name + ' +' + value).join(' · ')}</small>
            </details>
          </div>)}
        </div>
        {data.local && <label className="quick-check"><input type="checkbox" checked={reuse} disabled={saving}
          onChange={e => setReuse(e.target.checked)} />Gunakan salinan lokal dari “{data.local.title}” tanpa mengunduh ulang</label>}
        {!reuse && data.clips[0].timing && <label className="quick-check"><input type="checkbox" checked={ranges} disabled={saving}
          onChange={e => setRanges(e.target.checked)} />Coba unduh rentang klip terpilih saja · uji coba</label>}
        {!reuse && ranges && <p>Proyek sebagian hanya bisa meninjau dan merender ulang rentang terpilih.
          Transkripsi dan analisis ulang memerlukan video lengkap. Jika pengambilan sebagian tidak didukung
          atau rentang terlalu luas, aplikasi akan mencoba unduhan penuh.</p>}
        <details className="studio-fold">
          <summary>Pengaturan render · tata letak, subtitle dan efek</summary>
        <fieldset disabled={saving} className="quick-options">
          {!reuse && <label>Unduhan
            <select value={settings.max_resolution} onChange={e => change({ max_resolution: Number(e.target.value) })}>
              <option value="720">Standar · maks. 720p</option>
              <option value="480">Hemat data · maks. 480p</option>
              <option value="1080">Detail tinggi · maks. 1080p</option>
            </select>
          </label>}
          <label>Tata letak
            <select value={settings.layout} onChange={e => {
              const layout = e.target.value
              if (['screen', 'split'].includes(layout) && batch.effects?.zoom === 'auto') {
                setBatch(old => ({ ...old, effects: { ...old.effects, zoom: 'off' } }))
              }
              change({ layout })
            }}>
              <option value="portrait">Vertikal</option>
              <option value="screen">Layar utuh · tutorial</option>
              <option value="gaming">Gaming</option>
              <option value="split">Podcast dua sisi</option>
            </select>
          </label>
          <SubtitleOptions settings={settings} change={change} />
          <BatchOptions items={ids.map(id => {
            const clip = data.clips.find(c => c.id === id)
            return { id, label: timestamp(clip.start) + ' – ' + timestamp(clip.end) }
          })} captions={settings} layout={settings.layout} {...batch} change={fields => setBatch(old => ({ ...old, ...fields }))} />
        </fieldset>
        {!reuse && settings.max_resolution === 1080 && <p>Unduhan dapat lebih lama. Jika 1080p tidak tersedia atau melebihi batas ukuran, aplikasi mencari versi lebih kecil.</p>}
        {!reuse && batch.resolution === 1080 && settings.max_resolution < 1080 &&
          <p>Unduhan dibatasi hingga {settings.max_resolution}p. Pilih maksimal 1080p di Unduhan untuk mencari sumber yang lebih tajam.</p>}
        {!reuse && settings.max_resolution === 480 && <p>Unduhan lebih kecil dapat mengurangi ketajaman wajah dan teks saat dipotong vertikal.</p>}
        {settings.layout === 'split' && <p>Cocok untuk dua orang dalam satu bingkai lebar. Sisi kiri di atas, sisi kanan di bawah.</p>}
        </details>
        <div className="form-footer">
          <p>{reuse ? 'Video disalin dari proyek lama dengan kualitas yang sama.' : ranges ? 'Rentang berdekatan digabungkan.' : 'Video lengkap diunduh satu kali untuk render.'} Takarir dipakai tanpa Whisper. Tidak ada publikasi otomatis.</p>
          <button type="button" disabled={!ids.length || saving || editing || reviewing}
            onClick={() => onImport({ ticket: data.ticket, ids, fixed_seconds: data.fixedSeconds, ...settings, reuse_project: reuse ? data.local.id : null,
              ...(!reuse && ranges && { ranges_only: true }),
              render_plan: renderPlan(ids, batch.overrides, batch.economy, batch.resolution, batch.effects) })}>
            {saving ? 'Menyimpan…' : 'Impor & render ' + ids.length + ' klip' +
              (data.editorial ? ' · 60–120 dtk' : data.fixedSeconds ? ' × ' + data.fixedSeconds + ' dtk' : ' · fleksibel')}
          </button>
        </div>
      </>}
    </div>}
  </section>
}
