import assert from 'node:assert/strict'
import test from 'node:test'
import { projectRows, projectSource, projectState, resultGroups } from '../src/projectWorkspace.js'

const draft = { id: 'a', title: 'Sesi satu', status: 'draft' }
const video = { id: 'b', title: 'Sesi dua', status: 'transcribed', video_filename: 'Malam.mp4',
  video_duration_seconds: 3661, video_size_bytes: 1048576 }
const done = { id: 20, project_id: 'b', kind: 'render', state: 'done', download: true }
const active = { ...done, id: 24, state: 'waiting', download: false }

test('search and status filters use jobs belonging to the right project', () => {
  const projects = [draft, video], jobs = [active, done]
  const rows = projectRows(projects, jobs, ' maLAM ', 'running')
  assert.equal(rows.length, 1)
  assert.equal(rows[0].project.id, 'b')
  assert.equal(rows[0].ready, 1)
  assert.equal(projectRows(projects, jobs, 'sesi', 'draft')[0].project.id, 'a')
  assert.equal(projectRows(projects, jobs, 'satu', 'ready').length, 0)
  assert.equal(projectSource(video), 'Video · 61:01 · 1.0 MB')
  assert.match(projectSource({ ...video, ranges_only: true }), /sebagian/)
})

test('active and failed jobs take precedence over existing downloads', () => {
  assert.equal(projectState(video, [done]).state, 'ready')
  assert.equal(projectState(video, [active, done]).running, true)
  assert.equal(projectState(video, [{ ...active, state: 'failed' }, done]).state, 'error')
  assert.equal(projectState({ ...draft, status: 'importing' }, []).running, true)
  assert.equal(projectState({ ...video, transcription_progress: { percent: 45 } }, []).label, 'Dijeda')
})

test('manual, historical, current and waiting renders remain accessible without mutating the queue', () => {
  const jobs = [
    { id: 31, kind: 'select', automatic: { count: 3 } },
    { ...active, batch: 22, rank: 2, quality_rank: 1 },
    { ...done, id: 23, batch: 22, rank: 1, quality_rank: 2 },
    { ...done, id: 21, batch: 18 }, done,
    { ...done, id: 7 }, { kind: 'transcribe', id: 32 },
  ]
  const before = structuredClone(jobs)
  const groups = resultGroups(jobs)
  assert.deepEqual(groups.map(group => group.id), [31, 22, 18, 'manual'])
  assert.equal(groups[0].plan.id, 31)
  assert.deepEqual(groups.map(group => group.clips.map(job => job.id)), [[], [24, 23], [21], [20, 7]])
  assert.deepEqual(jobs, before)
})
