// Keep the edit local and reversible. Do not infer the speaker or add facts.
const protectedLine = /["“”‘’«»\x27@#<>]|https?:\/\/|www\.|^\s*(?:[-–—•]|\d+[.):]|[\w ]{1,28}:)/i
const conversational = /\b(?:yang|kalau|karena|untuk|ini|itu|kamu|kita|saya|aku|gua|gue|kenapa|gimana|nggak|udah|banget|sih|enggak|gitu|aja|lu|bisa)\b/i
const spellings = new Map([
  ['udah', 'sudah'], ['aja', 'saja'],
  ['nggak', 'enggak'], ['gak', 'enggak'], ['kalo', 'kalau'], ['pengen', 'ingin'],
])

function polishLine(line) {
  if (protectedLine.test(line) || !conversational.test(line)) return line
  const clean = line
    .replace(/^(?:(?:ee+|emm+|ehm+|hmm+|nah),?\s+)+/i, '')
    .replace(/^(?:jadi|terus|lalu),?\s+(?=(?:kenapa|bagaimana|gimana|kapan|berapa|siapa)\b[^.!?]*\?)/i, '')
    .replace(/^pernah\s+(?:nggak|gak|enggak)\s+sih,?\s+kamu\s+(?=[^.!?]+\?)/i, 'Pernahkah kamu ')
    .replace(/\b(kenapa|gimana|bagaimana|kapan|siapa|berapa)\s+sih\b/gi, '$1')
    .replace(/\b(?:kayak|seperti) gimana\b/gi, 'seperti apa')
    .replace(/^gimana\b/i, 'Bagaimana')
    .replace(/\s+(?:sih|nih)(?=\?$)/i, '')
    .replace(/\b[a-z]+\b/gi, (word, index, text) => {
      const replacement = spellings.get(word.toLowerCase())
      if (!replacement) return word
      // Avoid editing names, acronyms and parts of hyphenated words.
      if ((index && word[0] !== word[0].toLowerCase()) || word === word.toUpperCase()
          || text[index - 1] === '-' || text[index + word.length] === '-') return word
      return word[0] === word[0].toUpperCase() ? replacement[0].toUpperCase() + replacement.slice(1) : replacement
    })
    .replace(/[ \t]+([,.!?])/g, '$1').trim()
  if (clean.split(/\s+/).length < 3) return line
  return clean[0].toUpperCase() + clean.slice(1)
}

export function polishDescription(description) {
  // Skip multiline quotes, including dialogue that spans several paragraphs.
  const raw = description.split('\n')
  if (raw.some(line => (line.match(/["“”«»]/g)?.length ?? 0) % 2)) return description
  const lines = raw.map(polishLine)
  // Separate a short opening question from its explanation, preserving existing paragraphs.
  if (lines.length === 1 && !protectedLine.test(lines[0]) && conversational.test(lines[0])) {
    lines[0] = lines[0].replace(/^([^?.!]{8,108}\?)\s+(?=\S)/, '$1\n\n')
  }
  return lines.join('\n')
}
