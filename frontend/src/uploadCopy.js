export function uploadFields({ title, description, prompt, hashtags, tags }) {
  return { title, description: [description, prompt].filter(Boolean).join('\n\n'), hashtags, tags }
}

export function termsFor(value, field) {
  return value.split(field === 'hashtags' ? /\s+/ : ',').map(term => term.trim()).filter(Boolean)
}

export function termChoice(value, field, term) {
  const terms = termsFor(value, field)
  const matches = item => item.toLowerCase() === term.toLowerCase()
  const selected = terms.some(matches)
  const next = selected ? terms.filter(item => !matches(item)) : [...terms, term]
  return { selected, value: next.join(field === 'hashtags' ? ' ' : ', ') }
}

export function copyHints(draft) {
  const hints = []
  if (draft.title.length > 80) hints.push('Coba pindahkan inti judul ke beberapa kata pertama.')
  if (draft.description && !draft.description.includes('?') && !draft.title.includes('?')) {
    hints.push('Ajak penonton menjawab satu pertanyaan terkait isi klip.')
  }
  const inline = draft.description.toLowerCase().match(/#[\p{L}\p{N}_]+/gu) || []
  const hashtags = termsFor(draft.hashtags.toLowerCase(), 'hashtags')
  const tags = termsFor(draft.tags.toLowerCase(), 'tags')
  if (hashtags.some(tag => inline.includes(tag)) || new Set(hashtags).size < hashtags.length) {
    hints.push('Hapus hashtag ganda. Hashtag otomatis ditambahkan di akhir deskripsi.')
  }
  if (new Set(tags).size < tags.length) hints.push('Hapus tag yang berulang.')
  return hints
}
