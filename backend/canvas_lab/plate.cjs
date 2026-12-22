// Only render the opening sweep. FFmpeg holds the last frame and ASS draws all text.
const { createCanvas } = require('@napi-rs/canvas')
const fs = require('node:fs')
const { width, height, accent, frames } = JSON.parse(fs.readFileSync(0, 'utf8'))
const colors = { lime: '#d7f36a', gold: '#ffe457', sky: '#66dbff' }
if (![width, height, frames].every(Number.isInteger) || width < 20 || width > 960 ||
    height < 20 || height > 360 || frames < 2 || frames > 18 || !Object.hasOwn(colors, accent)) {
  throw Error('Invalid plate')
}
const canvas = createCanvas(width, height)
const ctx = canvas.getContext('2d')
const ink = colors[accent]
const radius = Math.min(24, height * .16)
for (let index = 0; index < frames; index++) {
  const t = index / (frames - 1)
  const ease = 1 - (1 - t) ** 3
  ctx.clearRect(0, 0, width, height)
  ctx.save()
  ctx.globalAlpha = Math.min(1, t * 5)
  ctx.beginPath()
  ctx.roundRect(0, 0, width, height, radius)
  ctx.clip()

  const background = ctx.createLinearGradient(0, height, width, 0)
  background.addColorStop(0, '#202934')
  background.addColorStop(.55, '#10151e')
  background.addColorStop(1, '#202532')
  ctx.fillStyle = background
  ctx.fillRect(0, 0, width, height)

  // A narrow diagonal glint and a tracing rule stay inside the collision-safe rectangle.
  const x = (-.25 + t * 1.65) * width
  const glint = ctx.createLinearGradient(x - width * .22, 0, x, height * .36)
  glint.addColorStop(0, ink + '00')
  glint.addColorStop(.52, ink + '32')
  glint.addColorStop(1, ink + '00')
  ctx.fillStyle = glint
  ctx.fillRect(0, 0, width, height)
  ctx.fillStyle = ink
  ctx.fillRect(0, 0, radius * .7, height)
  ctx.fillRect(0, height - radius * .28, width * ease, radius * .28)
  ctx.restore()
  // One straight-alpha frame at a time. Avoid PNG encoding and decoding.
  const { data } = ctx.getImageData(0, 0, width, height)
  process.stdout.write(Buffer.from(data.buffer, data.byteOffset, data.byteLength))
}
