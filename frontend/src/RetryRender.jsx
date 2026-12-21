import { useState } from 'react'
import axios from 'axios'

export default function RetryRender({ job, url, reload }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function retry() {
    setBusy(true)
    setError('')
    try {
      await axios.post(url + '/' + job.id + '/retry')
      await reload()
    } catch (err) {
      const message = err.response?.data?.detail
      setError(typeof message === 'string' ? message : 'Gagal mengantrekan ulang render.')
    } finally {
      setBusy(false)
    }
  }
  return <div className="auto-actions">
    <button type="button" disabled={busy} onClick={retry}>
      {busy ? 'Mengantrekan…' : job.rank ? 'Ulangi klip ' + job.rank : 'Ulangi render'}
    </button>
    {error && <p role="alert">{error}</p>}
  </div>
}
