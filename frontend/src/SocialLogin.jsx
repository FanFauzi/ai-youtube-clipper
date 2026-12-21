import { useEffect, useRef, useState } from 'react'
import axios from 'axios'

const config = { headers: { 'X-Clipforge': 'social' } }

export default function SocialLogin({ base, platform, account, settings, busy, run }) {
  const [note, setNote] = useState('')
  const [pages, setPages] = useState(null)
  const [requestedAccess, setAccess] = useState(null)
  const [editing, setEditing] = useState(false)
  const linkedPage = platform === 'facebook' && account?.oauth && !account.expired
  const currentAccess = linkedPage && account.can_publish ? (account.can_insights ? 'insights' : 'publish') : 'pages'
  const access = requestedAccess ?? currentAccess
  const [waiting, setWaiting] = useState(false)
  const cancel = useRef(null)
  useEffect(() => () => cancel.current?.(), [])

  function resetLogin() {
    cancel.current?.()
    setWaiting(false)
    setPages(null)
    setNote('')
    setAccess(null)
    setEditing(false)
  }

  async function begin(mode) {
    cancel.current?.()
    setWaiting(false)
    setAccess(mode)
    setNote('')
    setPages(null)
    const popup = window.open('about:blank', '_blank', 'popup,width=560,height=740')
    if (!popup) return setNote('Izinkan jendela pop-up untuk masuk ke akun.')
    popup.opener = null
    setWaiting(true)
    let channel, timer, ended = false
    const stop = () => {
      ended = true
      clearTimeout(timer)
      channel?.close()
      popup.close()
      cancel.current = null
    }
    cancel.current = stop
    try {
      const options = platform === 'facebook' ? { ...config, params: { facebook_access: mode } } : config
      const { data } = await axios.post(base + '/oauth/' + platform + '/start', {}, options)
      if (ended) return
      channel = new BroadcastChannel('clipforge-login-' + data.state)
      channel.onmessage = event => {
        if (event.data?.state !== data.state || ended) return
        stop()
        setWaiting(false)
        if (event.data.denied || !event.data.code) {
          return setNote(platform === 'youtube'
            ? 'Login YouTube dibatalkan atau akses ditolak. Jika Google memblokir akses, periksa daftar penguji di panduan login.'
            : 'Login dibatalkan atau akses ditolak.')
        }
        run(async () => {
          const result = await axios.post(base + '/oauth/' + platform + '/finish',
            { ticket: data.ticket, state: data.state, code: event.data.code }, config)
          if (result.data.pages) setPages(result.data)
        }, platform === 'facebook' ? '' : 'Akun berhasil dihubungkan.')
      }
      timer = setTimeout(() => {
        stop()
        setWaiting(false)
        setNote('Waktu login habis. Silakan coba lagi.')
      }, 600000)
      popup.location.replace(data.url)
    } catch (error) {
      stop()
      setWaiting(false)
      const detail = error.response?.data?.detail
      setNote(typeof detail === 'string' ? detail : 'Login tidak dapat dimulai. Periksa konfigurasi dan backend.')
    }
  }
  if (pages) return <div className="sm-login" role="group" aria-label="Pilih Halaman Facebook">
    <p><strong>Pilih Halaman Facebook untuk menyelesaikan koneksi</strong></p>
    <div className="sm-row">{pages.pages.map(page => <button type="button" key={page.id} disabled={busy}
      onClick={() => run(async () => {
        await axios.post(base + '/oauth/facebook/page', { ticket: pages.ticket, page_id: page.id }, config)
        resetLogin()
      }, 'Halaman berhasil dihubungkan.')}>Tautkan {page.name} · {page.id}</button>)}
      <button type="button" disabled={busy} onClick={resetLogin}>Kembali</button>
    </div>
  </div>

  const disconnect = account && <button type="button" disabled={busy || waiting} onClick={() => run(async () => {
    await axios.delete(base + '/accounts/' + platform, config)
    resetLogin()
  }, 'Koneksi akun lokal telah dihapus.')}>Lepas akun</button>

  if (linkedPage && !editing) return <div className="sm-login">
    <div className="sm-linked" role="status">
      <strong>✓ {account.name} terhubung</strong>
      <p>{currentAccess === 'insights' ? 'Izin publikasi Reels dan statistik aktif.' :
        currentAccess === 'publish' ? 'Izin publikasi Reels aktif. Statistik belum diizinkan.' :
          'Halaman tertaut untuk draf. Ubah akses untuk menerbitkan Reels.'}</p>
      {account.can_publish && <p>Pilih Facebook di bagian Tujuan pengiriman pada draf Anda.</p>}
    </div>
    {settings?.storage_error ? <p role="alert">Periksa SOCIAL_TOKEN_KEY. Data akun tersimpan tidak dapat dibuka.</p> :
      <p>{settings?.persistent ? 'Koneksi disimpan terenkripsi.' : 'Koneksi berlaku selama backend aktif.'}</p>}
    <div className="sm-row">
      <button type="button" disabled={busy} onClick={() => setEditing(true)}>Ubah akses atau hubungkan ulang</button>
      {disconnect}
    </div>
  </div>

  return <div className="sm-login">
    {platform === 'facebook' && !account && <p>
      {settings?.configured.facebook && 'Konfigurasi aplikasi sudah terbaca. '}
      Klik Hubungkan Akun, masuk ke Facebook, lalu pilih Halaman yang Anda kelola di sini.
    </p>}
    {(!account || platform === 'youtube') && <p>Alamat pengalihan untuk didaftarkan di aplikasi developer <code>{location.origin}/oauth.html</code></p>}
    {settings?.storage_error && <p role="alert">Periksa SOCIAL_TOKEN_KEY. Data akun tersimpan tidak dapat dibuka.</p>}
    {platform === 'youtube' && <>
      {settings?.configured?.youtube === false &&
        <p className="sm-warn">Lengkapi YOUTUBE_CLIENT_ID dan YOUTUBE_CLIENT_SECRET di backend/.env, lalu jalankan ulang backend.</p>}
      <details className="sm-youtube-help">
        <summary>Panduan login YouTube dan akses penguji</summary>
        <p>Di <a href="https://console.cloud.google.com/auth/clients" target="_blank" rel="noreferrer">Google Cloud → Clients ↗</a>,
          pilih proyek yang memakai Client ID Clipforge. Salin alamat pengalihan di atas ke Authorized redirect URIs.</p>
        <p>Jika Google menampilkan “Akses diblokir” saat aplikasi berstatus Testing, minta pengelola proyek membuka{' '}
          <a href="https://console.cloud.google.com/auth/audience" target="_blank" rel="noreferrer">Audience ↗</a>,
          memilih Test users → Add users, lalu menyimpan alamat Gmail yang dipakai untuk login.</p>
        <p>Kembali ke Clipforge dan ulangi login dengan akun yang sudah ditambahkan.</p>
      </details>
    </>}
    {platform === 'facebook' && <>
      {account?.can_publish === false && <p className="sm-warn">Halaman tertaut untuk draf. {access === 'pages'
        ? 'Pilih Terbitkan Reels atau Reels dan statistik untuk mengirim video.'
        : 'Klik Hubungkan ulang, setujui izin di Facebook, lalu tautkan kembali Halaman ini.'}</p>}
      {account?.can_publish && account.can_insights === false && <p>Untuk melihat statistik, pilih Reels dan statistik lalu hubungkan ulang.</p>}
      <label className="sm-row">Akses Facebook
        <select value={access} disabled={busy || waiting} onChange={e => setAccess(e.target.value)}>
          <option value="pages">Tautkan Halaman saja</option>
          <option value="publish">Terbitkan Reels</option>
          <option value="insights">Reels dan statistik</option>
        </select>
      </label>
      {access === 'pages' ? <p>Hanya nama dan ID Halaman disimpan. Anda bisa menyiapkan draf.</p> :
        <p>Di <a href="https://developers.facebook.com/apps/" target="_blank" rel="noreferrer">Meta App Dashboard ↗</a>, buka Kasus penggunaan → Pengelolaan Halaman → Sesuaikan → Izin dan fitur.
          Aktifkan <code>pages_read_engagement</code> dan <code>pages_manage_posts</code>.
          {access === 'insights' && <> Untuk statistik, aktifkan juga <code>read_insights</code> dan <code>pages_manage_engagement</code>.
            Meta mensyaratkan <code>pages_read_user_content</code> untuk izin terakhir ini. Tambahkan izin tersebut jika muncul Invalid Scopes.</>}</p>}
      {linkedPage && account.can_publish && access === 'pages' &&
        <p className="sm-warn">Menautkan Halaman untuk draf saja akan menggantikan akses publikasi yang tersimpan.</p>}
    </>}
    {account?.oauth && account.can_publish !== false && <p>{account.expired ? 'Token kedaluwarsa. Hubungkan ulang akun.' :
      account.renewable ? 'Pembaruan token otomatis aktif.' :
      platform === 'facebook' ? 'Token Halaman jangka panjang aktif.' : 'Login ulang diperlukan saat token kedaluwarsa.'}</p>}
    <p>{settings?.persistent ? 'Koneksi OAuth disimpan terenkripsi.' : 'Login OAuth berlaku selama backend aktif. Atur SOCIAL_TOKEN_KEY untuk menyimpan koneksi terenkripsi.'}</p>
    <div className="sm-row">
      {waiting ? <button type="button" onClick={resetLogin}>Batalkan login</button> :
        <button className="sm-primary" type="button" onClick={() => begin(access)} disabled={busy || settings?.storage_error}>
          {account ? 'Hubungkan ulang' : 'Hubungkan Akun'}
        </button>}
      {linkedPage ? !waiting && <button type="button" disabled={busy} onClick={resetLogin}>Kembali</button> : disconnect}
    </div>
    {waiting && <p role="status">Selesaikan login di jendela platform.</p>}
    {waiting && platform === 'youtube' && <div className="sm-row">
      <span>Jendela tertutup atau akses diblokir? Periksa panduan login di atas.</span>
      <button type="button" disabled={busy || settings?.storage_error} onClick={() => begin(access)}>Ulangi login YouTube</button>
    </div>}
    {waiting && platform === 'facebook' && access === 'insights' && !account?.can_publish &&
      <div className="sm-row">
        <span>Jika Meta menolak izin statistik, Anda bisa mengulang login khusus untuk publikasi.</span>
        <button type="button" disabled={busy || settings?.storage_error} onClick={() => begin('publish')}>
          Coba Terbitkan Reels saja
        </button>
      </div>}
    {note && <p className="sm-warn" role="status">{note}</p>}
  </div>
}
