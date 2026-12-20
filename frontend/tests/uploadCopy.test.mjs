import test from 'node:test'
import assert from 'node:assert/strict'
import { copyHints, descriptionFor, socialContent, socialDraft, sourceRender, termChoice, uploadFields, validateCopy } from '../src/uploadCopy.js'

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

test('use the render id or an exact source match on older servers', () => {
  const clips = [{ id: 7, title: 'Demo' }, { id: 17, title: 'Demo' }]
  const post = { source: 'Demo · #17' }
  assert.equal(sourceRender(post, clips), 17)
  assert.equal(sourceRender({ ...post, render_id: null }, clips), null)
  assert.equal(sourceRender({ ...post, render_id: 7 }, clips), 7)
  assert.equal(sourceRender({ source: 'Video · #17' }, clips), undefined)
})

test('social posts keep the project paragraphs, hashtags, tags and destination settings', () => {
  const copy = uploadFields({ title: 'Coba', description: 'Konteks #Kopi.', prompt: 'Bagaimana?',
    hashtags: '#Shorts #Kopi_Susu #茶2', tags: 'kopi, susu' })
  const draft = { ...copy, visibility: 'private', kids: false, targets: ['youtube'] }
  const content = socialContent(draft)
  assert.equal(content.caption, 'Konteks #Kopi.\n\nBagaimana?\n\n#Shorts #Kopi_Susu #茶2')
  assert.equal(content.caption, descriptionFor(draft))
  assert.deepEqual(socialDraft(content), draft)
  assert.equal(socialContent({ ...draft, hashtags: '' }).caption, copy.description)
})

test('legacy captions keep inline tags and arbitrary paragraphs intact', () => {
  for (const caption of ['', 'A #B', 'A\n#B', 'A\n\n#B dan C', 'A\n\n#D\n#E', 'A\n\n\n#B', '#' + 'x'.repeat(300)]) {
    const draft = socialDraft({ caption })
    assert.deepEqual(draft, { description: caption, hashtags: '' })
    assert.deepEqual(socialContent(draft), { caption })
  }
  assert.deepEqual(socialDraft({ caption: '#Solo' }), { description: '', hashtags: '#Solo' })
})

test('both editors count the separator and hashtags toward the caption limit', () => {
  const draft = { title: '', description: 'a'.repeat(4996), hashtags: '#x', tags: '' }
  assert.equal(validateCopy(draft), '')
  assert.match(validateCopy({ ...draft, hashtags: '#xx' }), /5\.000/)
  assert.match(validateCopy({ ...draft, description: '', hashtags: '#A, #B' }), /spasi/)
})
