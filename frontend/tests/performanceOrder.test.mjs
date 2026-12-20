import test from 'node:test'
import assert from 'node:assert/strict'
import { performanceOrder } from '../src/performanceOrder.js'
import { byRating } from '../src/momentRatings.js'

const clips = Array.from({ length: 8 }, (_, i) => ({ id: String(i), start: i*60, end: (i+1)*60 }))
const scores = Object.fromEntries(clips.map((clip, i) => [clip.id, { score: 68+i, delta: i-4 }]))

test('only adjusts nearby evidence-backed candidates and preserves intervals', () => {
  const original = structuredClone(clips)
  const sorted = performanceOrder(clips, scores)
  assert.notDeepEqual(sorted, clips)
  assert.deepEqual(clips, original)
  assert.equal(new Set(sorted).size, clips.length)
  sorted.forEach((clip, i) => {
    assert.ok(Math.abs(i-Number(clip.id)) <= 3)
    assert.equal(clip.end - clip.start, 60)
  })
  const personal = byRating(sorted, { 'sample:0': 'yes', 'sample:1': 'no' }, 'sample')
  assert.equal(personal[0].id, '0')
  assert.equal(personal.at(-1).id, '1')
})

test('ties, missing evidence and unchanged adjustments retain editorial order', () => {
  assert.equal(performanceOrder(clips, {}), clips)
  assert.deepEqual(performanceOrder(clips, { '1': scores['1'] }), clips)
  for (const change of [{ delta: -4 }, { score: 68 }]) {
    const comparable = { '0': scores['0'], '1': { ...scores['1'], ...change } }
    assert.deepEqual(performanceOrder(clips, comparable), clips)
  }
})
