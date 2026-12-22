import test from 'node:test'
import assert from 'node:assert/strict'
import { preset, savedStyles } from '../src/motionPresets.js'
import { renderPlan, retimeBatch } from '../src/batchPlan.js'
import { automaticSettings } from '../src/videoLinkUtils.js'
import { graphicsProblem } from '../src/motionGraphics.js'

test('subtitle policy reaches automatic and quick jobs without changing legacy requests', () => {
  for (const captionMode of ['auto', 'source', 'add']) {
    const { render_plan } = automaticSettings({ count: 2, captionMode })
    assert.equal(render_plan.caption_mode, captionMode)
    assert.equal(renderPlan(['a'], {}, true, 1080, null, null, {}, captionMode).caption_mode, captionMode)
  }
  assert.equal(renderPlan(['a']).caption_mode, undefined)
})

test('experimental Canvas follows only selected titles and stays off in new presets', () => {
  const regular = preset('podcast')
  const experiment = { ...regular, canvas_title: true }
  const { render_plan } = automaticSettings({ count: 3, motion: regular, motions: { 2: experiment, 3: 'off' } })
  assert.ok(!render_plan.motion.canvas_title)
  assert.deepEqual(render_plan.motions, [null, experiment, 'off'])
  const quick = renderPlan(['a', 'b'], {}, true, 1080, null, regular, { b: experiment })
  assert.deepEqual(quick.motions, [null, experiment])
  assert.ok(!quick.motion.canvas_title)
})

test('fast encoding and renderer preferences reach the correct batch and clip', () => {
  const motion = { ...preset('podcast'), renderer: 'auto' }
  const onlyAss = { ...preset('gaming'), renderer: 'ass' }
  const { render_plan } = automaticSettings({ count: 2, motion, motions: { 2: onlyAss }, fastEncode: true })
  const quick = renderPlan(['a', 'b'], {}, true, 720, null, motion, { b: onlyAss }, null, true)
  for (const plan of [render_plan, quick]) {
    assert.equal(plan.fast_encode, true)
    assert.equal(plan.motion.renderer, 'auto')
    assert.deepEqual(plan.motions, [null, onlyAss])
  }
  assert.equal(automaticSettings({ count: 2, motion }).render_plan.fast_encode, undefined)
})

test('graphics inherit by rank, explicitly disable and trim to selection', () => {
  const motion = preset('podcast')
  const motions = { 2: 'off', 10: preset('comedy') }
  const { render_plan } = automaticSettings({ count: 10, motion, motions })
  assert.deepEqual(render_plan.motion, motion)
  assert.equal(render_plan.motions.length, 10)
  assert.deepEqual(render_plan.motions.slice(0, 3), [null, 'off', null])
  assert.deepEqual(render_plan.motions[9], preset('comedy'))
  assert.deepEqual(automaticSettings({ count: 3, motions }).render_plan.motions, [null, 'off'])
  assert.deepEqual(renderPlan([]), { economy: true, resolution: 720, templates: [] })
})

test('graphics follow retimed and reordered intervals independently from subtitles', () => {
  const original = { overrides: { a: { style: 'pop' } }, motions: { a: 'off', b: preset('gaming') } }
  const changed = retimeBatch(original, 'a', 'c')
  const plan = renderPlan(['b', 'c'], changed.overrides, true, 1080, null, null, changed.motions)
  assert.deepEqual(plan.motions, [preset('gaming'), 'off'])
  assert.deepEqual(plan.templates, [null, { style: 'pop' }])
  assert.equal(original.motions.a, 'off')
  assert.equal(changed.motions.a, undefined)
})

test('automatic mode supports manual timed labels and tolerates missing local storage', () => {
  const graphic = { automatic: preset('education'), labels: [] }
  assert.equal(graphicsProblem(graphic, 120), '')
  graphic.labels.push({ name: 'A', start: 91, end: 94 })
  assert.equal(graphicsProblem(graphic, 120), '')
  assert.ok(graphicsProblem(graphic, 90))
  assert.deepEqual(savedStyles(), [])
})
