const icons = {
  search: <><circle cx="10" cy="10" r="6.5" /><path d="m15 15 6 6" /></>,
  arrow: <path d="m9 6 6 6-6 6" />,
  refresh: <path d="M20 10a8 8 0 1 0-2 8M20 4v6h-6" />,
  plus: <path d="M12 5v14M5 12h14" />,
  video: <><rect x="2" y="5" width="20" height="14" rx="4" /><path d="m10 9 5 3-5 3z" fill="currentColor" /></>,
  folder: <path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />,
  clips: <><path d="M3 8v11a2 2 0 0 0 2 2h11" /><rect x="7" y="3" width="14" height="14" rx="2" /><path d="m13 8 3 2-3 2z" /></>,
}

export default function StudioIcon({ name }) {
  return <svg width="18" height="18" aria-hidden="true" viewBox="0 0 24 24" fill="none"
    stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg>
}
