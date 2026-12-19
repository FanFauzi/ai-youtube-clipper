import test from 'node:test'
import assert from 'node:assert/strict'
import { copyHints, termChoice, uploadFields } from '../src/uploadCopy.js'

test('applying a suggestion only sets upload text and includes one prompt', () => {
  const draft = { title: 'Manual', headline: 'Poster', frame: 0.8, visibility: 'Pribadi' }
  const variant = { kind: 'setup', title: 'Pembuka…', description: 'Konteks.', prompt: 'Lalu?',
    hashtags: '#Shorts', tags: 'topik', frame: 0, headline: 'Ganti' }
  assert.deepEqual({ ...draft, ...uploadFields(variant) }, {
    ...draft, title: 'Pembuka…', description: 'Konteks.\n\nLalu?', hashtags: '#Shorts', tags: 'topik',
  })
  assert.equal(uploadFields({ ...variant, prompt: '' }).description, 'Konteks.')
})

test('toggle full terms case-insensitively while retaining other manual terms', () => {
  assert.deepEqual(termChoice('#GTA6 #gta #GTA', 'hashtags', '#GTA'), { selected: true, value: '#GTA6' })
  assert.deepEqual(termChoice('game, kopi hitam', 'tags', 'Kopi'), {
    selected: false, value: 'game, kopi hitam, Kopi',
  })
  assert.equal(termChoice('kopi hitam, game', 'tags', 'Kopi Hitam').value, 'game')
})

test('editor warns about duplicate hashtags across caption and field, and repeated tags', () => {
  const draft = { title: 'Kopi?', description: 'Coba #KopiSusu', hashtags: '#Kopi', tags: 'Kopi, kopi susu' }
  assert.deepEqual(copyHints(draft), [])
  assert.equal(copyHints({ ...draft, hashtags: '#kopisusu', tags: 'Kopi, kopi' }).length, 2)
  assert.equal(copyHints({ ...draft, title: 'x'.repeat(81) }).length, 2)
})
