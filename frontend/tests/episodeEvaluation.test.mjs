import { test } from 'node:test'
import assert from 'node:assert/strict'
import { episodeKey, evaluateEpisodes, readReview } from '../src/episodeEvaluation.js'
import { prepareReview, summarizeReview } from '../src/reviewSamples.js'

const key = 'a'.repeat(64)
const settings = { start: 0, end: null, seconds: 60, duration_mode: 'fixed', refine_hooks: false }
function fixture(general, humor, id = key) {
  const answers = {}
  function search(values, offset) {
    const clips = values.map((yes, i) => {
      const start = (offset + i) * 60
      const id = start * 1000 + '-' + (start + 60) * 1000
      answers[id] = { intro: true, context: true, payoff: true, ending: Boolean(yes) }
      return { id, start, end: start + 60, fixed_seconds: 60, potential: { score: 80 } }
    })
    return { clips, cached: true, humor: Boolean(offset), url: 'private' }
  }
  const review = prepareReview(search(general, 0), search(humor, 5), settings)
  review.episode = { key: id, independent: true }
  return summarizeReview(review, answers)
}

test('episode key matches the same source across sessions without revealing its ID', async () => {
  const first = await episodeKey('abc12345678')
  assert.match(first, /^[a-f0-9]{64}$/)
  assert.equal(first, await episodeKey('abc12345678'))
  assert.notEqual(first, await episodeKey('ABC12345678'))
  await assert.rejects(episodeKey(''))
})

test('ordinary, legacy and repeated submissions never inflate episode counts', () => {
  const report = fixture([1, 0], [0, 1])
  const a = readReview(report)
  delete report.episode
  const legacy = readReview(report)
  assert.equal(legacy.legacy, true)
  const regular = readReview({ ...report, episode: { independent: false } })
  assert.deepEqual(evaluateEpisodes([legacy, regular]), [])
  const [group] = evaluateEpisodes([a, a, legacy, regular])
  assert.equal(group.episodes, 1)
  assert.equal(group.unique, 4)
  assert.equal(group.ties, 1)
  assert.equal(group.general.order, 1)
  assert.equal(group.humor.order, 0)
  assert.ok(!JSON.stringify(group).includes(key))
})

test('exclude conflicting tests within a cohort and separate duration or refinement settings', () => {
  const a = fixture([1], [1]), b = fixture([0], [1])
  const flex = { ...a, settings: { ...settings, duration_mode: 'flexible' } }
  const refine = { ...a, settings: { ...settings, refine_hooks: true } }
  const groups = evaluateEpisodes([a, b, a, flex, refine].map(readReview))
  assert.equal(groups.length, 3)
  assert.equal(groups[0].conflicts, 1)
  assert.equal(groups[0].episodes, 0)
  assert.equal(groups[1].episodes, 1)
  assert.equal(groups[2].episodes, 1)
})

test('pair by episode with equal weights, retain empty lists in coverage only', () => {
  const [g] = evaluateEpisodes([
    fixture([0], [1]), fixture([1, 1, 0, 0], [0], 'b'.repeat(64)), fixture([1], [], 'c'.repeat(64)),
  ].map(readReview))
  assert.deepEqual([g.episodes, g.paired, g.humor.covered], [3, 2, 2])
  assert.equal(g.delta, 0.25)
  assert.equal(g.general.informative, 1)
  assert.equal(g.humor.order, null)
  assert.equal(evaluateEpisodes([readReview(fixture([0], []))])[0].delta, null)
})

test('shared interval counts once and inconsistent ratings or invalid ranges are rejected', () => {
  const a = fixture([1, 0], [1, 0])
  const [first, second] = a.results.humor.rows
  first.interval_ms = a.results.general.rows[0].interval_ms
  a.reviewed--
  assert.equal(readReview(a).unique, 3)
  second.interval_ms = first.interval_ms
  assert.throws(() => readReview(a))
  for (const change of [
    r => { r.results.humor.rows[0].interval_ms = '60000-120000' },
    r => { r.results.humor.rows[0].interval_ms = '1-60000' },
    r => { r.results.general.passed = 0 },
    r => { r.results.humor.rows[0].answers.intro = 'yes' },
    r => { r.results.general.rows[1].rank = 1 },
    r => { r.episode.key = 'private' },
  ]) {
    const r = fixture([1, 0], [1])
    change(r)
    assert.throws(() => readReview(r))
  }
})
