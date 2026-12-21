export const styles = {
  podcast: ['Podcast', 'Gerak lembut untuk percakapan', 'lime'],
  comedy: ['Komedi', 'Pantulan singkat untuk reaksi lucu', 'gold'],
  gaming: ['Gaming', 'Geser cepat untuk istilah permainan', 'lime'],
  education: ['Edukasi', 'Sorotan lebih lama untuk konsep penting', 'sky'],
}

export function preset(preset) {
  return { preset, intensity: 'balanced', title: true, emphasis: true, animate: true, accent: null, channel: '' }
}

export const storageKey = 'clipforge.motion.v1'

export function savedStyles() {
  try {
    const rows = JSON.parse(localStorage.getItem(storageKey))
    if (!Array.isArray(rows)) return []
    return rows.filter(row => typeof row?.name === 'string' && row.name.length <= 32 &&
      Object.hasOwn(styles, row.value?.preset) &&
      ['minimal', 'balanced', 'dynamic'].includes(row.value.intensity) &&
      [null, 'lime', 'gold', 'sky'].includes(row.value.accent) &&
      ['title', 'emphasis', 'animate'].every(field => typeof row.value[field] === 'boolean') &&
      typeof row.value.channel === 'string' && row.value.channel.length <= 32).slice(0, 12)
  } catch {
    return []
  }
}
