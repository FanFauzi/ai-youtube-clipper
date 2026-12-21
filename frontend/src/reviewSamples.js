import { hookFeatures } from './hookPreferences.js'

export const questions = {
  intro: 'Lima detik pertama menarik?',
  context: 'Konteksnya jelas?',
  payoff: 'Punchline terasa dan sesuai konteks?',
  ending: 'Penutupnya tuntas?',
}

export function checkIntervals(clips, fixedSeconds, quality = false) {
  for (const clip of clips) {
    const a = Math.round(clip.start * 1000), b = Math.round(clip.end * 1000)
    if ((quality && (!clip.editorial || b-a < 60000 || b-a > 120000)) || clip.id !== a + '-' + b || b <= a || (clip.fixed_seconds ?? null) !== fixedSeconds ||
        (fixedSeconds && b - a !== fixedSeconds * 1000)) {
      throw Error('Rentang kandidat berbeda dari pilihan durasi. Cari momen lagi.')
    }
  }
}

// Compare raw rankings before local preferences, audio or platform adjustments.
export function prepareReview(primary, other, query, random = Math.random) {
  if (!other.cached || primary.humor === other.humor ||
      ['url', 'source', 'duration', 'language'].some(key => primary[key] !== other[key])) {
    throw Error('Sumber pembanding berbeda.')
  }
  const [general, humor] = primary.humor ? [other, primary] : [primary, other]
  const groups = { general: general.clips.slice(0, 5), humor: humor.clips.slice(0, 5) }
  const unique = new Map()
  for (const clips of Object.values(groups)) {
    checkIntervals(clips, query.duration_mode === 'fixed' ? query.seconds : null)
    for (const { id, start, end, intro, text, closing } of clips) {
      if (!unique.has(id)) unique.set(id, { id, start, end, intro, text, closing })
    }
  }
  const samples = [...unique.values()]
  for (let i = samples.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1))
    const swap = samples[i]
    samples[i] = samples[j]
    samples[j] = swap
  }
  const { seconds, duration_mode, start, end, refine_hooks } = query
  return { groups, samples, settings: { seconds, duration_mode, start, end, refine_hooks } }
}

export function complete(answer) {
  return Object.keys(questions).every(key => typeof answer?.[key] === 'boolean')
}

export function summarizeReview({ groups, samples, settings, episode }, answers) {
  if (!samples.length || !samples.every(({ id }) => complete(answers[id]))) return null
  const criteria = Object.keys(questions)
  const results = {}
  for (const [mode, clips] of Object.entries(groups)) {
    const rows = clips.map(({ id, potential, hook }, rank) => ({
      features: hookFeatures(clips[rank]),
      interval_ms: id, rank: rank + 1, score: potential.score, inferred: Boolean(hook?.inferred),
      answers: answers[id], passed: criteria.every(key => answers[id][key]),
    }))
    results[mode] = {
      available: rows.length,
      passed: rows.filter(row => row.passed).length,
      counts: Object.fromEntries(criteria.map(key => [key, rows.filter(row => row.answers[key]).length])),
      rows,
    }
  }
  return { version: 2, settings, episode, reviewed: samples.length, results }
}
