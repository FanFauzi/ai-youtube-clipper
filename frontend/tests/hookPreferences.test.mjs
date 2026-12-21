import test from 'node:test'
import assert from 'node:assert/strict'
import { hookFeatures, fitPreferences, preferenceOrder, trainingSignal } from '../src/hookPreferences.js'
import { episodeKey, readReview, evaluatePreferences } from '../src/episodeEvaluation.js'
import { summarizeReview } from '../src/reviewSamples.js'
import { readHistory, updateRating } from '../src/momentRatings.js'

const settings = { start: 0, end: null, seconds: 60, duration_mode: 'fixed', refine_hooks: false }
const first = 'abcdefghijk', second = '12345678901', held = 'ABCDEFGHIJK'
const cohort = 'fixed:60:0'
function clip(i, question) {
  return { id: i*60000+'-'+(i+1)*60000, intro: question ? 'Apa rasanya kopi?' : 'Rasa kopi pahit.',
    closing: 'Selesai.', potential: { score: 90 }, text: 'teks rahasia' }
}
function training(video = first, invert = false) {
  const ratings = {}, signals = {}
  for (const [i, item] of [clip(0, false), clip(1, true)].entries()) {
    const key = video + ':' + item.id
    ratings[key] = Boolean(i) !== invert ? 'yes' : 'intro'
    signals[key] = trainingSignal(settings, 'general', item)
  }
  return { ratings, signals }
}
async function report(video, invert = false) {
  const general = [clip(0, false), clip(1, true)]
  const answers = Object.fromEntries(general.map(({ id }, i) =>
    [id, { intro: Boolean(i) !== invert, context: true, payoff: true, ending: true }]))
  const episode = { key: await episodeKey(video), independent: true }
  return summarizeReview({ groups: { general, humor: [] }, settings, episode, samples: general }, answers)
}

test('only matched pairs teach the model, with equal weight per video', () => {
  const a = training(), b = training(second, true)
  const profile = fitPreferences(a, cohort, 'general')
  assert.equal(profile.active, true)
  assert.equal(profile.pairs, 1)
  assert.equal(fitPreferences(a, cohort, 'humor').active, false)
  assert.equal(fitPreferences(a, 'fixed:30:0', 'general').active, false)
  assert.equal(fitPreferences(a, cohort, 'general', new Set([first])).active, false)
  for (let i = 2; i < 7; i++) {
    const key = first+':'+clip(i, true).id
    a.ratings[key] = 'yes'
    a.signals[key] = trainingSignal(settings, 'general', clip(i, true))
  }
  const tied = fitPreferences({ ratings: { ...a.ratings, ...b.ratings }, signals: { ...a.signals, ...b.signals } }, cohort, 'general')
  assert.equal(tied.episodes, 2)
  assert.equal(tied.active, false)
  delete a.ratings[first+':'+clip(0, false).id]
  assert.equal(fitPreferences(a, cohort, 'general').active, false)
})

test('only order changes, preserving intervals, the tail and original tie order', () => {
  const rows = Array.from({ length: 7 }, (_, i) => clip(i, i === 2 || i >= 5))
  const original = structuredClone(rows)
  const ranked = preferenceOrder(rows, fitPreferences(training(), cohort, 'general'))
  assert.deepEqual(ranked, [rows[2], rows[0], rows[1], ...rows.slice(3)])
  assert.deepEqual(rows, original)
  assert.strictEqual(ranked[0], rows[2])
  assert.equal(hookFeatures({ ...rows[2], cuts_caption: true })[6], 0)
})

test('exclude ALL test videos before fitting, compare original and personalized first picks on identical clips', async () => {
  const testA = readReview(await report(held)), testB = readReview(await report(second, true))
  const tr = training()
  const [group] = await evaluatePreferences([testA, testA, testB], tr)
  assert.equal(group.episodes, 2)
  assert.equal(group.general.counts.intro, 2)
  const result = group.comparison.general
  assert.equal(result.tested, 2)
  assert.equal(result.wins, 1)
  assert.equal(result.losses, 1)
  assert.equal(result.changed, 2)
  assert.equal(result.personal.order, 0.5)
  assert.equal(group.comparison.humor.tested, 0)
  assert.ok(!JSON.stringify(group).includes(testA.episode))
  const [excluded] = await evaluatePreferences([testA, testB], training(second))
  assert.equal(excluded.comparison.general.training, 0)
  assert.equal(excluded.comparison.general.tested, 0)
  const [conflict] = await evaluatePreferences([testA, readReview(await report(held, true))], tr)
  assert.equal(conflict.conflicts, 1)
})

test('reject malformed signals and keep legacy reports descriptive only', async () => {
  const data = await report(held)
  assert.doesNotMatch(JSON.stringify(data), /rahasia|kopi/)
  data.results.general.rows[0].features[0] = 2
  assert.throws(() => readReview(data))
  delete data.version
  for (const r of data.results.general.rows) delete r.features
  const [group] = await evaluatePreferences([readReview(data)], training())
  assert.equal(group.general.passed, 1)
  assert.equal(group.comparison.general.eligible, 0)
  assert.equal(group.comparison.general.tested, 0)
})

test('storage removes features on unrating, retains old votes and stores no transcript', t => {
  let raw = JSON.stringify([[first+':0-60000', 'yes']])
  Object.defineProperty(globalThis, 'localStorage', { configurable: true,
    value: { getItem: () => raw, setItem: (_, value) => { raw = value }, removeItem: () => { raw = null } } })
  t.after(() => { delete globalThis.localStorage })
  const old = readHistory()
  const key = second+':0-60000'
  updateRating(old.ratings, key, 'no', old.signals, trainingSignal(settings, 'general', clip(0, true)))
  assert.doesNotMatch(raw, /rahasia|kopi/)
  const h = readHistory()
  assert.equal(Object.keys(h.signals).length, 1)
  updateRating(h.ratings, key, null, h.signals)
  assert.deepEqual(readHistory(), old)
  updateRating({}, null, null)
  assert.equal(raw, null)
})
