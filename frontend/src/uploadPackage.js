import { downloadZip } from 'client-zip'

export function descriptionFor(draft) {
  return [draft.description.trim(), draft.hashtags.trim()].filter(Boolean).join('\n\n')
}

export function drawThumbnail(canvas, video, headline, position) {
  const ctx = canvas.getContext('2d')
  const { width, height } = canvas
  ctx.drawImage(video, 0, 0, width, height)
  if (!headline.trim()) return

  const words = headline.trim().split(/\s+/)
  const max = width * 0.86
  let lines, size
  for (size = 112; size >= 56; size -= 4) {
    ctx.font = '900 ' + size + 'px Arial, sans-serif'
    lines = []
    let current = ''
    for (const word of words) {
      const next = current ? current + ' ' + word : word
      if (current && ctx.measureText(next).width > max) {
        lines.push(current)
        current = word
      } else current = next
    }
    lines.push(current)
    if (lines.length <= 4) break
  }

  const step = size * 1.12
  const center = { top: 0.23, middle: 0.5, bottom: 0.75 }[position] * height
  const radius = lines.length * step / 2 + 250
  const fade = ctx.createLinearGradient(0, center - radius, 0, center + radius)
  fade.addColorStop(0, 'transparent')
  fade.addColorStop(0.32, 'rgba(0,0,0,.72)')
  fade.addColorStop(0.68, 'rgba(0,0,0,.72)')
  fade.addColorStop(1, 'transparent')
  ctx.fillStyle = fade
  ctx.fillRect(0, 0, width, height)
  ctx.save()
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.shadowColor = '#000'
  ctx.shadowBlur = 14
  ctx.shadowOffsetY = 5
  lines.forEach((line, i) => {
    ctx.fillStyle = i === lines.length - 1 ? '#d7f36a' : '#fff'
    ctx.fillText(line, width / 2, center + (i - (lines.length - 1) / 2) * step, max)
  })
  ctx.restore()
}

export function jpeg(canvas) {
  return new Promise((resolve, reject) => canvas.toBlob(
    blob => blob ? resolve(blob) : reject(new Error('Thumbnail gagal dibuat.')), 'image/jpeg', 0.93,
  ))
}

export function download(blob, name) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = name
  link.click()
  setTimeout(() => URL.revokeObjectURL(link.href), 60000)
}

async function source(url, name) {
  const response = await fetch(url, { cache: 'no-store' })
  if (!response.ok) throw new Error('Gagal mengambil ' + name + '. Periksa hasil render.')
  return { name, input: response }
}

export async function uploadPackage(base, draft, thumbnail, seconds, subtitles) {
  const description = descriptionFor(draft)
  const metadata = {
    title: draft.title.trim(), description,
    tags: draft.tags.split(',').map(t => t.trim()).filter(Boolean),
    visibility: draft.visibility || null, audience: draft.audience || null,
    thumbnail_seconds: Number(seconds.toFixed(3)),
  }
  const text = [
    'JUDUL', metadata.title, '', 'DESKRIPSI', description, '', 'TAG', metadata.tags.join(', '),
    '', 'VISIBILITAS', draft.visibility || 'Belum dipilih', '', 'PENONTON', draft.audience || 'Belum dipilih',
    '', 'Periksa teks, hak penggunaan, penonton, dan visibilitas sebelum menerbitkan.',
  ].join('\r\n')
  const files = [
    { name: 'thumbnail.jpg', input: thumbnail },
    { name: 'unggahan.txt', input: text },
    { name: 'metadata.json', input: JSON.stringify(metadata, null, 2) },
  ]
  if (subtitles) files.push(await source(base + '/subtitles.srt', 'klip.srt'))
  files.push(await source(base + '/video', 'klip.mp4'))
  return downloadZip(files).blob()
}
