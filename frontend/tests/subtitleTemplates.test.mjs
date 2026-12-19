import assert from 'node:assert/strict'
import test from 'node:test'
import { defaults, readTemplates, storeTemplate, templates } from '../src/subtitleTemplates.js'
import { automaticSettings, linkSettings } from '../src/videoLinkUtils.js'

test('a custom template survives reload and carries only subtitle options', () => {
  let raw = 'corrupt'
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: {
    getItem: () => raw,
    setItem: (_, value) => { raw = value },
    removeItem: () => { raw = null },
  } })
  try {
    assert.deepEqual(readTemplates(), [])
    for (const template of templates) {
      storeTemplate(template.name, { ...template, layout: 'gaming', ticket: 'private', ids: ['clip'] })
      assert.deepEqual(readTemplates()[0], template)
    }
    const look = { ...templates[0].subtitle, color: '#34ab56', lines: 1 }
    storeTemplate('  PODCAST ', { style: 'clean', subtitle: look })
    assert.equal(readTemplates().length, 3)
    assert.deepEqual(readTemplates()[0], { name: 'PODCAST', style: 'clean', subtitle: look })
    storeTemplate('podcast', null)
    assert.equal(readTemplates().length, 2)
    storeTemplate('Klasik', defaults)
    assert.equal(readTemplates()[0].subtitle, null)
    raw = JSON.stringify([{ ...templates[0], subtitle: { ...look, font: 'Untrusted' } }])
    assert.deepEqual(readTemplates(), [])
    for (let i = 0; i < 12; i++) storeTemplate('Template ' + i, templates[0])
    assert.throws(() => storeTemplate('Penuh', templates[1]), /12 template/)
  } finally {
    delete globalThis.localStorage
  }
  assert.throws(() => storeTemplate('Tidak tersedia', templates[0]), /peramban/)
})

test('automatic jobs forward captions for manual or automatic processing', () => {
  const config = { layout: 'portrait', count: 3, refine: true, captions: defaults }
  assert.equal(linkSettings({ ...config, enabled: false }), null)
  assert.deepEqual(linkSettings({ ...config, enabled: true }), config)
  assert.deepEqual(automaticSettings({ ...config, enabled: false }), config)
})
