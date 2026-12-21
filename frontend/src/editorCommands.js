import { appearance, effects as styles, fonts, templates } from './subtitleTemplates.js'

const colors = { putih: '#FFFFFF', kuning: '#FFE83C', merah: '#FF5555', hijau: '#AFFB54',
  biru: '#64BCFF', hitam: '#000000', oranye: '#FF9933' }
const positions = { atas: 20, tengah: 50, bawah: 76 }
const musicNames = { calm: 'Santai', pulse: 'Energik' }
const off = /^(?:mati|nonaktif|off)$/

function check(ok, message) {
  if (!ok) throw new Error(message)
}

function number(value, min, max, label, step = 1) {
  const n = Number(value)
  check(n >= min && n <= max && Math.abs(n / step - Math.round(n / step)) < 1e-6,
    label + ' harus ' + min + '–' + max + ' dengan kelipatan ' + step + '.')
  return n
}

function zoom(body, next, fx, duration) {
  if (off.test(body)) {
    fx.zoom = 'off'
    return 'Zoom dinamis nonaktif'
  }
  check(['portrait', 'gaming'].includes(next.layout), 'Pilih tata letak Vertikal atau Gaming untuk zoom.')
  // The existing zoom curve eases in and out. A smaller amplitude gives gentler movement.
  const gentle = /^(?:perlahan|pelan|halus)\b/.test(body)
  if (gentle) body = body.replace(/^\w+/, '').trim()
  const amount = body.match(/(?:^| )(?:(?:sebesar|sebanyak) )?(\d+)\s*%($| )/)
  if (amount) body = body.replace(amount[0], ' ').trim()
  const range = body.match(/^(?:(?:dari|mulai|di|pada) )?(?:detik (?:ke-?)?)?(\d+(?:\.\d+)?)\s*(?:detik\s*)?(?:-|sampai|hingga|ke)\s*(?:detik (?:ke-?)?)?(\d+(?:\.\d+)?)(?: detik)?$/)
  check(range || body === 'otomatis' || body === 'auto' || !body,
    'Contoh zoom yang didukung “zoom 12% detik 1-3” atau “zoom otomatis”.')
  fx.amount = amount ? number(amount[1], 3, 25, 'Kekuatan zoom (%)') : gentle ? 6 : fx.amount ?? 10
  if (range) {
    fx.start = number(range[1], 0, duration, 'Awal zoom (detik)', .1)
    fx.end = number(range[2], 0, duration, 'Akhir zoom (detik)', .1)
    check(fx.end - fx.start >= .29999, 'Akhir zoom harus minimal 0,3 detik setelah awal.')
    fx.zoom = 'manual'
  } else if (body || fx.zoom !== 'manual') fx.zoom = 'auto'
  const time = fx.zoom === 'manual' ? fx.start + '–' + fx.end + ' dtk' : 'otomatis'
  return 'Zoom ' + fx.amount + '% · ' + time + ' · mendekat lalu kembali' +
    (next.layout === 'gaming' ? ' · panel kamera' : '')
}

function subtitle(body, next) {
  next.burn = !off.test(body)
  if (next.detect_embedded) next.detect_embedded = false
  if (!next.burn) return 'Subtitle video nonaktif'
  const words = body.split(' ')
  const preset = templates.find(t => words.includes(t.name.toLowerCase()))
  if (preset) {
    next.style = preset.style
    next.subtitle = preset.subtitle
  }
  const look = { ...appearance(next) }
  const used = new Set()
  while (body) {
    let key, value
    const match = body.match(/^(?:template |preset )?(podcast|gaming|edukasi)\b/) ||
      body.match(/^(?:gaya )?(bersih|karaoke|sorot kata|pop kapital|pop)\b/) ||
      body.match(/^(?:warna |berwarna )?(putih|kuning|merah|hijau|biru|hitam|oranye|#[0-9a-f]{6})\b/) ||
      body.match(/^(?:posisi )?(?:di )?(atas|tengah|bawah)\b/) ||
      body.match(/^ukuran (\d+)(?: px)?\b/) ||
      body.match(/^font (arial|verdana|georgia|trebuchet ms|impact)\b/)
    check(match, 'Pilihan subtitle belum dikenali. Coba “subtitle podcast kuning di bawah ukuran 46”.')
    const word = match[1]
    if (templates.some(t => t.name.toLowerCase() === word)) {
      key = 'template'
    } else if (word in colors || word.startsWith('#')) {
      key = 'color'
      value = colors[word] ?? word.toUpperCase()
    } else if (word in positions) {
      key = 'position'
      value = positions[word]
    } else if (/^\d+$/.test(word)) {
      key = 'size'
      value = number(word, 32, 64, 'Ukuran subtitle')
    } else if (match[0].startsWith('font ')) {
      key = 'font'
      value = fonts.find(font => font.toLowerCase() === word)
    } else {
      key = 'style'
      next.style = word === 'bersih' ? 'clean' : word.startsWith('pop') ? 'pop' : 'karaoke'
    }
    check(!used.has(key), 'Pilih satu nilai untuk setiap pengaturan subtitle.')
    used.add(key)
    if (value !== undefined) look[key] = value
    body = body.slice(match[0].length).trim()
  }
  if (used.size) next.subtitle = look
  const color = Object.keys(colors).find(name => colors[name] === look.color) ?? look.color
  return ['Subtitle' + (preset ? ' ' + preset.name : ''), styles[next.style], look.font + ' ' + look.size,
    color, 'posisi ' + look.position + '%'].join(' · ')
}

function transition(body, fx) {
  if (off.test(body)) {
    fx.transition = 'off'
    return 'Transisi nonaktif'
  }
  const match = body.match(/^(?:(?:pudar|fade)(?: ke)? )?(hitam|putih)(?: (?:selama )?(\d+(?:\.\d+)?)(?: detik)?)?$/)
  check(match, 'Gunakan “transisi hitam 0,5 detik” atau “transisi putih”.')
  fx.transition = match[1] === 'hitam' ? 'black' : 'white'
  fx.fade = match[2] ? number(match[2], .1, 1, 'Durasi pudar (detik)', .05) : fx.fade ?? .35
  return 'Pudar ' + match[1] + ' · awal dan akhir masing-masing ' + fx.fade + ' dtk'
}

function music(body, fx) {
  if (off.test(body)) {
    delete fx.track
    fx.music = 'off'
    return 'Musik nonaktif'
  }
  const match = body.match(/^(santai|tenang|energik|semangat)?\s*(?:(?:(?:dengan )?volume |jadi |menjadi )?(\d+)\s*%)?\s*(?:(tanpa redam|redam saat dialog|redupkan saat dialog))?$/)
  check(match, 'Coba “musik santai 15%” atau “musik energik 20% redam saat dialog”.')
  if (match[1]) {
    delete fx.track
    fx.music = ['santai', 'tenang'].includes(match[1]) ? 'calm' : 'pulse'
  }
  check(fx.track || musicNames[fx.music], 'Pilih musik santai, energik, atau unggah musik sendiri di Gerak dan audio.')
  if (match[2]) fx.music_volume = number(match[2], 0, 60, 'Volume musik (%)')
  if (match[3]) fx.duck = match[3] !== 'tanpa redam'
  return 'Musik ' + (fx.track ? 'lokal' : musicNames[fx.music]) + ' · ' + (fx.music_volume ?? 16) +
    '% · ' + (fx.duck === false ? 'tanpa redam' : 'redup saat dialog')
}

// Parse the entire instruction into a disposable copy. No network calls or executable input.
export function planEdit(text, settings, duration) {
  if (!text.trim()) return null
  const next = { ...settings }
  const fx = { ...settings.effects }
  const changes = []
  const seen = new Set()
  try {
    check(text.length <= 400, 'Gunakan maksimal 400 karakter.')
    const parts = text.toLowerCase().replace(/(\d),(?=\d)/g, '$1.').replace(/[–—]/g, '-')
      .replace(/\b(?:dtk|detik)\b/g, 'detik').replace(/\s*persen\b/g, '%')
      .replace(/\b(santai|energik|tenang|semangat) dan volume musik\b/g, '$1 volume')
      .replace(/\b(?:dan|dengan) (?=warna |ukuran |posisi |font |di (?:atas|bawah|tengah)\b)/g, '')
      .split(/[,;\n]+|\.(?!\d)|\b(?:dan|lalu|kemudian|serta)\b/).map(s => s.trim().replace(/\s+/g, ' ')).filter(Boolean)
    check(parts.length, 'Masukkan perintah terlebih dahulu.')
    for (const part of parts) {
      const clause = part.replace(/^tolong /, '').replace(/^(?:atur|pakai|gunakan|tambahkan|pasang|aktifkan|nyalakan|ubah|buat) /, '')
        .replace(/^volume musik /, 'musik ').replace(/^template subtitle /, 'subtitle ')
        .replace(/^template (?=podcast|gaming|edukasi)/, 'subtitle ')
        .replace(/^warna subtitle /, 'subtitle warna ').replace(/^ukuran subtitle /, 'subtitle ukuran ')
        .replace(/^fade (?:ke )?/, 'transisi ').replace(/^pudar ke /, 'transisi ')
        .replace(/^(?:matikan|hapus|tanpa|nonaktifkan|hilangkan) (zoom|transisi|musik|subtitle)$/, '$1 mati')
      const match = clause.match(/^(zoom|subtitle|musik|transisi)(?: (?:latar |menjadi |jadi )?(.+))?$/)
      check(match, 'Belum mengenali “' + part + '”. Pisahkan tiap pengaturan dengan koma.')
      const [, key, body = ''] = match
      check(!seen.has(key), 'Gabungkan pengaturan ' + key + ' dalam satu perintah.')
      seen.add(key)
      if (key === 'subtitle') changes.push(subtitle(body, next))
      if (key === 'zoom') changes.push(zoom(body, next, fx, duration))
      if (key === 'musik') changes.push(music(body, fx))
      if (key === 'transisi') changes.push(transition(body, fx))
    }
    if (Object.keys(fx).length) next.effects = fx
    const focus = seen.has('zoom') && fx.zoom === 'manual' ? (fx.start + fx.end) / 2 : null
    return { settings: next, changes, focus }
  } catch (err) {
    return { error: err.message }
  }
}

export function previewStart(plan, duration, at, section) {
  const last = Math.max(0, duration - 4)
  const point = section === 'end' ? last : section === 'current' ? at :
    section === 'start' || plan.focus == null ? 0 : plan.focus - 2
  return Number(Math.min(last, Math.max(0, point)).toFixed(1))
}
