export function needsReview(post) {
  return post.state === 'finished' && Object.values(post.deliveries).some(
    item => ['failed', 'uncertain', 'rejected'].includes(item.state),
  )
}

export function filterPosts(posts, search, status) {
  const query = search.trim().toLowerCase()
  return posts.filter(post => {
    const matches = status === 'review' ? needsReview(post) : !status || post.state === status
    return matches && (!query || [post.content.title, post.source].some(text => text?.toLowerCase().includes(query)))
  })
}
