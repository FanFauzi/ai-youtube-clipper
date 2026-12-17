import { useEffect, useRef, useState } from 'react'
import axios from 'axios'

const keys = {
  youtube: 'YOUTUBE_CLIENT_ID dan YOUTUBE_CLIENT_SECRET',
  facebook: 'FACEBOOK_APP_ID dan FACEBOOK_APP_SECRET',
  tiktok: 'TIKTOK_CLIENT_KEY dan TIKTOK_CLIENT_SECRET',
}
const config = { headers: { 'X-Clipforge': 'social' } }

export default function SocialLogin({ base, platform, account, settings, busy, run }) {
  const [note, setNote] = useState('')
  const [pages, setPages] = useState(null)
  const [waiting, setWaiting] = useState(false)
  const cancel = useRef(null)
  useEffect(() => () => cancel.current?.(), [])

  async function begin() {
    setNote('')
    setPages(null)
    if (!settings?.configured[platform]) {
      setNote('Lengkapi ' + keys[platform] + ' di backend/.env dan mulai ulang backend. Daftarkan alamat pengalihan berikut di aplikasi developer.')
      return
    }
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
      const { data } = await axios.post(base + '/oauth/' + platform + '/start', {}, config)
      if (ended) return
      channel = new BroadcastChannel('clipforge-login-' + data.state)
      channel.onmessage = event => {
        if (event.data?.state !== data.state || ended) return
        stop()
        setWaiting(false)
        if (event.data.denied || !event.data.code) return setNote('Login dibatalkan atau akses ditolak.')
        run(async () => {
          const result = await axios.post(base + '/oauth/' + platform + '/finish',
            { ticket: data.ticket, state: data.state, code: event.data.code }, config)
          if (result.data.pages) setPages(result.data)
        }, platform === 'facebook' ? 'Pilih Halaman Facebook untuk melanjutkan.' : 'Akun berhasil dihubungkan.')
      }
      timer = setTimeout(() => {
        stop()
        setWaiting(false)
        setNote('Waktu login habis. Silakan coba lagi.')
      }, 600000)
      popup.location.replace(data.url)
    } catch {
      stop()
      setWaiting(false)
      setNote('Login tidak dapat dimulai. Periksa konfigurasi dan backend.')
    }
  }
  return <div className="sm-login">
    {settings?.storage_error && <p role="alert">Periksa SOCIAL_TOKEN_KEY. Data akun tersimpan tidak dapat dibuka.</p>}
    {account?.oauth && <p>{account.expired ? 'Token kedaluwarsa. Hubungkan ulang akun.' :
      account.renewable ? 'Pembaruan token otomatis aktif.' :
      platform === 'facebook' ? 'Token Halaman jangka panjang aktif.' : 'Login ulang diperlukan saat token kedaluwarsa.'}</p>}
    <p>{settings?.persistent ? 'Koneksi OAuth disimpan terenkripsi.' : 'Login OAuth berlaku selama backend aktif. Atur SOCIAL_TOKEN_KEY untuk menyimpan koneksi terenkripsi.'}</p>
    <div className="sm-row">
      {waiting ? <button type="button" onClick={() => { cancel.current?.(); setWaiting(false) }}>Batalkan login</button> :
        <button className="sm-primary" type="button" onClick={begin} disabled={busy || settings?.storage_error}>
          {account ? 'Hubungkan ulang' : 'Hubungkan Akun'}
        </button>}
      {account && <button type="button" disabled={busy || waiting} onClick={() => run(
        () => axios.delete(base + '/accounts/' + platform, config), 'Koneksi akun lokal telah dihapus.')}>Lepas akun</button>}
    </div>
    {waiting && <p role="status">Selesaikan login di jendela platform.</p>}
    {note && <p className="sm-warn" role="status">{note} {!settings?.configured[platform] && <code>{location.origin}/oauth.html</code>}</p>}
    {pages && <div className="sm-row">{pages.pages.map(page => <button type="button" key={page.id} disabled={busy}
      onClick={() => run(async () => {
        await axios.post(base + '/oauth/facebook/page', { ticket: pages.ticket, page_id: page.id }, config)
        setPages(null)
      }, 'Halaman berhasil dihubungkan.')}>{page.name} · {page.id}</button>)}</div>}
  </div>
}
