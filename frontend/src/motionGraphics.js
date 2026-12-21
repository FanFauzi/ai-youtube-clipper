const ignore = new Set(('dengan untuk karena kalau atau yang tidak sudah belum lagi dalam bukan juga ' +
  'masih jadi mereka semua bagaimana kenapa saya kamu kita this that from with have your what').split(' '))

export function suggestions(text = '') {
  const clean = text.replace(/\[[^\]]*\]/g, ' ').replace(/\s+/g, ' ').trim()
  const first = clean.split(/(?<=[.?!]) /)[0]
  const title = first.length <= 64 ? first : first.slice(0, 63).replace(/\s+\S*$/, '') + '…'
  const terms = new Map()
  for (const word of clean.match(/[\p{L}\d]+/gu) ?? []) {
    const key = word.toLowerCase()
    if (word.length > 28 || ignore.has(key) || /^\d+$/.test(word)) continue
    const acronym = word.length >= 2 && word === word.toUpperCase()
    if (word.length < 5 && !acronym) continue
    const item = terms.get(key) ?? { word, score: acronym ? 2 : 0 }
    item.score++
    terms.set(key, item)
  }
  const keywords = [...terms.values()].sort((a, b) => b.score - a.score).slice(0, 6).map(item => item.word)
  return { title, keywords }
}

export function newLabel(at, duration) {
  const start = Math.max(0, Math.min(at, duration - .5))
  return { name: '', start: Number(start.toFixed(1)), end: Number(Math.min(duration, start + 3).toFixed(1)) }
}

export function graphicsProblem(g, duration) {
  if (!g) return ''
  const terms = (g.keywords ?? '').split(',').map(s => s.trim()).filter(Boolean)
  if (terms.length > 8 || terms.some(t => t.length > 28 || !/[\p{L}\p{N}]/u.test(t))) {
    return 'Pilih maksimal 8 kata atau frasa, masing-masing hingga 28 karakter.'
  }
  for (const [i, label] of g.labels.entries()) {
    if (!label.name.trim()) return 'Isi nama pembicara pada label ' + (i + 1) + '.'
    if (![label.start, label.end].every(Number.isFinite) || label.start < 0 ||
      label.end > duration || label.end - label.start < .49999) {
      return 'Periksa waktu label ' + (i + 1) + '. Minimal 0,5 detik dan harus di dalam klip.'
    }
  }
  return ''
}
