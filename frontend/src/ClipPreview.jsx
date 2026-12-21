import { useEffect, useRef, useState } from 'react'

export default function ClipPreview({ src, clip, closing, full = false }) {
  const [failed, setFailed] = useState(false)
  const subtitles = useRef(null)
  useEffect(() => {
    if (!clip.track || !subtitles.current) return
    const url = URL.createObjectURL(new Blob([clip.track], { type: 'text/vtt' }))
    subtitles.current.src = url
    return () => URL.revokeObjectURL(url)
  }, [clip.track])
  const start = closing ? Math.max(clip.start, clip.end - 5) : clip.start
  const end = full || closing ? clip.end : Math.min(clip.end, clip.start + 5)
  if (failed) return <small role="alert">Salinan lokal gagal diputar. Gunakan tautan waktu di atas.</small>
  return <video aria-label={full ? 'Pratinjau klip' : closing ? 'Pratinjau penutup' : 'Pratinjau pembuka'} controls playsInline autoPlay preload="metadata"
    src={src + '#t=' + start + ',' + end}
    onError={() => setFailed(true)}
    onLoadedMetadata={({ currentTarget: video }) => {
      if (video.duration < end) setFailed(true)
      else video.currentTime = start
    }}
    onPlay={({ currentTarget: video }) => {
      if (video.currentTime < start || video.currentTime >= end) video.currentTime = start
    }}
    onTimeUpdate={({ currentTarget: video }) => {
      if (video.currentTime >= end || video.currentTime < start) video.pause()
    }}>
    {clip.track && <track ref={subtitles} kind="subtitles" label="Waktu yang disunting" srcLang="mul" default />}
  </video>
}
