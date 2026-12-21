import { useState } from 'react'
import axios from 'axios'

const profiles = { id: 'Indonesia', jv: 'Jawa', su: 'Sunda' }

export default function AdaptiveVocabulary({ url, enabled, onUpdated }) {
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function update(action, item) {
    setBusy(true)
    setError('')
    try {
      if (action === 'toggle') {
        const response = await axios.put(url, { enabled: !enabled })
        onUpdated(response.data)
        return
      }
      if (action === 'forget') {
        await axios.delete(`${url}/${item.profile}/${encodeURIComponent(item.key)}`)
      }
      setData((await axios.get(url)).data)
    } catch {
      setData(null)
      setError('Kamus tidak dapat diperbarui. Tutup lalu buka kembali untuk mencoba lagi.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <details className="vocabulary" onToggle={e => {
      if (e.currentTarget.open && !busy) update('load')
    }}>
      <summary>Kamus adaptif · {enabled ? 'aktif' : 'nonaktif'}</summary>
      <label>
        <input type="checkbox" checked={enabled} disabled={busy} onChange={() => update('toggle')} />
        Pelajari dan gunakan koreksi di proyek ini
      </label>
      <p>Whisper menerima hingga 6 kata sebagai petunjuk. Menonaktifkan kamus juga menghentikan berbagi kata dari proyek ini. Kata tersimpan tetap ada.</p>
      {busy && <p role="status">Memperbarui kamus…</p>}
      {error && <p role="alert">{error}</p>}
      {data?.hints && <p>Petunjuk transkripsi berikutnya · <strong>{data.hints}</strong></p>}
      {data?.entries.length === 0 && <p>Belum ada istilah. Simpan koreksi melalui Pulihkan dialog untuk mulai mengisi kamus.</p>}
      <ul>
        {data?.entries.map(item => (
          <li key={`${item.local}-${item.profile}-${item.key}`}>
            <span><strong>{item.spelling}</strong> · {profiles[item.profile]} · {item.count} bagian
              {!item.local ? ' · dari proyek lain' : item.shared ? ' · dibagikan' : ''}
            </span>
            {item.local && <button type="button" disabled={busy} aria-label={`Lupakan ${item.spelling} (${profiles[item.profile]})`}
              onClick={() => update('forget', item)}>Lupakan</button>}
          </li>
        ))}
      </ul>
    </details>
  )
}
