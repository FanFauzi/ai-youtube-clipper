export const isActive = job => ['waiting', 'running', 'cancelling'].includes(job.state)

export function projectState(project, jobs) {
  const active = jobs.find(isActive)
  const ready = jobs.filter(job => job.download).length
  const running = !!active || ['transcribing', 'importing'].includes(project.status)
  const failed = ['import_failed', 'transcription_failed'].includes(project.status) ||
    jobs.find(job => job.kind === 'render')?.state === 'failed'
  const state = running ? 'running' : failed ? 'error' : ready ? 'ready'
    : project.video_filename ? 'editing' : 'draft'
  const label = {
    running: active?.state === 'waiting' ? 'Dalam antrean' : 'Diproses',
    error: 'Perlu diperiksa', ready: 'Klip siap', draft: 'Draf',
    editing: project.transcription_progress ? 'Dijeda' : project.status === 'transcribed' ? 'Ada transkrip' : 'Video siap',
  }[state]
  return { state, label, running, ready }
}

export function projectRows(projects, jobs, search, filter) {
  const byProject = new Map()
  for (const job of jobs) {
    if (!byProject.has(job.project_id)) byProject.set(job.project_id, [])
    byProject.get(job.project_id).push(job)
  }
  const query = search.trim().toLowerCase()
  return projects.flatMap(project => {
    if (query && ![project.title, project.video_filename, project.source_url].some(s => s?.toLowerCase().includes(query))) return []
    const info = projectState(project, byProject.get(project.id) || [])
    return !filter || filter === info.state ? [{ project, ...info }] : []
  })
}

export function projectSource(project) {
  if (!project.video_filename) return project.source_url || 'Belum ada video'
  const seconds = Math.floor(project.video_duration_seconds || 0)
  const duration = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0')
  return [project.ranges_only ? 'Impor sebagian' : 'Video', duration,
    ((project.video_size_bytes || 0) / 1048576).toFixed(1) + ' MB'].join(' · ')
}

export function resultGroups(jobs) {
  const groups = new Map()
  for (const job of jobs) {
    const plan = job.kind === 'select' && job.automatic
    if (!plan && job.kind !== 'render') continue
    const id = plan ? job.id : job.batch || 'manual'
    if (!groups.has(id)) groups.set(id, { id, clips: [], latest: 0 })
    const group = groups.get(id)
    group.latest = Math.max(group.latest, job.id)
    if (plan) group.plan = job
    else group.clips.push(job)
  }
  for (const { id, clips } of groups.values()) {
    clips.sort((a, b) => id === 'manual' ? b.id - a.id :
      (a.quality_rank ?? Infinity) - (b.quality_rank ?? Infinity) || a.rank - b.rank)
  }
  return [...groups.values()].sort((a, b) => b.latest - a.latest)
}
