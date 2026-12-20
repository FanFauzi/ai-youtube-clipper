import { useCallback, useEffect, useRef, useState } from 'react'
import axios from 'axios'
import SocialLogin from './SocialLogin'
import { Calendar, Insights } from './SocialReports'
import UploadDetails from './UploadDetails'
import { socialContent, socialDraft, sourceRender, validateCopy } from './uploadCopy'
import './SocialPage.css'

const channels = {
  youtube: { name: 'YouTube', mode: 'Video channel', scope: 'youtube.upload dan youtube.readonly',
    help: 'https://developers.google.com/youtube/v3/guides/authentication' },
  facebook: { name: 'Facebook', mode: 'Reels Halaman · Publik', scope: 'pages_show_list untuk menautkan Halaman',
    help: 'https://developers.facebook.com/docs/video-api/guides/reels-publishing/' },
  tiktok: { name: 'TikTok', mode: 'Kotak masuk kreator', scope: 'user.info.basic, video.upload dan video.list',
    help: 'https://developers.tiktok.com/doc/content-posting-api-get-started-upload-content' },
}
const labels = {
  draft: 'Draf', queued: 'Terjadwal', sending: 'Mengirim', finished: 'Riwayat', waiting: 'Antre',
  failed: 'Gagal', published: 'Terbit', private: 'Pribadi', unlisted: 'Tidak publik', public: 'Publik',
  posted: 'Diposting di TikTok', processing: 'Diproses platform', inbox: 'Lanjutkan di TikTok',
  uncertain: 'Periksa di platform', rejected: 'Ditolak platform',
}
const config = { headers: { 'X-Clipforge': 'social' } }
const dateText = value => new Date(value * 1000).toLocaleString('id-ID', { dateStyle: 'medium', timeStyle: 'short' })

function Brand({ platform }) {
  return <svg className={'sm-brand ' + platform} viewBox="0 0 24 24" aria-hidden="true">
    {platform === 'youtube' && <><rect x="1" y="4" width="22" height="16" rx="5" fill="#ff303e" /><path fill="white" d="M10 8l7 4-7 4z" /></>}
    {platform === 'facebook' && <><circle cx="12" cy="12" r="11" fill="#2879ee" /><path fill="white" d="M10 23v-9H7v-4h3V8q0-6 7-5v4q-3-.4-3 2v1h3l-.5 4H14v9z" /></>}
    {platform === 'tiktok' && <path d="M13 2h3a6 6 0 0 0 6 5v4a9 9 0 0 1-6-2v7a7 7 0 1 1-8-7v4a3 3 0 1 0 4 3V2z" fill="white" />}
  </svg>
}

function Accounts({ accounts, run, base, busy, settings }) {
  const [selected, select] = useState('')
  function connect(e) {
    e.preventDefault()
    const input = e.currentTarget.elements.token
    const token = input.value.trim()
    input.value = ''
    run(async () => {
      await axios.put(base + '/accounts/' + selected, { token }, config)
      select('')
    }, 'Akun terverifikasi untuk sesi backend ini.')
  }
  return <section aria-label="Akun tujuan">
    <div className="sm-accounts">
      {Object.entries(channels).map(([key, info]) => <button type="button" key={key}
        title={(accounts[key] ? 'Kelola ' : 'Hubungkan ') + info.name}
        aria-expanded={selected === key} onClick={() => select(key === selected ? '' : key)}>
        <Brand platform={key} /><span><strong>{info.name}</strong>
          <small>{accounts[key]?.expired ? 'Hubungkan ulang' : accounts[key]?.name || info.mode}</small>
          {!accounts[key] && <span className="sm-link-account">Hubungkan Akun</span>}</span>
        <b>{accounts[key]?.expired ? '!' : accounts[key] ? '✓' : '+'}</b>
      </button>)}
    </div>
    {selected && <form key={selected} className="sm-connect" onSubmit={connect}>
      <div><strong>{accounts[selected] ? 'Kelola ' : 'Hubungkan '}{channels[selected].name}</strong>
        {!(selected === 'facebook' && accounts.facebook?.oauth) &&
          <p>Izin yang diperlukan meliputi {channels[selected].scope}. <a target="_blank" rel="noreferrer" href={channels[selected].help}>Panduan API ↗</a></p>}
      </div>
      <SocialLogin base={base} platform={selected} account={accounts[selected]} settings={settings} busy={busy} run={run} />
      <details><summary>Gunakan token manual untuk sesi ini</summary>
      <p>Token manual menggantikan koneksi OAuth dan tidak diperbarui otomatis. Jangan masukkan kata sandi.</p>
      <div className="sm-row">
        <input type="password" name="token" aria-label="Token akses OAuth" placeholder="Token akses OAuth" required autoComplete="off" />
        <button disabled={busy}>Verifikasi akun</button>
      </div></details>
    </form>}
  </section>
}

function confirmDestinations(targets, accounts, title, visibility, due) {
  const summary = targets.map(p => channels[p].name + ' · ' + accounts[p].name + ' · ' +
    (p === 'youtube' ? labels[visibility] : channels[p].mode))
  return window.confirm([due ? 'Jadwalkan pada ' + dateText(due) + '?' : 'Kirim video sekarang?',
    title, '', ...summary, '', 'Saya berhak membagikan video dan audio ini.'].join('\n'))
}

function plannedTime(post, planned) {
  if (post.due) {
    const date = new Date(post.due * 1000)
    return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16)
  }
  if (!planned) return ''
  return planned + (new Date(planned + 'T18:00') > new Date() ? 'T18:00' : 'T23:59')
}

function Editor({ post, base, uploadUrl, accounts, run, close, busy, planned }) {
  const [content, setContent] = useState(() => socialDraft(post.content))
  const [upload, setUpload] = useState({})
  const [revision, setRevision] = useState(post.revision)
  const [schedule, setSchedule] = useState(() => plannedTime(post, planned))
  const [missing, setMissing] = useState(false)
  useEffect(() => {
    if (!uploadUrl) return
    const controller = new AbortController()
    axios.get(uploadUrl, { signal: controller.signal })
      .then(({ data }) => setUpload(data))
      .catch(e => { if (!axios.isCancel(e)) setUpload({ unavailable: true }) })
    return () => controller.abort()
  }, [uploadUrl])

  const url = base + '/posts/' + post.id
  const targets = content.targets
  const disconnected = targets.some(key => !accounts[key] || accounts[key].expired)
  const needsPermission = targets.some(key => accounts[key]?.can_publish === false)
  const stale = revision !== post.revision
  const due = schedule ? new Date(schedule).getTime() / 1000 : null
  const problem = validateCopy(content)
  const invalid = stale || !!problem || !content.title.trim() || !targets.length || disconnected || needsPermission || missing ||
    (targets.includes('youtube') && content.kids === null)
  function edit(fields) {
    setContent(old => ({ ...old, ...fields }))
  }
  function change(key, value) {
    edit({ [key]: value })
  }
  function save(send) {
    if (send && due && due <= Date.now() / 1000) return window.alert('Pilih waktu yang akan datang.')
    if (send && !confirmDestinations(targets, accounts, content.title, content.visibility, due)) return
    run(async () => {
      const { data } = await axios.put(url, { content: socialContent(content), revision, planned: due }, config)
      setRevision(data.revision)
      setContent(socialDraft(data.content))
      if (send) {
        await axios.post(url + '/send', { revision: data.revision, due, confirmed: true,
          destinations: Object.fromEntries(targets.map(p => [p, accounts[p].id])) }, config)
        close()
      }
    }, send ? (due ? 'Jadwal disimpan.' : 'Video masuk antrean pengiriman.') : 'Draf disimpan.')
  }
  return <section className="sm-panel sm-editor">
    <div className="sm-row"><h2>Edit postingan</h2>
      <button type="button" disabled={busy} onClick={() => {
        const saved = JSON.stringify(socialDraft(post.content)) === JSON.stringify(content) && schedule === plannedTime(post, '')
        if (saved || window.confirm('Tutup tanpa menyimpan perubahan?')) close()
      }}>Tutup</button>
    </div>
    <div className="sm-compose">
      <div className="sm-preview">
        <video key={url} src={url + '/video'} controls playsInline preload="metadata" onError={() => setMissing(true)} />
        <small>{missing ? 'Video tidak tersedia.' : post.source}</small>
      </div>
      <fieldset disabled={busy}>
        <div className="publish-copy">
          <h3>Detail video</h3>
          {upload.unavailable && <p className="sm-warn">Saran proyek gagal dimuat. Teks postingan tetap bisa diedit.</p>}
          <UploadDetails draft={content} data={upload} edit={edit} saved={revision} fromProject />
          {problem && <p className="sm-warn" role="alert">{problem}</p>}
        </div>
        <div className="sm-row sm-targets">{Object.keys(channels).map(key => <button type="button" key={key}
          aria-pressed={targets.includes(key)}
          onClick={() => change('targets', targets.includes(key) ? targets.filter(t => t !== key) : [...targets, key])}>
          <Brand platform={key} />{channels[key].name}{targets.includes(key) && ' ✓'}
        </button>)}</div>
        {disconnected && <p className="sm-warn">Hubungkan akun tujuan di atas sebelum mengirim. Draf tetap bisa disimpan.</p>}
        {needsPermission && <p className="sm-warn">Untuk mengirim ke Facebook, buka kartu Facebook dan hubungkan ulang dengan akses Terbitkan Reels.</p>}
        {stale && !busy && <p className="sm-warn">Draf berubah di tempat lain. Salin perubahan yang ingin dipertahankan, lalu tutup dan buka kembali draf.</p>}
        {targets.includes('youtube') && <>
          <div className="sm-fields">
            <label>Visibilitas YouTube<select value={content.visibility} onChange={e => change('visibility', e.target.value)}>
              <option value="private">Pribadi</option><option value="unlisted">Tidak publik</option><option value="public">Publik</option>
            </select></label>
            <label>Penonton YouTube<select value={content.kids === null ? '' : String(content.kids)}
              onChange={e => change('kids', e.target.value === '' ? null : e.target.value === 'true')}>
              <option value="">Pilih penonton</option><option value="false">Bukan untuk anak-anak</option><option value="true">Untuk anak-anak</option>
            </select></label>
          </div>
        </>}
        {targets.includes('facebook') && <p>Reels akan diterbitkan secara <strong>publik</strong> di Halaman Facebook. Gunakan video 9:16 berdurasi 3–90 detik.</p>}
        {targets.includes('tiktok') && <p>Hanya video dikirim ke kotak masuk TikTok. Buka notifikasi TikTok untuk menambahkan teks dan menerbitkan. Dengan memposting, Anda menyetujui <a href="https://www.tiktok.com/legal/page/global/music-usage-confirmation/en" target="_blank" rel="noreferrer">konfirmasi penggunaan musik TikTok</a>.</p>}
        <label>Jadwal lokal · kosongkan untuk langsung kirim<input type="datetime-local" value={schedule} onChange={e => setSchedule(e.target.value)} /></label>
        {schedule && <p>Simpan draf untuk mencatat rencana di kalender. Klik Jadwalkan untuk mengaktifkan pengiriman dan biarkan backend tetap aktif.</p>}
        <div className="sm-row">
          <button disabled={stale || !!problem} onClick={() => save(false)}>Simpan draf</button>
          <button className="sm-primary" disabled={invalid} onClick={() => save(true)}>
            {due ? 'Jadwalkan' : 'Kirim sekarang'} {targets.length > 0 && '· ' + targets.length + ' tujuan'}</button>
        </div>
      </fieldset>
    </div>
  </section>
}

function PostRow({ post, base, accounts, open, run, busy }) {
  const url = base + '/posts/' + post.id
  const revision = '?revision=' + post.revision
  const results = Object.entries(post.deliveries)
  const failed = results.filter(([,item]) => item.state === 'failed').map(([p]) => p)
  const retry = () => {
    if (confirmDestinations(failed, accounts, post.content.title, post.content.visibility)) {
      run(() => axios.post(url + '/send', { confirmed: true, revision: post.revision,
        destinations: Object.fromEntries(failed.map(p => [p, accounts[p].id])) }, config), 'Tujuan yang gagal masuk antrean.')
    }
  }
  return <article className="sm-post" id={'post-' + post.id}>
    <div className="sm-row">
      <strong>{post.content.title || post.source}</strong>
      <small>{labels[post.state]} · {post.state === 'draft' && post.due ? 'Rencana ' : ''}{dateText(post.due || post.updated)}</small>
    </div>
    <div className="sm-row sm-badges">
      {post.content.targets.map(key => {
        const item = post.deliveries[key]
        return <span key={key} className={'sm-badge ' + (item?.state || '')}>
          <Brand platform={key} /> {channels[key].name} {item && '· ' + item.name + ' · ' + labels[item.state]}
          {item?.message && ' · ' + item.message}
          {item?.remote && key === 'youtube' && <a href={'https://youtu.be/' + encodeURIComponent(item.remote)} target="_blank" rel="noreferrer">Buka ↗</a>}
          {item?.remote && key === 'facebook' && <a href={'https://www.facebook.com/reel/' + encodeURIComponent(item.remote)} target="_blank" rel="noreferrer">Buka ↗</a>}
        </span>
      })}
    </div>
    <details><summary>Detail postingan</summary><p>{post.source}</p><p className="sm-caption">{post.content.caption}</p>
      {results.map(([key, item]) => item.remote && <small key={key}>{channels[key].name} · ID {item.remote}</small>)}
    </details>
    <fieldset disabled={busy} className="sm-row sm-actions">
      {post.state === 'draft' && <button onClick={() => open(post.id)}>Edit draf</button>}
      {post.state === 'queued' && <button onClick={() => run(() => axios.post(url + '/cancel' + revision, {}, config), 'Jadwal dibatalkan. Video kembali ke draf.')}>Batalkan jadwal</button>}
      {post.state === 'finished' && results.some(([,d]) => ['processing', 'inbox'].includes(d.state)) &&
        <button onClick={() => run(() => axios.post(url + '/check', {}, config), 'Status diperiksa.')}>Periksa status</button>}
      {post.state === 'finished' && failed.length > 0 &&
        <button disabled={failed.some(p => !accounts[p] || accounts[p].expired || accounts[p].can_publish === false)} onClick={retry}>Coba lagi · {failed.length} gagal</button>}
      {post.content.caption && <button onClick={() => run(() => navigator.clipboard.writeText(post.content.caption), 'Deskripsi disalin.')}>Salin deskripsi</button>}
      {['draft', 'finished'].includes(post.state) && <button className="sm-delete" onClick={() => {
        if (window.confirm('Hapus catatan dan salinan MP4 lokal postingan ini? Klip proyek dan postingan di platform tetap ada.')) {
          run(() => axios.delete(url + revision, config), 'Catatan lokal dihapus.')
        }
      }}>Hapus lokal</button>}
    </fieldset>
  </article>
}

export default function SocialPage({ api }) {
  const base = api + '/api/v1/social'
  const [data, setData] = useState({ clips: [], posts: [], accounts: {}, loading: true })
  const [active, setActive] = useState(null)
  const [clip, setClip] = useState('')
  const [filter, setFilter] = useState('')
  const [tab, setTab] = useState('posts')
  const [planned, setPlanned] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const upload = useRef(null)
  const latest = useRef(0)
  const reload = useCallback(async () => {
    const request = ++latest.current
    const response = await axios.get(base)
    if (request === latest.current) setData(response.data)
  }, [base])
  const running = data.posts.some(p => ['queued', 'sending'].includes(p.state))
  useEffect(() => {
    const refresh = () => reload().catch(() => setError('Daftar postingan gagal dimuat. Periksa backend.'))
    refresh()
    const timer = running && setInterval(refresh, 4000)
    return () => clearInterval(timer)
  }, [reload, running])

  async function run(action, message) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await action()
      await reload()
      setNotice(message)
    } catch (e) {
      const detail = e.response?.data?.detail
      setError(typeof detail === 'string' ? detail : 'Permintaan gagal. Periksa isian, koneksi, dan status postingan.')
      await reload().catch(() => {})
    } finally {
      setBusy(false)
    }
  }
  function create(file) {
    const form = new FormData()
    if (file) form.append('file', file)
    run(async () => {
      const result = await axios.post(file ? base + '/files' : base + '/clips/' + clip, file ? form : {}, config)
      setActive(result.data.id)
      setFilter('')
    }, 'Draf baru siap diedit.')
  }
  const post = data.posts.find(p => p.id === active && p.state === 'draft')
  const renderId = post && sourceRender(post, data.clips)
  const shown = data.posts.filter(p => !filter || p.state === filter)
  return <div className="content social">
    <div className="page-heading"><div><div className="eyebrow">PUBLIKASI</div>
      <h1>Media sosial<span>.</span></h1><p>Siapkan satu video, pilih tujuan, lalu pantau setiap kiriman.</p></div>
      <div className="project-count"><strong>{Object.keys(data.accounts).length}/3</strong><span>AKUN TERHUBUNG</span></div>
    </div>
    <Accounts base={base} accounts={data.accounts} settings={data.oauth} busy={busy} run={run} />
    <nav className="sm-tabs" aria-label="Kelola media sosial">
      {Object.entries({ posts: 'Postingan', calendar: 'Kalender', stats: 'Statistik' }).map(([key, title]) =>
        <button key={key} disabled={busy || !!post} aria-pressed={tab === key} onClick={() => { setTab(key); setNotice('') }}>{title}</button>)}
    </nav>
    {post && <p>Tutup editor untuk beralih ke kalender atau statistik.</p>}
    {(notice || error || busy) && <div className="sm-notice" role={error ? 'alert' : 'status'}>{error || (busy ? 'Memproses…' : notice)}</div>}
    {tab === 'calendar' && <Calendar posts={data.posts} labels={labels} onDate={date => {
      setPlanned(date)
      setTab('posts')
    }} onPost={item => {
      setTab('posts')
      setPlanned('')
      setFilter('')
      if (item.state === 'draft') setActive(item.id)
      else requestAnimationFrame(() => document.getElementById('post-' + item.id)?.scrollIntoView({ block: 'center' }))
    }} />}
    {tab === 'stats' && (data.loading && !error ? <p role="status">Memuat statistik…</p> :
      <Insights posts={data.posts} base={base} labels={labels} busy={busy} run={run} />)}
    {tab === 'posts' && <>
    {post ? <Editor key={post.id} post={post} base={base} accounts={data.accounts} planned={planned}
        uploadUrl={renderId && api + '/api/v1/queue/' + renderId + '/upload'}
        close={() => { setActive(null); setPlanned('') }} busy={busy} run={run} />
      : <section className="sm-panel">
        <h2>Postingan baru</h2><p>Gunakan klip beserta draf unggahannya atau pilih satu MP4 dari perangkat.</p>
        {planned && <p>Rencana tanggal {planned} · <button onClick={() => setPlanned('')}>Hapus tanggal</button></p>}
        <div className="sm-row sm-create">
          <select aria-label="Klip hasil render" value={clip} onChange={e => setClip(e.target.value)}>
            <option value="">Pilih hasil render…</option>
            {data.clips.map(item => <option key={item.id} value={item.id}>{item.title} · {item.rank ? 'Klip ' + item.rank + ' · ' : ''}#{item.id}</option>)}
          </select>
          <button disabled={busy || !clip} onClick={() => create()}>Gunakan klip</button>
          <span>atau</span>
          <button className="sm-primary" disabled={busy} onClick={() => upload.current.click()}>↑ Pilih MP4</button>
          <input type="file" hidden ref={upload} accept=".mp4,video/mp4" onChange={e => {
            if (e.target.files[0]) create(e.target.files[0])
            e.target.value = ''
          }} />
        </div>
      </section>}
    <section className="sm-panel">
      <div className="sm-row"><h2>Kelola postingan · {shown.length}</h2>
        <select aria-label="Filter status" value={filter} onChange={e => setFilter(e.target.value)}>
          <option value="">Semua status</option>
          {['draft', 'queued', 'sending', 'finished'].map(state => <option key={state} value={state}>{labels[state]}</option>)}
        </select>
      </div>
      {!shown.length && <p className="sm-empty">{filter ? 'Belum ada postingan dengan status ini.' : 'Draf, jadwal, dan riwayat pengiriman akan muncul di sini.'}</p>}
      {shown.map(item => <PostRow key={item.id} post={item} base={base} accounts={data.accounts} run={run}
        busy={busy || !!post} open={id => { setPlanned(''); setActive(id); window.scrollTo(0, 0) }} />)}
    </section>
    </>}
  </div>
}
