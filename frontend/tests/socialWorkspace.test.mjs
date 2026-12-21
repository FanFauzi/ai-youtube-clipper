import assert from 'node:assert/strict'
import test from 'node:test'
import { filterPosts, needsReview } from '../src/socialWorkspace.js'

const draft = { content: { title: '' }, source: 'Panggung.mp4', state: 'draft', deliveries: {} }
const sent = { content: { title: 'Kopi pagi' }, state: 'finished', deliveries: { youtube: { state: 'published' } } }
const failed = { ...sent, deliveries: { ...sent.deliveries, facebook: { state: 'failed' } } }

test('search matches titles or files with the active status and preserves list order', () => {
  const posts = [draft, sent, failed]
  assert.deepEqual(filterPosts(posts, ' pangGUNG ', 'draft'), [draft])
  assert.deepEqual(filterPosts(posts, 'PAGI', 'draft'), [])
  assert.deepEqual(filterPosts(posts, ' kopi ', 'finished'), [sent, failed])
  assert.deepEqual(filterPosts(posts, '', ''), posts)
})

test('review highlights partial delivery problems without treating in-flight posts as finished', () => {
  assert.deepEqual(filterPosts([draft, sent, failed], '', 'review'), [failed])
  for (const state of ['failed', 'uncertain', 'rejected']) {
    assert.ok(needsReview({ ...sent, deliveries: { tiktok: { state } } }))
  }
  assert.equal(needsReview({ ...failed, state: 'sending' }), false)
  assert.equal(needsReview({ ...sent, deliveries: { tiktok: { state: 'inbox' } } }), false)
})
