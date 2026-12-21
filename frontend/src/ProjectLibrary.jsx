import { projectRows, projectSource } from './projectWorkspace'
import { isYouTube } from './videoLinkUtils'

const icons = {
  search: <><circle cx="10" cy="10" r="6.5" /><path d="m15 15 6 6" /></>,
  arrow: <path d="m9 6 6 6-6 6" />,
  refresh: <path d="M20 10a8 8 0 1 0-2 8M20 4v6h-6" />,
  plus: <path d="M12 5v14M5 12h14" />,
  video: <><rect x="2" y="5" width="20" height="14" rx="4" /><path d="m10 9 5 3-5 3z" fill="currentColor" /></>,
  folder: <path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />,
  clips: <><path d="M3 8v11a2 2 0 0 0 2 2h11" /><rect x="7" y="3" width="14" height="14" rx="2" /><path d="m13 8 3 2-3 2z" /></>,
}

function Icon({ name }) {
  return <svg width="18" height="18" aria-hidden="true" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg>
}

export default function ProjectLibrary({ projects, jobs, loading, refresh, filters, change }) {
  const rows = projectRows(projects, jobs, filters.search, filters.status)
  return <>
    <header className="studio-heading">
      <h1>Proyek kamu <span>{projects.length}</span></h1>
      <a className="studio-primary" href="#new"><Icon name="plus" />Proyek baru</a>
    </header>
    {projects.length > 0 && <div className="library-tools">
      <label><Icon name="search" /><input type="search" aria-label="Cari proyek" placeholder="Cari nama proyek atau video"
        value={filters.search} onChange={e => change({ ...filters, search: e.target.value })} /></label>
      <select aria-label="Filter proyek" value={filters.status} onChange={e => change({ ...filters, status: e.target.value })}>
        <option value="">Semua status</option><option value="draft">Draf</option>
        <option value="editing">Siap diedit</option><option value="running">Diproses</option>
        <option value="ready">Klip siap</option><option value="error">Perlu diperiksa</option>
      </select>
      <button type="button" className="studio-button" aria-label="Muat ulang proyek" title="Muat ulang" disabled={loading} onClick={refresh}><Icon name="refresh" /></button>
    </div>}
    {rows.length > 0 ? <div className="library-list">
      {rows.map(({ project, state, label, ready }) => {
        const kind = project.source_url && isYouTube(project.source_url) ? 'youtube' : project.video_filename ? 'video' : 'folder'
        return <a className="library-row" href={'#project/' + project.id} key={project.id}>
          <span className={'library-icon ' + kind}><Icon name={kind === 'folder' ? 'folder' : 'video'} /></span>
          <div className="library-name"><strong>{project.title}</strong><small>{projectSource(project)}</small></div>
          <span className={'studio-status ' + state}>{label}</span>
          <span className="library-count"><Icon name="clips" />{ready} klip</span>
          <Icon name="arrow" />
        </a>
      })}
    </div> : <div className="library-empty">
      <Icon name={projects.length ? 'search' : 'folder'} />
      {loading ? <p role="status">Memuat proyek…</p> : projects.length ? <>
        <h2>Proyek tidak ditemukan</h2>
        <button type="button" className="studio-button" onClick={() => change({ search: '', status: '' })}>Hapus filter</button>
      </> : <><h2>Mulai dari video pertama</h2><p>Pilih Proyek baru untuk menempel tautan atau mengunggah file dari perangkat.</p></>}
    </div>}
  </>
}
