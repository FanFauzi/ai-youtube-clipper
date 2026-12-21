export function descriptionFor(draft) {
  return [draft.description.trim(), draft.hashtags.trim()].filter(Boolean).join('\n\n')
}

const hashtagLine = /^#[\p{L}\p{N}_]+(?: +#[\p{L}\p{N}_]+)*$/u

// Social posts keep one caption for delivery. Only split a final hashtag
// paragraph that can be recombined exactly, including on older posts.
export function socialDraft({ caption, ...rest }) {
  const last = caption.lastIndexOf('\n\n')
  const hashtags = last < 0 ? caption : caption.slice(last + 2)
  if (hashtags.length <= 300 && hashtagLine.test(hashtags)) {
    const description = last < 0 ? '' : caption.slice(0, last)
    if (descriptionFor({ description, hashtags }) === caption) return { ...rest, description, hashtags }
  }
  return { ...rest, description: caption, hashtags: '' }
}

export function sourceRender(post, clips) {
  // Existing local servers can stay online while the UI updates. An explicit
  // null identifies a standalone MP4 even if its name resembles a render.
  if (post.render_id !== undefined) return post.render_id
  return clips.find(clip => post.source === clip.title + ' · #' + clip.id)?.id
}

export function socialContent({ description, hashtags, ...rest }) {
  return { ...rest, caption: descriptionFor({ description, hashtags }) }
}

export function validateCopy(draft) {
  if (/[<>]/.test(draft.title + draft.description + draft.tags)) return 'Hapus tanda < dan > dari teks unggahan.'
  if (descriptionFor(draft).length > 5000) return 'Deskripsi termasuk hashtag melebihi 5.000 karakter.'
  if (draft.hashtags.trim() && !hashtagLine.test(draft.hashtags.trim())) {
    return 'Pisahkan hashtag dengan spasi, misalnya #Shorts #Gaming.'
  }
  return ''
}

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
