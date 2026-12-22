export const maxBatch = 10

export function ranks(count) {
  return Array.from({ length: count }, (_, i) => String(i + 1))
}

// Quick selections can be reordered. Convert interval keys into rank slots only
// when submitting, so deselecting a clip cannot shift its preset onto another.
export function renderPlan(keys, overrides = {}, economy = true, resolution = 720, effects, motion, motions = {}, captionMode, fastEncode) {
  const slots = values => {
    const ordered = keys.map(key => values[key] ?? null)
    while (ordered.length && ordered.at(-1) === null) ordered.pop()
    return ordered
  }
  const orderedMotion = slots(motions)
  return { economy, templates: slots(overrides), resolution, ...(effects && { effects }),
    ...(fastEncode && { fast_encode: true }),
    ...(captionMode && { caption_mode: captionMode }),
    ...(motion && { motion }), ...(orderedMotion.length && { motions: orderedMotion }) }
}

export function retimeBatch(batch, previous, id) {
  if (previous === id) return batch
  const updated = { ...batch }
  for (const key of ['overrides', 'motions']) {
    const values = { ...batch[key] }
    delete values[id]
    if (values[previous]) values[id] = values[previous]
    delete values[previous]
    updated[key] = values
  }
  return updated
}
