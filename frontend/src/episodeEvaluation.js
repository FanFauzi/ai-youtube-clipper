import { cohortKey, fitPreferences, preferenceOrder, validFeatures } from './hookPreferences.js'
import { complete, questions } from './reviewSamples.js'

// A stable pseudonym lets two sessions for the same YouTube source match.
// Neither a label nor this digest proves that a reviewer held the episode out.
export async function episodeKey(video) {
  if (!/^[\w-]{11}$/.test(video)) throw Error('Periksa ID video YouTube (11 karakter).')
  if (!globalThis.crypto?.subtle) throw Error('Gunakan localhost atau HTTPS untuk menandai sumber.')
  const bytes = new TextEncoder().encode('clipforge:episode:' + video)
  const digest = await crypto.subtle.digest('SHA-256', bytes)
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, '0')).join('')
}

const criteria = Object.keys(questions)
const modes = ['general', 'humor']

function requireValid(condition) {
  if (!condition) throw Error('Format, rentang atau jawaban laporan tidak konsisten.')
}

// Validate the original answers, including agreement for intervals shared by both lists.
// Persist no imported text, filenames, links or supplied summary statistics.
export function readReview(report) {
  const { settings, results, episode } = report ?? {}
  requireValid(settings && results && (report.version === undefined || report.version === 2))
  const { seconds, duration_mode, start, end, refine_hooks } = settings
  requireValid([15, 30, 60].includes(seconds) && ['fixed', 'flexible'].includes(duration_mode) &&
    typeof refine_hooks === 'boolean' && Number.isInteger(start) && start >= 0 && start < 7200 &&
    (end === null || (Number.isInteger(end) && start < end && end <= 7200)))
  if (episode !== undefined) {
    requireValid(episode && typeof episode.independent === 'boolean' &&
      (!episode.independent || (typeof episode.key === 'string' && /^[a-f0-9]{64}$/.test(episode.key))))
  }
  const seen = new Map(), lists = {}
  for (const mode of modes) {
    const group = results[mode]
    requireValid(Array.isArray(group?.rows) && group.rows.length <= 5 && group.available === group.rows.length)
    const intervals = []
    lists[mode] = group.rows.map((row, i) => {
      requireValid(row && row.rank === i + 1 && typeof row.interval_ms === 'string' &&
        /^\d{1,7}-\d{1,7}$/.test(row.interval_ms) && complete(row.answers))
      const [a, b] = row.interval_ms.split('-').map(Number)
      requireValid(row.interval_ms === a + '-' + b && a >= start * 1000 && b <= (end ?? 7200) * 1000 &&
        b > a && b - a <= 60000 && (duration_mode !== 'fixed' || b - a === seconds * 1000) &&
        !intervals.some(([left, right]) => a < right && b > left))
      intervals.push([a, b])
      const votes = criteria.map(key => Number(row.answers[key])).join('')
      requireValid(!seen.has(row.interval_ms) || seen.get(row.interval_ms) === votes)
      seen.set(row.interval_ms, votes)
      const passed = !votes.includes('0')
      requireValid(row.passed === passed)
      const features = report.version === 2 ? row.features : null
      if (report.version === 2) requireValid(validFeatures(features))
      return { interval: row.interval_ms, votes, passed, features }
    })
    requireValid(group.passed === lists[mode].filter(row => row.passed).length &&
      criteria.every((key, index) => group.counts?.[key] === lists[mode].filter(row => row.votes[index] === '1').length))
  }
  requireValid(seen.size > 0 && report.reviewed === seen.size)
  return {
    cohort: [duration_mode === 'fixed' ? 'Tepat' : 'Fleksibel', seconds + ' dtk',
      refine_hooks ? 'batas dialog aktif' : 'batas dialog nonaktif'].join(' · '),
    key: cohortKey(settings),
    episode: episode?.independent ? episode.key : null,
    legacy: episode === undefined, lists, unique: seen.size,
  }
}

function stats(episodes, mode) {
  let covered = 0, passed = 0, available = 0, ordered = 0, informative = 0
  let topThree = 0, missed = 0, noMatch = 0
  for (const episode of episodes) {
    const rows = episode.lists[mode]
    if (rows.length) {
      covered++
      const best = rows.findIndex(row => row.passed)
      if (best < 0) noMatch++
      else if (best < 3) topThree++
      else missed++
    }
    available += rows.length
    const hits = rows.filter(row => row.passed).length
    passed += hits
    // Equal episode weights. All-pass and all-fail lists have no informative pair.
    if (hits && hits < rows.length) {
      const correct = rows.reduce((n, row, i) => n + (row.passed
        ? rows.slice(i + 1).filter(other => !other.passed).length : 0), 0)
      ordered += correct / (hits * (rows.length - hits))
      informative++
    }
  }
  const counts = Object.fromEntries(criteria.map((key, i) => [key, episodes.reduce((n, e) =>
    n + e.lists[mode].filter(r => r.votes[i] === '1').length, 0)]))
  return { covered, passed, available, topThree, missed, noMatch, counts, informative, order: informative ? ordered / informative : null }
}

// Remove every submitted test source from training, even across settings and
// conflicting reports. Aggregate exports contain neither keys nor raw features.
export async function evaluatePreferences(reviews, history) {
  const held = new Set(reviews.map(r => r.episode).filter(Boolean))
  const videos = new Set(Object.keys(history.signals).map(key => key.split(':')[0]))
  const excluded = new Set()
  for (const video of videos) {
    if (held.has(await episodeKey(video))) excluded.add(video)
  }
  return evaluateEpisodes(reviews, history, excluded)
}

function compareOrder(episodes, mode, profile) {
  const paired = episodes.filter(e => e.lists[mode].length >= 2 && e.lists[mode].every(r => r.features))
  const summary = { training: profile.episodes, pairs: profile.pairs, active: profile.active,
    eligible: paired.length, tested: 0, changed: 0, wins: 0, losses: 0 }
  if (!profile.active || !paired.length) return summary
  const ranked = paired.map(e => {
    const rows = e.lists[mode]
    const next = preferenceOrder(rows, profile)
    if (next.some((row, i) => row !== rows[i])) summary.changed++
    if (next[0].passed !== rows[0].passed) {
      if (next[0].passed) summary.wins++
      else summary.losses++
    }
    return { lists: { [mode]: next } }
  })
  const measure = items => ({
    first: items.filter(e => e.lists[mode][0].passed).length,
    intro: items.filter(e => e.lists[mode][0].votes[0] === '1').length,
    topThree: items.filter(e => e.lists[mode].slice(0, 3).some(r => r.passed)).length,
    order: stats(items, mode).order,
  })
  return { ...summary, tested: paired.length, original: measure(paired), personal: measure(ranked) }
}

export function evaluateEpisodes(reviews, history, excluded) {
  const groups = new Map()
  for (const review of reviews) {
    if (!review.episode) continue
    if (!groups.has(review.cohort)) groups.set(review.cohort, new Map())
    const byEpisode = groups.get(review.cohort)
    const key = review.episode
    if (!byEpisode.has(key)) byEpisode.set(key, review)
    else if (JSON.stringify(byEpisode.get(key)?.lists) !== JSON.stringify(review.lists)) byEpisode.set(key, null)
  }
  return Array.from(groups, ([cohort, sources]) => {
    const episodes = [...sources.values()].filter(Boolean)
    let generalWins = 0, humorWins = 0, ties = 0, delta = 0
    for (const { lists } of episodes) {
      if (!lists.general.length || !lists.humor.length) continue
      const rate = rows => rows.filter(r => r.passed).length / rows.length
      const diff = rate(lists.humor) - rate(lists.general)
      if (diff > 0) humorWins++
      else if (diff < 0) generalWins++
      else ties++
      delta += diff
    }
    const paired = generalWins + humorWins + ties
    const comparison = history && episodes.length ? Object.fromEntries(modes.map(mode =>
      [mode, compareOrder(episodes, mode, fitPreferences(history, episodes[0].key, mode, excluded))])) : null
    return { cohort, comparison, episodes: episodes.length, conflicts: sources.size - episodes.length,
      unique: episodes.reduce((total, row) => total + row.unique, 0),
      general: stats(episodes, 'general'), humor: stats(episodes, 'humor'),
      generalWins, humorWins, ties, paired, delta: paired ? delta / paired : null }
  })
}
