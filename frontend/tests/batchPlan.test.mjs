import assert from 'node:assert/strict'
import test from 'node:test'
import { maxBatch, ranks, renderPlan } from '../src/batchPlan.js'
import { automaticSettings, linkSettings } from '../src/videoLinkUtils.js'

test('quick overrides follow interval IDs through reselection and reordering', () => {
  const a = '0-15000', b = '15000-30000', c = '30000-45000'
  const gaming = { style: 'pop', subtitle: { font: 'Impact' } }
  const overrides = { [b]: gaming }
  assert.deepEqual(renderPlan([a, b, c], overrides).templates, [null, gaming])
  assert.deepEqual(renderPlan([c, a], overrides).templates, [])
  assert.deepEqual(renderPlan([b, a], overrides, false), { economy: false, templates: [gaming], resolution: 720 })
})

test('output resolution follows the batch independently of the source download limit', () => {
  assert.equal(renderPlan(['clip'], {}, true, 1080).resolution, 1080)
  const automatic = linkSettings({ count: 5, resolution: 1080, enabled: true })
  assert.equal(automatic.render_plan.resolution, 1080)
  assert.equal(automatic.max_resolution, undefined)
})

test('both batch routes carry the optional effects without changing subtitles', () => {
  const effects = { music: 'pulse', zoom: 'auto', sfx: 'pop' }
  const quick = renderPlan(['clip'], {}, true, 720, effects)
  const automatic = automaticSettings({ count: 1, effects })
  assert.deepEqual(quick, automatic.render_plan)
  assert.deepEqual(quick.templates, [])
  assert.equal(quick.effects, effects)
})

test('automatic overrides use original ranks and skip slots outside the batch', () => {
  assert.equal(maxBatch, 10)
  assert.equal(ranks(maxBatch).at(-1), '10')
  const config = {
    count: 10, enabled: true, economy: true, layout: 'gaming', refine: false,
    captions: { style: 'pop' }, overrides: { 1: { style: 'clean' }, 10: { style: 'karaoke' } },
  }
  const payload = linkSettings(config)
  assert.deepEqual(payload, automaticSettings(config))
  assert.deepEqual(payload.render_plan.templates[9], config.overrides[10])
  assert.equal(payload.render_plan.templates[5], null)
  assert.deepEqual(automaticSettings({ ...config, count: 5 }).render_plan.templates, [{ style: 'clean' }])
  assert.equal(payload.overrides, undefined)
  assert.equal(payload.captions.style, 'pop')
})
