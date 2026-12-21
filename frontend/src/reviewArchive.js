import { readReview } from './episodeEvaluation.js'
import { questions } from './reviewSamples.js'

const prefix = 'clipforge.blindReview.v2.'
const limit = 50

// Keep only the numeric and boolean data needed to replay the independent review.
// Never persist arbitrary report fields, filenames, captions or links.
function pack(report) {
  const review = readReview(report)
  if (!review.episode || report.version !== 2) throw Error('Hanya uji independen versi 2 yang bisa disimpan.')
  const { start, end, seconds, duration_mode, refine_hooks } = report.settings
  const results = {}
  const criteria = Object.keys(questions)
  for (const [mode, list] of Object.entries(review.lists)) {
    const rows = list.map(({ interval, passed, features, votes }, i) => {
      const { score, inferred } = report.results[mode].rows[i]
      return {
        interval_ms: interval, rank: i + 1, passed, features,
        answers: Object.fromEntries(criteria.map((key, j) => [key, votes[j] === '1'])),
        ...(Number.isFinite(score) && { score }), inferred: inferred === true,
      }
    })
    results[mode] = { rows, available: rows.length, passed: rows.filter(r => r.passed).length,
      counts: Object.fromEntries(criteria.map(key => [key, rows.filter(r => r.answers[key]).length])) }
  }
  const data = { version: 2, settings: { start, end, seconds, duration_mode, refine_hooks },
    episode: { independent: true, key: review.episode }, reviewed: review.unique, results }
  return { id: prefix + review.episode + '.' + review.key, data, review }
}

function keys() {
  const ids = []
  for (let i = 0; i < localStorage.length; i++) {
    const id = localStorage.key(i)
    if (id?.startsWith(prefix)) ids.push(id)
  }
  return ids
}

export function loadArchive() {
  try {
    const entries = keys().map(id => {
      try {
        const { data, date } = JSON.parse(localStorage.getItem(id))
        const item = pack(data)
        if (item.id === id && Number.isFinite(date)) return { ...item, date }
      } catch { /* A damaged entry must not hide valid reviews. */ }
      return { id, damaged: true, date: 0 }
    })
    return { entries: entries.sort((a, b) => b.date - a.date) }
  } catch {
    return { entries: [], error: 'Arsip peramban tidak tersedia. Gunakan laporan JSON.' }
  }
}

export function saveReview(report) {
  const { id, data } = pack(report)
  try {
    const existing = localStorage.getItem(id)
    if (existing !== null) {
      const previous = JSON.parse(existing)
      return JSON.stringify(pack(previous.data).data) === JSON.stringify(data)
        ? 'Hasil ini sudah tersimpan.'
        : 'Uji lain untuk episode dan setelan ini sudah ada. Arsip lama tetap tersimpan. Unduh JSON untuk menyimpan versi ini.'
    }
    if (keys().length >= limit) return 'Arsip penuh (50 laporan). Unduh JSON atau hapus satu laporan lama.'
    localStorage.setItem(id, JSON.stringify({ date: Date.now(), data }))
    return 'Hasil tersimpan di peramban ini.'
  } catch {
    return 'Tidak bisa menyimpan hasil di peramban. Unduh JSON sebagai cadangan.'
  }
}

export function removeReview(id) {
  if (!id.startsWith(prefix)) throw Error('ID laporan tidak valid.')
  localStorage.removeItem(id)
}
