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
