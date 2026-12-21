import test from 'node:test'
import assert from 'node:assert/strict'
import { loadArchive, saveReview, removeReview } from '../src/reviewArchive.js'
import { summarizeReview } from '../src/reviewSamples.js'
import { evaluateEpisodes, evaluatePreferences, readReview } from '../src/episodeEvaluation.js'
import { trainingProgress, trainingSignal } from '../src/hookPreferences.js'

const settings = { seconds: 30, duration_mode: 'fixed', refine_hooks: false, start: 0, end: null }
const clip = i => ({ id: i*30000 + '-' + (i+1)*30000, intro: i === 3 ? 'Apakah ada pertanyaan?' : 'Kalimat biasa saja.',
  text: 'rahasia', closing: 'Selesai.', potential: { score: 84 } })

function report(n, hit = 3) {
  const general = [0, 1, 2, 3, 4].map(clip)
  const answers = Object.fromEntries(general.map(({ id }, i) =>
    [id, { intro: i === hit, context: true, payoff: true, ending: true }]))
  const episode = { independent: true, key: n.toString(16).padStart(64, '0') }
  return summarizeReview({ groups: { general, humor: [] }, samples: general, episode, settings: { ...settings } }, answers)
}

function storage(t) {
  const map = new Map()
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    get length() { return map.size },
    key: i => [...map.keys()][i], getItem: id => map.get(id) ?? null,
    setItem: (id, data) => map.set(id, data), removeItem: id => map.delete(id),
  } })
  t.after(() => { delete globalThis.localStorage })
  return map
}

test('archive only independent tests, strip text and keep original on duplicate or conflict', t => {
  const store = storage(t)
  const r = report(1)
  r.settings.srt = 'rahasia'
  r.results.general.rows[0].answers.private = 'rahasia'
  r.episode.url = 'rahasia'
  saveReview(r)
  assert.match(saveReview(r), /sudah tersimpan/)
  assert.match(saveReview(report(1, 1)), /Arsip lama/)
  assert.equal(store.size, 1)
  assert.doesNotMatch([...store.values()][0], /rahasia|Kalimat|pertanyaan/)
  const [entry] = loadArchive().entries
  assert.deepEqual(readReview(entry.data), readReview(report(1)))
  assert.equal(evaluateEpisodes([entry.review, readReview(r)])[0].episodes, 1)
  r.episode.independent = false
  assert.throws(() => saveReview(r))
  assert.throws(() => removeReview('clipforge.momentRatings.v1'))
  removeReview(entry.id)
  assert.equal(loadArchive().entries.length, 0)
})

test('storage full, malformed or blocked never silently destroys earlier reviews', t => {
  const map = storage(t)
  for (let i = 0; i < 50; i++) saveReview(report(i))
  assert.match(saveReview(report(51)), /penuh/)
  map.set([...map.keys()][0], '{')
  assert.equal(loadArchive().entries.filter(e => e.review).length, 49)
  assert.equal(loadArchive().entries.filter(e => e.damaged).length, 1)
  delete globalThis.localStorage
  assert.ok(loadArchive().error)
  assert.match(saveReview(report(2)), /Tidak bisa/)
})

test('count episodes that benefit from changing the top three separately from those with no match', async () => {
  const reviews = [report(1, 2), report(2, 3), report(3, -1)].map(readReview)
  const [base] = evaluateEpisodes(reviews)
  assert.deepEqual([base.general.topThree, base.general.missed, base.general.noMatch], [1, 1, 1])
  assert.equal(base.humor.noMatch, 0)
  const history = { ratings: { 'abcdefghijk:0-30000': 'no', 'abcdefghijk:90000-120000': 'yes' },
    signals: { 'abcdefghijk:0-30000': trainingSignal(settings, 'general', clip(0)),
      'abcdefghijk:90000-120000': trainingSignal(settings, 'general', clip(3)) } }
  const [tested] = await evaluatePreferences([reviews[1]], history)
  assert.equal(tested.comparison.general.original.topThree, 0)
  assert.equal(tested.comparison.general.personal.topThree, 1)
  assert.equal(tested.comparison.general.personal.first, 0)
})

test('training progress isolates the current episode and detects identical feature sets', () => {
  const history = { ratings: {}, signals: {} }
  const progress = () => trainingProgress(history, settings, 'general', 'abcdefghijk')
  for (const [i, vote] of ['yes', 'intro', 'no', 'yes'].entries()) {
    const key = 'abcdefghijk:' + clip(i).id
    history.ratings[key] = vote
    history.signals[key] = trainingSignal(settings, i === 2 ? 'humor' : 'general', clip(i))
    assert.equal(progress().usable, i === 3)
  }
  assert.deepEqual(progress(), { positive: 2, negative: 1, usable: true })
  assert.equal(trainingProgress(history, settings, 'general', '12345678901').positive, 0)
  assert.equal(trainingProgress(history, { ...settings, seconds: 60 }, 'general', 'abcdefghijk').negative, 0)
})
