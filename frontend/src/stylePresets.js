import { appearance, fonts, effects } from './subtitleTemplates.js'

export const storageKey = 'clipforge.referenceStyle.v1'
const valid = (n, lo, hi) => Number.isFinite(n) && n >= lo && n <= hi
const whole = (n, lo, hi) => Number.isInteger(n) && valid(n, lo, hi)

// Keep the library independent of source media, transcript, project and audio settings.
export function cleanPreset(p) {
  if (!p || !whole(p.saturation, 50, 150) || typeof p.zoom !== 'boolean' ||
      !whole(p.amount, 3, 25) || !(p.beat === null || valid(p.beat, 1, 6)) ||
      !['off', 'black', 'white'].includes(p.transition) || !valid(p.fade, .1, 1)) return null
  let text = null
  if (p.text !== null) {
    const t = p.text
    if (!t || !fonts.includes(t.font) || !whole(t.size, 32, 64) || !whole(t.position, 12, 85) ||
        typeof t.style !== 'string' || !Object.hasOwn(effects, t.style) ||
        ![t.color, t.highlight].every(c => typeof c === 'string' && /^#[0-9a-f]{6}$/i.test(c))) return null
    text = { font: t.font, size: t.size, position: t.position, style: t.style, color: t.color, highlight: t.highlight }
  }
  return { text, saturation: p.saturation, beat: p.beat, zoom: p.zoom, amount: p.amount,
    transition: p.transition, fade: p.fade }
}

export function textFrom(settings) {
  const { font, size, position, color, highlight } = appearance(settings)
  return { font, size, position, color, highlight, style: settings.style }
}

export function applyPreset(settings, preset) {
  const { text, zoom, ...fields } = cleanPreset(preset)
  const camera = ['gaming', 'portrait'].includes(settings.layout)
  const next = { ...settings, effects: { ...settings.effects, ...fields, zoom: camera && zoom ? 'auto' : 'off' } }
  if (text) {
    const { style, ...look } = text
    next.style = style
    next.subtitle = { ...appearance(settings), ...look }
    next.burn = true
    if (next.detect_embedded) next.detect_embedded = false
  }
  return next
}

export function library() {
  try {
    const rows = JSON.parse(localStorage.getItem(storageKey) || '[]')
    if (!Array.isArray(rows)) return []
    return rows.flatMap(row => {
      const preset = cleanPreset(row?.preset)
      return preset && typeof row.name === 'string' && row.name.trim() && row.name.length <= 36
        ? [{ name: row.name, preset }] : []
    }).slice(0, 12)
  } catch {
    return []
  }
}

export function savePreset(title, value) {
  const name = title.trim()
  const preset = cleanPreset(value)
  if (!name || name.length > 36 || (value !== null && !preset)) throw Error('Periksa nama dan isi preset.')
  const rows = library().filter(r => r.name.toLowerCase() !== name.toLowerCase())
  if (preset) rows.unshift({ name, preset })
  if (rows.length > 12) throw Error('Batas 12 preset. Hapus salah satu terlebih dahulu.')
  try {
    localStorage.setItem(storageKey, JSON.stringify(rows))
  } catch {
    throw Error('Periksa izin penyimpanan di peramban ini.')
  }
}
