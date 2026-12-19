export const maxBatch = 10

export function ranks(count) {
  return Array.from({ length: count }, (_, i) => String(i + 1))
}

// Quick selections can be reordered. Convert interval keys into rank slots only
// when submitting, so deselecting a clip cannot shift its preset onto another.
export function renderPlan(keys, overrides = {}, economy = true, resolution = 720, effects) {
  const templates = keys.map(key => overrides[key] ?? null)
  while (templates.length && templates.at(-1) === null) templates.pop()
  return { economy, templates, resolution, ...(effects && { effects }) }
}
