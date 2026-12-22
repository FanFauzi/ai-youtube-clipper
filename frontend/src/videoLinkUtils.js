import { ranks, renderPlan } from './batchPlan.js'

export function isYouTube(value) {
  try {
    return /^(?:(?:www|m|music)\.)?(?:youtube\.com|youtu\.be|youtube-nocookie\.com)$/.test(new URL(normalizeLink(value)).hostname)
  } catch {
    return false
  }
}

export function automaticSettings({ count, layout, refine, captions, overrides, economy, resolution, effects, motion, motions, captionMode, fastEncode }) {
  const settings = { count, layout, refine, captions }
  if (economy !== undefined || overrides || resolution || effects || motion || motions || captionMode || fastEncode) {
    settings.render_plan = renderPlan(ranks(count), overrides, economy, resolution, effects, motion, motions, captionMode, fastEncode)
  }
  return settings
}

export function linkSettings(automation) {
  return automation.enabled ? automaticSettings(automation) : null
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
