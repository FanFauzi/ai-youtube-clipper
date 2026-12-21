import test from 'node:test'
import assert from 'node:assert/strict'
import { checkIntervals, complete, prepareReview, summarizeReview } from '../src/reviewSamples.js'

const query = { start: 0, end: null, seconds: 60, duration_mode: 'fixed', refine_hooks: false,
  source_url: 'private', topic: 'private', srt: 'private' }
const clip = start => ({
  start, end: start + 60, fixed_seconds: 60, id: start * 1000 + '-' + (start + 60) * 1000,
  text: 'private', intro: 'private', potential: { score: 72 }, reasons: ['private'],
})
const search = (humor, starts) => ({ humor, cached: true, url: 'private', source: 'SRT',
  duration: 600, language: 'und', clips: starts.map(clip) })
const yes = { intro: true, context: true, payoff: true, ending: true }

test('shuffle only the top five per focus and hide ranking signals without changing the source', () => {
  const primary = search(true, [60, 120, 180, 240, 300, 360])
  const other = search(false, [0, 60])
  const { samples, groups } = prepareReview(primary, other, query, () => 0)
  assert.deepEqual(samples.map(row => row.start), [60, 120, 180, 240, 300, 0])
  assert.ok(samples.every(row => !('potential' in row || 'hook' in row || 'reasons' in row)))
  assert.equal(groups.humor.length, 5)
  assert.deepEqual(primary.clips.map(row => row.start), [60, 120, 180, 240, 300, 360])
})

test('shared interval gets one verdict across both groups and report excludes private inputs', () => {
  const review = prepareReview(search(false, [0, 60]), search(true, [60]), query)
  const answers = { '0-60000': { ...yes, ending: false } }
  assert.equal(complete({ intro: true }), false)
  assert.equal(summarizeReview(review, answers), null)
  answers['60000-120000'] = yes
  const report = summarizeReview(review, answers)
  assert.equal(report.reviewed, 2)
  assert.equal(report.results.general.passed, 1)
  assert.equal(report.results.general.counts.ending, 1)
  assert.equal(report.results.general.counts.context, 2)
  assert.equal(report.results.humor.passed, 1)
  assert.equal(report.results.humor.rows[0].rank, 1)
  assert.ok(!JSON.stringify(report).includes('private'))
})

test('empty focus gets no invented samples or denominator', () => {
  const none = search(true, [])
  const result = prepareReview(none, search(false, [0]), query)
  const report = summarizeReview(result, { '0-60000': yes })
  assert.equal(report.results.humor.available, 0)
  assert.equal(report.results.general.available, 1)
  assert.equal(summarizeReview(prepareReview(none, search(false, []), query), {}), null)
})

test('reject stale or mismatched sources and invalid duration before comparison', () => {
  const a = search(true, [0])
  const b = search(false, [60])
  for (const change of [{ humor: true }, { cached: false }, { url: 'other' }, { duration: 590 },
    { source: 'other' }, { language: 'other' }]) {
    assert.throws(() => prepareReview(a, { ...b, ...change }, query))
  }
  assert.throws(() => prepareReview(a, b, { ...query, seconds: 30 }))
  assert.throws(() => checkIntervals([{ ...clip(0), id: '0-59999' }], 60))
  assert.throws(() => checkIntervals([{ ...clip(0), end: 59, id: '0-59000' }], 60))
  checkIntervals([{ id: '1500-17500', start: 1.5, end: 17.5 }], null)
})

test('editorial preview checks the mode and both inclusive duration limits', () => {
  for (const length of [59999, 60000, 120000, 120001]) {
    const clip = { id: '101-' + (101+length), start: .101, end: (101+length)/1000, editorial: true }
    if (length < 60000 || length > 120000) assert.throws(() => checkIntervals([clip], null, true))
    else checkIntervals([clip], null, true)
    assert.throws(() => checkIntervals([{ ...clip, editorial: false }], null, true))
  }
})
