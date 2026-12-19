import assert from 'node:assert/strict'
import test from 'node:test'
import { byRating, readRatings, updateRating } from '../src/momentRatings.js'

test('votes are local to the source and interval, and preserve the original order on ties', () => {
  const clips = ['1-2', '2-3', '3-4', '4-5'].map(id => ({ id }))
  const votes = { 'abcdefghijk:1-2': 'context', 'abcdefghijk:4-5': 'yes' }
  assert.deepEqual(byRating(clips, votes, 'abcdefghijk').map(c => c.id), ['4-5', '2-3', '3-4', '1-2'])
  assert.deepEqual(byRating(clips, votes, 'anotherclip'), clips)
  assert.equal(clips[0].id, '1-2')
})

test('storage is bounded and recoverable after corruption, deletion or denied access', () => {
  let raw = 'invalid'
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: () => raw,
    setItem: (_, value) => { raw = value },
    removeItem: () => { raw = null },
  } })
  assert.deepEqual(readRatings(), {})
  let votes = {}
  for (let i = 0; i <= 100; i++) {
    votes = updateRating(votes, 'abcdefghijk:' + i + '-200', 'yes').ratings
  }
  assert.equal(Object.keys(readRatings()).length, 100)
  assert.equal(readRatings()['abcdefghijk:0-200'], undefined)
  updateRating(votes, 'abcdefghijk:1-200', null)
  assert.equal(Object.keys(readRatings()).length, 99)
  updateRating({}, null, null)
  assert.equal(raw, null)
  delete globalThis.localStorage
  assert.equal(updateRating({}, 'abcdefghijk:1-200', 'context').saved, false)
})
