import test from 'node:test'
import assert from 'node:assert/strict'
import { graphicsProblem, newLabel, suggestions } from '../src/motionGraphics.js'

test('title and keyword choices come from the clip and exclude sound cues', () => {
  const { title, keywords } = suggestions('[tertawa] Kenapa GTA seru? Lihat pesawat dan pesawat lain.')
  assert.equal(title, 'Kenapa GTA seru?')
  assert.ok(keywords.includes('pesawat') && keywords.includes('GTA'))
  assert.ok(!keywords.includes('tertawa'))
  assert.ok(suggestions('Klip panjang '.repeat(30)).title.length <= 64)
})

test('speaker labels require a name and bounded time inside the clip', () => {
  const label = newLabel(9.9, 10)
  assert.deepEqual(label, { name: '', start: 9.5, end: 10 })
  const problem = (fields) => graphicsProblem({ labels: [{ ...label, name: 'Rani', ...fields }], keywords: '' }, 10)
  assert.equal(problem({}), '')
  for (const patch of [{ name: '' }, { end: 11 }, { start: '' }, { end: 9.7 }]) assert.ok(problem(patch))
})

test('empty overlays are optional, keyword lists are bounded', () => {
  assert.equal(graphicsProblem(null, 10), '')
  for (const keywords of ['a,'.repeat(9), 'a'.repeat(29), '!!']) {
    assert.ok(graphicsProblem({ labels: [], keywords }, 10))
  }
})
