export const fonts = ['Arial', 'Verdana', 'Georgia', 'Trebuchet MS', 'Impact']
export const effects = { clean: 'Bersih', pop: 'Pop kapital', karaoke: 'Sorot kata' }
export const defaults = { style: 'clean', subtitle: null, progress_bar: false }
const base = { font: 'Arial', size: 44, color: '#FFFFFF', highlight: '#FFE83C', position: 76, lines: 2 }
export const templates = [
  { name: 'Podcast', style: 'karaoke', subtitle: { ...base, font: 'Trebuchet MS', size: 46, highlight: '#FFE457', position: 71 } },
  { name: 'Gaming', style: 'pop', subtitle: { ...base, font: 'Impact', size: 56, color: '#AFFB54', position: 34, lines: 1 } },
  { name: 'Edukasi', style: 'clean', subtitle: { ...base, font: 'Verdana', size: 38, position: 77, lines: 3 } },
]

export function appearance(settings) {
  return settings.subtitle ?? (settings.style === 'clean' ? base :
    { ...base, size: 42, position: 79, color: settings.style === 'pop' ? base.highlight : base.color })
}

export const storageKey = 'clipforge.subtitleTemplates.v1'

function inRange(n, min, max) {
  return Number.isInteger(n) && n >= min && n <= max
}

export function readTemplates() {
  try {
    const rows = JSON.parse(localStorage.getItem(storageKey) || '[]')
    return rows.filter(row => {
      const look = row?.subtitle
      if (typeof row?.name !== 'string' || !row.name.trim() || row.name.length > 36 ||
          typeof row.style !== 'string' || !Object.hasOwn(effects, row.style)) return false
      if (look === null) return true
      return fonts.includes(look?.font) &&
        inRange(look.size, 32, 64) && inRange(look.position, 12, 85) && inRange(look.lines, 1, 3) &&
        [look.color, look.highlight].every(c => typeof c === 'string' && /^#[0-9a-f]{6}$/i.test(c)) &&
        Object.keys(look).every(key => Object.hasOwn(base, key))
    }).slice(0, 12)
  } catch {
    return []
  }
}

export function storeTemplate(name, settings) {
  const title = name.trim()
  const rows = readTemplates().filter(row => row.name.toLowerCase() !== title.toLowerCase())
  if (settings) {
    if (rows.length >= 12) throw Error('Batas 12 template tercapai. Hapus satu template terlebih dahulu.')
    rows.unshift({ name: title, style: settings.style, subtitle: settings.subtitle ?? null })
  }
  try {
    if (rows.length) localStorage.setItem(storageKey, JSON.stringify(rows))
    else localStorage.removeItem(storageKey)
  } catch {
    throw Error('Template gagal disimpan. Periksa izin penyimpanan peramban.')
  }
}
