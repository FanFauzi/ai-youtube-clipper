import test from 'node:test'
import assert from 'node:assert/strict'
import { applyPreset, cleanPreset, library, savePreset, textFrom } from '../src/stylePresets.js'

const preset = { saturation: 109, beat: 2, zoom: true, amount: 14, transition: 'white', fade: .33,
  text: { ...textFrom({ style: 'clean' }), style: 'karaoke' } }

test('reuse style across clips, leaving graphic labels, timing, framing and audio untouched', () => {
  const settings = { layout: 'portrait', burn: false, graphics: { title: 'A' }, resolution: 1080,
    effects: { music: 'off', track: 'old', sfx: 'pop', zoom: 'manual', end: 4 } }
  const next = applyPreset(settings, preset)
  assert.equal(next.burn, true)
  assert.equal(next.style, 'karaoke')
  assert.equal(next.resolution, 1080)
  assert.equal(next.graphics.title, 'A')
  assert.equal(next.effects.track, 'old')
  assert.equal(next.effects.sfx, 'pop')
  assert.equal(next.effects.zoom, 'auto')
  assert.equal(settings.effects.zoom, 'manual')
  assert.equal(settings.burn, false)
  for (const layout of ['screen', 'split']) {
    const result = applyPreset({ ...settings, layout }, { ...preset, text: null })
    assert.equal(result.effects.zoom, 'off')
    assert.equal(result.burn, false)
    assert.equal(result.effects.beat, 2)
  }
})

test('invalid local styles are rejected', () => {
  for (const patch of [{ saturation: '80' }, { transition: 'file' }, { beat: NaN },
    { amount: 70 }, { zoom: 1 }, { text: { ...preset.text, color: 'red' } }]) {
    assert.equal(cleanPreset({ ...preset, ...patch }), null)
  }
})

test('library retains approved parameters only and supports replacing and deleting', () => {
  let data = 'invalid'
  globalThis.localStorage = { getItem: () => data, setItem: (_, val) => { data = val } }
  try {
    assert.deepEqual(library(), [])
    savePreset('Satu', { ...preset, file: 'private', text: { ...preset.text, title: 'private' } })
    assert.equal(data.includes('private'), false)
    assert.deepEqual(library()[0].preset, preset)
    savePreset('satu', { ...preset, beat: null })
    assert.equal(library().length, 1)
    assert.equal(library()[0].preset.beat, null)
    savePreset('satu', null)
    assert.deepEqual(library(), [])
    for (let i = 0; i < 12; i++) savePreset(String(i), preset)
    assert.throws(() => savePreset('more', preset))
  } finally {
    delete globalThis.localStorage
  }
})
