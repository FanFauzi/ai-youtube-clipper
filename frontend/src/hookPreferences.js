// Inputs are available at search time, before any blind answers or user ratings.
const cues = ['pertanyaan', 'angka', 'emosi', 'kontras', 'pengantar menggantung',
  'pembuka ringkas', 'akhir kalimat', 'takarir terpotong', 'reaksi dekat penutup', 'pergantian topik']

export function hookFeatures(clip) {
  const intro = (clip.intro || '').trim()
  const closing = (clip.closing || '').trim()
  const tail = clip.end - clip.hook?.payoff_end
  return [
    /\?|\b(kenapa|gimana|kok|mengapa|bagaimana|berapa|siapa|why|how)\b/i.test(intro),
    /\d/.test(intro),
    /!|\b(kaget|gila|lucu|aneh|takut|serius|parah|astaga|wow)\b/i.test(intro),
    /\b(tapi|malah|padahal|ternyata|justru|tiba-tiba|but|instead)\b/i.test(intro),
    /^(dan|terus|lalu|jadi|yang|karena|soalnya|and|then|because)\b/i.test(intro),
    intro.length >= 12 && intro.length <= 80,
    /[.!?]["”’)]?$/.test(closing) && !clip.cuts_caption,
    Boolean(clip.cuts_caption),
    tail >= 0 && tail <= 8,
    Boolean(clip.hook?.topic_change),
  ].map(Number)
}

export function validFeatures(values) {
  return Array.isArray(values) && values.length === cues.length && values.every(x => x === 0 || x === 1)
}

export function cohortKey({ duration_mode, seconds, refine_hooks }) {
  return [duration_mode, seconds, Number(refine_hooks)].join(':')
}

export function trainingSignal(settings, mode, clip) {
  return { cohort: cohortKey(settings), mode, features: hookFeatures(clip) }
}

export function validSignal(signal) {
  return typeof signal?.cohort === 'string' && /^(fixed|flexible):(15|30|60):[01]$/.test(signal.cohort) &&
    ['general', 'humor'].includes(signal.mode) && validFeatures(signal.features)
}

function groupedVotes(history, cohort, mode, excluded) {
  const videos = new Map()
  for (const [key, item] of Object.entries(history.signals)) {
    const video = key.split(':')[0]
    const vote = history.ratings[key]
    if (!vote || excluded.has(video) || item.cohort !== cohort || item.mode !== mode) continue
    if (!videos.has(video)) videos.set(video, [[], []])
    videos.get(video)[Number(vote === 'yes')].push(item.features)
  }
  return videos
}

// Mean difference across all within-video pairs, without enumerating them.
function differences(no, yes) {
  const average = (rows, i) => rows.reduce((sum, x) => sum + x[i], 0) / rows.length
  return cues.map((_, i) => average(yes, i) - average(no, i))
}

export function trainingProgress(history, settings, mode, video) {
  const votes = groupedVotes(history, cohortKey(settings), mode, new Set())
  const [no, yes] = votes.get(video) ?? [[], []]
  const paired = yes.length > 0 && no.length > 0
  return { positive: yes.length, negative: no.length, usable: paired && differences(no, yes).some(Boolean) }
}

export function fitPreferences(history, cohort, mode, excluded = new Set()) {
  const videos = groupedVotes(history, cohort, mode, excluded)
  const weights = cues.map(() => 0)
  let episodes = 0, pairs = 0
  for (const [no, yes] of videos.values()) {
    if (!yes.length || !no.length) continue
    const diff = differences(no, yes)
    if (!diff.some(Boolean)) continue
    episodes++
    pairs += yes.length * no.length
    diff.forEach((x, i) => { weights[i] += x })
  }
  const norm = weights.reduce((sum, w) => sum + Math.abs(w), 0)
  const active = norm > 1e-8
  const traits = cues.map((name, i) => ({ name, w: weights[i] }))
    .filter(t => Math.abs(t.w) > 1e-8).sort((a, b) => Math.abs(b.w) - Math.abs(a.w))
    .slice(0, 3).map(t => (t.w > 0 ? 'lebih sering ' : 'lebih jarang ') + t.name)
  return { episodes, pairs, active, traits, weights: weights.map(w => active ? w / norm : 0) }
}

// Rerank the same five candidates used in evaluation. A preference can offset
// at most three rank gaps. Preserve original order for ties and unseen signals.
export function preferenceOrder(rows, profile) {
  if (!profile.active) return rows
  const first = rows.slice(0, 5).map((row, index) => {
    const features = row.features ?? hookFeatures(row)
    const affinity = profile.weights.reduce((total, weight, i) => total + weight * features[i], 0)
    return { row, index, priority: 3 * affinity - index }
  })
  first.sort((a, b) => Math.abs(a.priority - b.priority) < 1e-8 ? a.index - b.index : b.priority - a.priority)
  return [...first.map(x => x.row), ...rows.slice(5)]
}
