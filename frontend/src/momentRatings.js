const storageKey = 'clipforge.momentRatings.v1'
export const reasons = {
  context: 'Konteks kurang',
  payoff: 'Punchline terpotong',
  repeated: 'Topik berulang',
  intro: 'Pembuka kurang menarik',
}

export function readRatings() {
  try {
    const entries = JSON.parse(localStorage.getItem(storageKey) || '[]')
    return Object.fromEntries(entries.filter(row => Array.isArray(row) && row.length === 2 &&
      /^[\w-]{11}:\d+-\d+$/.test(row[0]) &&
      ['yes', 'no', ...Object.keys(reasons)].includes(row[1])).slice(-100))
  } catch {
    return {}
  }
}

export function updateRating(ratings, key, value) {
  const entries = Object.entries(ratings).filter(([id]) => id !== key)
  if (value) entries.push([key, value])
  const recent = entries.slice(-100)
  const next = Object.fromEntries(recent)
  try {
    if (recent.length) localStorage.setItem(storageKey, JSON.stringify(recent))
    else localStorage.removeItem(storageKey)
    return { ratings: next, saved: true }
  } catch {
    return { ratings: next, saved: false }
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
