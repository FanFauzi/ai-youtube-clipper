export function isYouTube(value) {
  try {
    return /^(?:(?:www|m|music)\.)?(?:youtube\.com|youtu\.be|youtube-nocookie\.com)$/.test(new URL(normalizeLink(value)).hostname)
  } catch {
    return false
  }
}

export function linkSettings(automation) {
  const { count, layout, refine } = automation
  return automation.enabled ? { count, layout, refine } : null
}

export function normalizeLink(value) {
  const text = value.trim()
  return /^(?:(?:www|m|music)\.)?(?:youtube\.com|youtu\.be)\//i.test(text) ? 'https://' + text : text
}

export function linkError(error) {
  const detail = error.response?.data?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return 'Periksa alamat video dan nama proyek. Gunakan tautan lengkap dengan https://.'
  return 'Gagal menghubungi backend. Periksa koneksi dan coba lagi.'
}
