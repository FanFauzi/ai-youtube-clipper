import test from 'node:test'
import assert from 'node:assert/strict'
import { focusAt, maxPoints, setFocus } from '../src/focusPoints.js'

test('manual positions follow the clip clock and hold outside both ends', () => {
  const a = { x: .25, y: .5 }, b = { x: .75, y: 1 }
  const points = setFocus(setFocus([], 3, b), 1, a)
  assert.deepEqual(focusAt([], 0, b), b)
  assert.deepEqual(focusAt(points, 0), a)
  assert.deepEqual(focusAt(points, 2), { x: .5, y: .75 })
  assert.deepEqual(focusAt(points, 4), b)
  assert.equal(setFocus(points, 1, b).length, 2)
  assert.deepEqual(focusAt(points, 1), a)
})

test('only existing points can change once the timeline is full', () => {
  const points = Array.from({ length: maxPoints }, (_, at) => ({ at, x: .5, y: .5 }))
  assert.equal(setFocus(points, 40, { x: .7, y: .7 }), points)
  assert.equal(setFocus(points, 0, { x: .7, y: .7 })[0].x, .7)
})
