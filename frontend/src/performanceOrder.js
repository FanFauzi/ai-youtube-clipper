// Limit movement to nearby candidates. A higher social adjustment must also win on score.
export function performanceOrder(clips, scores) {
  if (!scores || !Object.keys(scores).length) return clips
  const ranked = [...clips]
  const original = new Map(clips.map((c, i) => [c.id, i]))
  for (let i = 1; i < ranked.length; i++) {
    const clip = ranked[i]
    const score = scores[clip.id]
    if (!score) continue
    let j = i
    while (j > Math.max(0, i - 3)) {
      const previous = ranked[j - 1]
      const other = scores[previous.id]
      if (!other || score.delta <= other.delta || score.score <= other.score ||
          j - original.get(previous.id) > 3) break
      ranked[j] = previous
      j--
    }
    ranked[j] = clip
  }
  return ranked
}
