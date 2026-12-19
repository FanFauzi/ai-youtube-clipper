import { test } from 'node:test'
import assert from 'node:assert/strict'
import { planEdit, previewStart } from '../src/editorCommands.js'
import { defaults, templates } from '../src/subtitleTemplates.js'

const original = { ...defaults, layout: 'portrait', auto: false, burn: false, resolution: 1080,
  focus_points: [{ at: 1, x: .2, y: .3 }], effects: { sfx: 'chime', track: 'b'.repeat(64), music: 'off' } }
const edit = (text, settings = original) => planEdit(text, settings, 15)

test('one Indonesian instruction proposes all four controls without mutating the editor', () => {
  const before = structuredClone(original)
  const plan = edit('Tolong zoom 12% dari detik 3 sampai 5, gunakan subtitle podcast warna putih di bawah, ' +
    'transisi pudar hitam 0,5 detik dan tambahkan musik santai dengan volume 15 persen.')
  assert.equal(plan.error, undefined)
  assert.equal(plan.changes.length, 4)
  assert.deepEqual(plan.settings, { ...original, burn: true, style: 'karaoke',
    subtitle: { ...templates[0].subtitle, color: '#FFFFFF', position: 76 },
    effects: { sfx: 'chime', zoom: 'manual', amount: 12, start: 3, end: 5,
      transition: 'black', fade: .5, music: 'calm', music_volume: 15 } })
  assert.deepEqual(original, before)
  assert.equal(templates[0].subtitle.position, 71)
})

test('relative times, decimal commas and preview windows respect clip boundaries', () => {
  const gentle = edit('pakai subtitle kuning dan zoom perlahan pada detik 3–5').settings
  assert.equal(gentle.effects.amount, 6)
  assert.equal(gentle.effects.start, 3)
  assert.equal(gentle.effects.end, 5)
  assert.equal(gentle.subtitle.color, '#FFE83C')
  const plan = edit('Zoom detik 6,2–8,4 sebesar 20%')
  assert.equal(previewStart(plan, 15, 7, 'auto'), 5.3)
  assert.equal(previewStart(plan, 15, 7, 'start'), 0)
  assert.equal(previewStart(plan, 15, 7, 'end'), 11)
  assert.equal(previewStart(plan, 15, 14, 'current'), 11)
  assert.equal(previewStart(plan, 3, 1, 'end'), 0)
  assert.equal(edit('zoom 12% detik 1-3').settings.effects.end, 3)
  assert.equal(edit('zoom 25% dari 14,7 hingga 15 detik').settings.effects.end, 15)
})

test('ambiguous, partial, unsupported or out-of-range requests never return a partial edit', () => {
  assert.equal(edit('   '), null)
  for (const invalid of ['zoom 2%', 'zoom 26%', 'zoom 1-1.2', 'zoom 1-16', 'zoom 3-1', 'zoom 3.45-4',
    'musik energik 80%', 'musik rock', 'musik santai, terbitkan video', 'subtitle merah biru',
    'subtitle gaming podcast', 'subtitle ukuran 65', 'subtitle podcast hapus klip', 'transisi hitam 0,02',
    'musik santai dan tanpa musik', 'transisi putih 1,1', 'zoom 10% lalu zoom 12%', 'a'.repeat(401)]) {
    const plan = edit(invalid)
    assert.ok(plan.error, invalid)
    assert.equal(plan.settings, undefined)
  }
})

test('only portrait and gaming support zoom, turning it off always works', () => {
  for (const layout of ['split', 'screen']) {
    assert.ok(edit('zoom otomatis', { ...original, layout }).error)
    assert.equal(edit('tanpa zoom', { ...original, layout }).settings.effects.zoom, 'off')
  }
  const plan = edit('zoom otomatis 15%', { ...original, layout: 'gaming' })
  assert.equal(plan.settings.effects.zoom, 'auto')
  assert.match(plan.changes[0], /kamera/)
})

test('changes to volume keep the existing track, specifying a preset replaces it', () => {
  const local = edit('atur volume musik menjadi 20% tanpa redam').settings
  assert.deepEqual(local.effects, { ...original.effects, music_volume: 20, duck: false })
  assert.equal(edit('musik 30%', { ...original, effects: {} }).settings, undefined)
  const builtIn = edit('musik energik 25% redam saat dialog', local).settings
  assert.deepEqual(builtIn.effects, { sfx: 'chime', music: 'pulse', music_volume: 25, duck: true })
  const disabled = edit('Matikan musik; tanpa subtitle\nnonaktifkan transisi dan hapus zoom').settings
  assert.deepEqual(disabled.effects, { sfx: 'chime', music: 'off', transition: 'off', zoom: 'off' })
  assert.equal(disabled.burn, false)
})

test('presets, styles, custom colors and fonts can be combined or adjusted later', () => {
  const gaming = edit('pakai template gaming').settings
  assert.deepEqual(gaming.subtitle, templates[1].subtitle)
  const updated = edit('subtitle karaoke font Georgia warna #ffeeaa dan ukuran 50 di tengah', gaming).settings
  assert.equal(updated.style, 'karaoke')
  assert.deepEqual(updated.subtitle, { ...gaming.subtitle, color: '#FFEEAA', font: 'Georgia', size: 50, position: 50 })
  assert.deepEqual(edit('subtitle edukasi').settings.subtitle, templates[2].subtitle)
  assert.deepEqual(updated.effects, original.effects)
})
