import { useCallback, useEffect, useRef, useState } from 'react'
import axios from 'axios'
import Icon from './StudioIcon'
import { filterPosts, needsReview } from './socialWorkspace'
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
  draft: 'Draf', queued: 'Terjadwal', sending: 'Mengirim', finished: 'Riwayat', review: 'Perlu diperiksa', waiting: 'Antre',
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

function Editor({ post, base, uploadUrl, accounts, run, close, busy, planned, settings, confirmLeaveRef, back, feedback }) {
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

  const dirty = JSON.stringify(socialDraft(post.content)) !== JSON.stringify(content) || schedule !== plannedTime(post, '')
  const canClose = useCallback(() => !dirty || window.confirm('Tutup tanpa menyimpan perubahan?'), [dirty])
  useEffect(() => {
    if (!dirty) return
    confirmLeaveRef.current = canClose
    function warn(event) {
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener('beforeunload', warn)
    return () => {
      confirmLeaveRef.current = null
      window.removeEventListener('beforeunload', warn)
    }
  }, [canClose, confirmLeaveRef, dirty])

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
  return <>
    <button className="studio-back sm-back" disabled={busy} onClick={() => { if (canClose()) close() }}>← {back}</button>
    <header className="studio-heading"><h1>Edit postingan</h1></header>
    <section className="social studio-panel sm-compose">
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
        <h3>Tujuan pengiriman</h3>
        <div className="sm-row sm-targets">{Object.keys(channels).map(key => <button type="button" key={key}
          aria-pressed={targets.includes(key)}
          onClick={() => change('targets', targets.includes(key) ? targets.filter(t => t !== key) : [...targets, key])}>
          <Brand platform={key} />{channels[key].name}{targets.includes(key) && ' ✓'}
        </button>)}</div>
        {disconnected && <p className="sm-warn">Buka Kelola akun untuk menghubungkan tujuan sebelum mengirim. Draf tetap bisa disimpan.</p>}
        {needsPermission && <p className="sm-warn">Untuk mengirim ke Facebook, buka Kelola akun → Facebook dan hubungkan ulang dengan akses Terbitkan Reels.</p>}
        <details className="sm-manage">
          <summary>Kelola akun</summary>
          <Accounts base={base} accounts={accounts} settings={settings} busy={busy} run={run} />
        </details>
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
        <h3>Waktu pengiriman</h3>
        <label>Jadwal lokal · kosongkan untuk langsung kirim<input type="datetime-local" value={schedule} onChange={e => setSchedule(e.target.value)} /></label>
        {schedule && <p>Simpan draf untuk mencatat rencana di kalender. Klik Jadwalkan untuk mengaktifkan pengiriman dan biarkan backend tetap aktif.</p>}
        <div className="sm-row">
          <button disabled={stale || !!problem} onClick={() => save(false)}>Simpan draf</button>
          <button className="sm-primary" disabled={invalid} onClick={() => save(true)}>
            {due ? 'Jadwalkan' : 'Kirim sekarang'} {targets.length > 0 && '· ' + targets.length + ' tujuan'}</button>
        </div>
        {feedback}
      </fieldset>
    </section>
  </>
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
  const state = needsReview(post) ? 'review' : post.state
  const status = { review: 'error', draft: 'editing', queued: 'running', sending: 'running' }[state] || ''
  return <article className="sm-post" id={'post-' + post.id}>
    <div className="sm-post-info">
      <strong>{post.content.title || post.source}</strong>
      <small>{post.state === 'draft' && post.due ? 'Rencana · ' : ''}{dateText(post.due || post.updated)}</small>
    </div>
    <span className={'studio-status ' + status}>{labels[state]}</span>
    <fieldset disabled={busy} className="sm-row sm-actions">
      {post.state === 'draft' && <button onClick={() => open(post.id)}>Edit draf</button>}
      {post.state === 'queued' && <button onClick={() => run(() => axios.post(url + '/cancel' + revision, {}, config), 'Jadwal dibatalkan. Video kembali ke draf.')}>Batalkan jadwal</button>}
      {post.state === 'finished' && results.some(([,d]) => ['processing', 'inbox'].includes(d.state)) &&
        <button onClick={() => run(() => axios.post(url + '/check', {}, config), 'Status diperiksa.')}>Periksa status</button>}
      {post.state === 'finished' && failed.length > 0 &&
        <button disabled={failed.some(p => !accounts[p] || accounts[p].expired || accounts[p].can_publish === false)} onClick={retry}>Coba lagi · {failed.length} gagal</button>}
    </fieldset>
    {!!post.content.targets.length && <div className="sm-row sm-badges">
      {post.content.targets.map(key => {
        const item = post.deliveries[key]
        return <span key={key} className={'sm-badge ' + (item?.state || '')}>
          <Brand platform={key} /> {channels[key].name} {item && '· ' + item.name + ' · ' + labels[item.state]}
          {item?.message && ' · ' + item.message}
          {item?.remote && key === 'youtube' && <a href={'https://youtu.be/' + encodeURIComponent(item.remote)} target="_blank" rel="noreferrer">Buka ↗</a>}
          {item?.remote && key === 'facebook' && <a href={'https://www.facebook.com/reel/' + encodeURIComponent(item.remote)} target="_blank" rel="noreferrer">Buka ↗</a>}
        </span>
      })}
    </div>}
    <details><summary>Detail postingan</summary><p>{post.source}</p><p className="sm-caption">{post.content.caption}</p>
      {results.map(([key, item]) => item.remote && <small key={key}>{channels[key].name} · ID {item.remote}</small>)}
      <fieldset disabled={busy} className="sm-row sm-actions">
        {post.content.caption && <button onClick={() => run(() => navigator.clipboard.writeText(post.content.caption), 'Deskripsi disalin.')}>Salin deskripsi</button>}
        {['draft', 'finished'].includes(post.state) && <button className="sm-delete" onClick={() => {
          if (window.confirm('Hapus catatan dan salinan MP4 lokal postingan ini? Klip proyek dan postingan di platform tetap ada.')) {
            run(() => axios.delete(url + revision, config), 'Catatan lokal dihapus.')
          }
        }}>Hapus lokal</button>}
      </fieldset>
    </details>
  </article>
}

function NewPost({ clips, planned, clearDate, create, busy, back, close }) {
  const [clip, setClip] = useState('')
  const [local, setLocal] = useState(!clips.length)
  return <>
    <button className="studio-back sm-back" disabled={busy} onClick={close}>← {back}</button>
    <header className="studio-heading"><h1>Postingan baru</h1></header>
    <section className="studio-panel">
      {planned && <div className="studio-running">
        Rencana · {new Date(planned + 'T00:00').toLocaleDateString('id-ID', { dateStyle: 'long' })}
        <button className="studio-button" disabled={busy} onClick={clearDate}>Hapus tanggal</button>
      </div>}
      <div className="studio-tabs" role="group" aria-label="Sumber video">
        <button disabled={busy} aria-pressed={!local} onClick={() => setLocal(false)}>Klip proyek</button>
        <button disabled={busy} aria-pressed={local} onClick={() => setLocal(true)}>File lokal</button>
      </div>
      {local ? <div className="source-fields">
        <label className="studio-file"><strong>Pilih MP4</strong>Maksimal 500 MB
          <input type="file" disabled={busy} accept=".mp4,video/mp4" onChange={e => {
            if (e.target.files[0]) create(e.target.files[0])
            e.target.value = ''
          }} />
        </label>
      </div> : clips.length ? <div className="result-select sm-create">
        <select aria-label="Klip hasil render" disabled={busy} value={clip} onChange={e => setClip(e.target.value)}>
          <option value="">Pilih hasil render…</option>
          {clips.map(item => <option key={item.id} value={item.id}>{item.title} · {item.rank ? 'Klip ' + item.rank + ' · ' : ''}#{item.id}</option>)}
        </select>
        <button className="studio-primary" disabled={busy || !clip} onClick={() => create(null, clip)}>Gunakan klip</button>
      </div> : <p>Belum ada hasil render. Buat klip di <a href="#projects">Proyek</a> atau pilih File lokal.</p>}
      <div className="studio-line"><p>Video akan disimpan sebagai draf lokal. Pengiriman memerlukan konfirmasi Anda.</p></div>
    </section>
  </>
}

const tabs = { posts: 'Postingan', calendar: 'Kalender', stats: 'Statistik', accounts: 'Akun' }

export default function SocialPage({ api, confirmLeaveRef }) {
  const base = api + '/api/v1/social'
  const [data, setData] = useState({ clips: [], posts: [], accounts: {}, loading: true })
  const [active, setActive] = useState(null)
  const [creating, setCreating] = useState(false)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState('')
  const [tab, setTab] = useState('posts')
  const [planned, setPlanned] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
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
      await action?.()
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
  async function create(file, clip) {
    const form = new FormData()
    if (file) form.append('file', file)
    let created
    await run(async () => {
      const result = await axios.post(file ? base + '/files' : base + '/clips/' + clip, file ? form : {}, config)
      created = result.data
      resetFilters()
    }, 'Draf baru siap diedit.')
    if (created) {
      setActive(created.id)
      setCreating(false)
    }
  }
  function changeTab(next) {
    setTab(next)
    setNotice('')
    setError('')
  }
  function begin(id = null, date = '') {
    setActive(id)
    setPlanned(date)
    setCreating(id === null)
    setNotice('')
    setError('')
    window.scrollTo(0, 0)
  }
  function close() {
    setActive(null)
    setCreating(false)
    setPlanned('')
    setNotice('')
    setError('')
    window.scrollTo(0, 0)
  }
  function resetFilters() {
    setFilter('')
    setSearch('')
  }
  function fromCalendar(item) {
    if (item.state === 'draft') return begin(item.id)
    resetFilters()
    changeTab('posts')
    requestAnimationFrame(() => document.getElementById('post-' + item.id)?.scrollIntoView({ block: 'center' }))
  }
  const post = data.posts.find(p => p.id === active && p.state === 'draft')
  const renderId = post && sourceRender(post, data.clips)
  const shown = tab === 'posts' && !creating && !post ? filterPosts(data.posts, search, filter) : []
  const linked = Object.values(data.accounts).filter(account => !account.expired).length
  const feedback = (notice || error || busy) && <div className="sm-notice" role={error ? 'alert' : 'status'}>
    {error || (busy ? 'Memproses…' : notice)}
  </div>
  const composing = creating || !!post
  return <div className="content studio">
    {!composing && <>
      <header className="studio-heading">
        <h1>Media sosial</h1>
        {tab !== 'calendar' && <button className="studio-primary" disabled={busy || data.loading} onClick={() => begin()}>
          <Icon name="plus" />Postingan baru
        </button>}
      </header>
      <nav className="studio-tabs sm-navigation" aria-label="Kelola media sosial">
        {Object.entries(tabs).map(([key, title]) =>
          <button key={key} disabled={busy || data.loading} aria-pressed={tab === key} onClick={() => changeTab(key)}>
            {title}{key === 'accounts' && <span>{linked}/{Object.keys(channels).length}</span>}
          </button>)}
      </nav>
    </>}
    {!post && feedback}
    {data.loading && (error ? <button className="studio-button" disabled={busy} onClick={() => run(null, '')}>Muat ulang</button>
      : <p role="status">Memuat media sosial…</p>)}
    {post ? <Editor key={post.id} post={post} base={base} accounts={data.accounts} settings={data.oauth} planned={planned}
      uploadUrl={renderId && api + '/api/v1/queue/' + renderId + '/upload'}
      close={close} back={tabs[tab]} confirmLeaveRef={confirmLeaveRef} feedback={feedback} busy={busy} run={run} />
      : creating && <NewPost clips={data.clips} planned={planned} clearDate={() => setPlanned('')} busy={busy}
        create={create} back={tabs[tab]} close={close} />}
    {tab === 'calendar' && <div className="social" hidden={composing}>
      <Calendar posts={data.posts} labels={labels} onDate={date => begin(null, date)} onPost={fromCalendar} />
    </div>}
    {!composing && !data.loading && <>
      {tab === 'accounts' && <div className="social">
        <Accounts base={base} accounts={data.accounts} settings={data.oauth} busy={busy} run={run} />
      </div>}
      {tab === 'stats' && <div className="social">
        <Insights posts={data.posts} base={base} labels={labels} busy={busy} run={run} />
      </div>}
      {tab === 'posts' && <>
        {!!data.posts.length && <div className="library-tools">
          <label><Icon name="search" /><input type="search" aria-label="Cari postingan" placeholder="Cari judul atau nama video"
            value={search} onChange={e => setSearch(e.target.value)} /></label>
          <select aria-label="Filter status" value={filter} onChange={e => setFilter(e.target.value)}>
            <option value="">Semua status</option>
            {['draft', 'queued', 'sending', 'finished', 'review'].map(state => <option key={state} value={state}>{labels[state]}</option>)}
          </select>
          <button className="studio-button" aria-label="Muat ulang postingan" title="Muat ulang" disabled={busy}
            onClick={() => run(null, 'Daftar diperbarui.')}><Icon name="refresh" /></button>
        </div>}
        {shown.length ? <div className="social library-list">
          {shown.map(item => <PostRow key={item.id} post={item} base={base} accounts={data.accounts} run={run}
            busy={busy} open={begin} />)}
        </div> : <div className="library-empty">
          {data.posts.length ? <>
            <Icon name="search" /><h2>Postingan tidak ditemukan</h2>
            <button className="studio-button" onClick={resetFilters}>Hapus filter</button>
          </> : <>
            <Icon name="video" /><h2>Belum ada postingan</h2>
            <p>Pilih Postingan baru untuk membuat draf dari klip proyek atau MP4 lokal.</p>
            {!linked && <button className="studio-button" disabled={busy} onClick={() => changeTab('accounts')}>Hubungkan akun</button>}
          </>}
        </div>}
      </>}
    </>}
  </div>
}
