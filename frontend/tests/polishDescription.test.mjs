import test from 'node:test'
import assert from 'node:assert/strict'
import { polishDescription } from '../src/polishDescription.js'
import { descriptionFor, socialContent, socialDraft } from '../src/uploadCopy.js'

test('separate a conversational hook from its explanation without inventing a claim', () => {
  const result = polishDescription('Nah, pernah nggak sih kamu gagal di level 7? Aku udah coba 12 kali.')
  assert.equal(result, 'Pernahkah kamu gagal di level 7?\n\nAku sudah coba 12 kali.')
  assert.equal(polishDescription(result), result)
})

test('keep negation, quantities, proper names, abbreviations, and speaker order', () => {
  const source = 'Jadi, gimana sih kalau baterai tinggal 2,5% ?\n\nRina nggak mau ganti HP seharga Rp1.500.000.\n\nKamu pernah nggak bisa main?'
  assert.equal(polishDescription(source),
    'Bagaimana kalau baterai tinggal 2,5%?\n\nRina enggak mau ganti HP seharga Rp1.500.000.\n\nKamu pernah enggak bisa main?')
  assert.equal(polishDescription('Dia bikin patung dari tanah liat yang kami bawa.'), 'Dia bikin patung dari tanah liat yang kami bawa.')
})

test('preserve quotations, links, credits, mentions, timecodes and hashtags', () => {
  const text = ['“Gimana sih caranya?”', 'Dika: aku udah sampai.', '00:31 gimana cara mulai?', 'Link https://example.test/aja?yang=ini',
    '@gimana udah siap?', '#gimana kita mulai?', 'How does it work? Here is the answer.'].join('\n')
  assert.equal(polishDescription(text), text)
})

test('project and social editors retain metadata and a single hashtag paragraph', () => {
  const post = { caption: 'Ee, kenapa sih kita perlu latihan?\n\n#Latihan #Tips', title: 'Judul', targets: ['youtube'] }
  const draft = socialDraft(post)
  const result = { ...draft, description: polishDescription(draft.description) }
  assert.equal(descriptionFor(result), 'Kenapa kita perlu latihan?\n\n#Latihan #Tips')
  assert.deepEqual(socialContent(result), { ...post, caption: descriptionFor(result) })
  assert.equal(draft.description, 'Ee, kenapa sih kita perlu latihan?')
})

test('phrases remain idiomatic, and multiline quoted dialogue stays verbatim', () => {
  assert.equal(polishDescription('Kamu pengen jadi pemain kayak gimana sih?'),
    'Kamu ingin jadi pemain seperti apa?')
  const quoted = '“Aku udah coba.\nGimana sih kalau kamu coba juga?\nAku nggak tahu.”'
  assert.equal(polishDescription(quoted), quoted)
})
