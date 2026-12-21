import { validSignal } from './hookPreferences.js'

const storageKey = 'clipforge.momentRatings.v1'
export const reasons = {
  context: 'Konteks kurang',
  payoff: 'Punchline terpotong',
  repeated: 'Topik berulang',
  intro: 'Pembuka kurang menarik',
}

function history(entries) {
  const ratings = {}, signals = {}
  for (const [key, vote, signal] of entries) {
    ratings[key] = vote
    if (validSignal(signal)) signals[key] = signal
    else delete signals[key]
  }
  return { ratings, signals }
}

export function readHistory() {
  try {
    const entries = JSON.parse(localStorage.getItem(storageKey) || '[]')
    return history(entries.filter(row => Array.isArray(row) && [2, 3].includes(row.length) &&
      /^[\w-]{11}:\d+-\d+$/.test(row[0]) &&
      ['yes', 'no', ...Object.keys(reasons)].includes(row[1])).slice(-100))
  } catch {
    return history([])
  }
}

export function readRatings() {
  return readHistory().ratings
}

export function updateRating(ratings, key, value, signals = {}, sample = null) {
  const entries = Object.entries(ratings).filter(([id]) => id !== key)
    .map(([id, vote]) => signals[id] ? [id, vote, signals[id]] : [id, vote])
  if (value) entries.push(validSignal(sample) ? [key, value, sample] : [key, value])
  const recent = entries.slice(-100)
  const next = history(recent)
  try {
    if (recent.length) localStorage.setItem(storageKey, JSON.stringify(recent))
    else localStorage.removeItem(storageKey)
    return { ...next, saved: true }
  } catch {
    return { ...next, saved: false }
  }
}

export function byRating(clips, ratings, video) {
  const rank = clip => {
    const rating = ratings[video + ':' + clip.id]
    return rating === 'yes' ? 1 : rating ? -1 : 0
  }
  return [...clips].sort((a, b) => rank(b) - rank(a))
}

// Each reviewed pair can swap once. Unreviewed rows keep their positions.
export function byAudio(clips, evidence, scores) {
  if (!evidence) return clips
  const ranked = [...clips]
  const score = clip => scores?.[clip.id]?.score ?? clip.potential.score
  for (let i = 1; i < Math.min(5, ranked.length); i++) {
    const a = ranked[i-1], b = ranked[i]
    const first = evidence[a.id]?.points, second = evidence[b.id]?.points
    if (second > first && Math.abs(score(a) - score(b)) <= 3 &&
        score(b) + second > score(a) + first) {
      ranked[i-1] = b
      ranked[i] = a
      i++
    }
  }
  return ranked
}
