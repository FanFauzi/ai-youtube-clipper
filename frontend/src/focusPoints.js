export const maxPoints = 12

export function focusAt(points, at, fallback) {
  if (!points.length) return { x: fallback.x, y: fallback.y }
  const next = points.findIndex(point => point.at >= at)
  if (next <= 0) {
    const { x, y } = points[next === 0 ? 0 : points.length - 1]
    return { x, y }
  }
  const a = points[next - 1], b = points[next]
  const fraction = (at - a.at) / (b.at - a.at)
  return { x: a.x + fraction * (b.x - a.x), y: a.y + fraction * (b.y - a.y) }
}

export function setFocus(points, at, { x, y }) {
  const others = points.filter(point => point.at !== at)
  if (others.length >= maxPoints) return points
  return [...others, { at, x, y }].sort((a, b) => a.at - b.at)
}
