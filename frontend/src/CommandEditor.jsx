import { planEdit, previewStart } from './editorCommands'
import './CommandEditor.css'

export default function CommandEditor({ settings, duration, at, command, edit, sample, apply,
  undo, preview, blocked, queueActive, status, error }) {
  const plan = planEdit(command, settings, duration)
  const canZoom = ['portrait', 'gaming'].includes(settings.layout)
  const examples = [
    ['Zoom', duration >= 3 ? 'Zoom 12% detik 1-3' : 'Zoom otomatis 10%'],
    ['Subtitle', 'Subtitle podcast kuning di bawah'],
    ['Transisi', 'Transisi hitam 0,5 detik'],
    ['Musik', 'Musik santai 15%'],
  ]
  const starts = new Set()
  const sections = plan?.settings ? ['auto', 'start', 'end', 'current'].map(section => {
    const start = previewStart(plan, duration, at, section)
    if (starts.has(start)) return null
    starts.add(start)
    const title = section === 'auto' ? (plan.focus == null ? 'Awal' : 'Zoom') :
      section === 'end' ? 'Akhir' : section === 'start' ? 'Awal' : 'Posisi saat ini'
    return <button key={section} type="button" disabled={queueActive} aria-pressed={!!sample?.src && sample.at === start}
      onClick={() => preview(plan.settings, start)}>▶ {title} · {start} dtk</button>
  }) : []

  return <fieldset className="command-editor" disabled={blocked} aria-label="AI Editor">
    <div className="command-head">
      <strong>AI Editor · Perintah teks</strong>
      <span>Lokal · {duration} dtk</span>
    </div>
    <textarea aria-label="Perintah edit video" rows={2} maxLength={400} value={command}
      placeholder="Zoom 12% detik 1-3, subtitle podcast, transisi hitam dan musik santai 15%"
      onChange={e => edit(e.target.value)} />
    <div className="command-buttons">
      {examples.map(([label, text]) => <button type="button" key={label} title={text}
        disabled={(label === 'Zoom' && !canZoom) || command.length + text.length + 2 > 400}
        onClick={() => edit([command.trim(), text].filter(Boolean).join(', '))}>+ {label}</button>)}
      {command && <button type="button" className="command-clear" onClick={() => edit('')}>Batal</button>}
    </div>
    <details>
      <summary>Panduan perintah</summary>
      <p>Pisahkan pengaturan dengan koma atau baris baru. Waktu dihitung dari awal klip.
        Gunakan “matikan musik” atau “tanpa subtitle” untuk menonaktifkan.</p>
      <ul>
        <li>Zoom otomatis 10% atau zoom 12% detik 1-3. “Zoom perlahan” memakai 6%. Rentang 3–25% pada Vertikal dan Gaming.</li>
        <li>Subtitle gaming, podcast atau edukasi. Coba “subtitle karaoke warna putih ukuran 48 di tengah”.</li>
        <li>Transisi putih atau hitam selama 0,1–1 detik di awal dan akhir.</li>
        <li>Musik santai atau energik, 0–60%. “Volume musik 12%” mempertahankan musik pilihan.</li>
      </ul>
    </details>
    {queueActive && <p role="status">Antrean sedang aktif. Anda bisa menyusun perintah sekarang.
      Pratinjau video tersedia setelah antrean selesai.</p>}
    {plan?.error && <p role="alert">{plan.error}</p>}
    {plan?.settings && <div className="command-plan">
      <div>
        <strong>Usulan perubahan</strong>
        <ul aria-live="polite">{plan.changes.map(text => <li key={text}>{text}</li>)}</ul>
        <strong>Pratinjau dengan audio · maks. 4 detik</strong>
        <div className="command-buttons">{sections}</div>
        <div className="command-buttons">
          <button type="button" disabled={queueActive} aria-pressed={!!sample?.frame && sample.at === at}
            onClick={() => preview(plan.settings, at, true)}>Lihat bingkai · {at} dtk</button>
        </div>
        {status === 'trial' && <p role="status">Menyiapkan cuplikan 720p…</p>}
        {status === 'still' && <p role="status">Menyiapkan bingkai…</p>}
        {error && <p role="alert">{error}</p>}
        <p>Tinjau usulan ini sebelum menerapkan. Render tetap dijalankan terpisah.</p>
        <button type="button" className="highlight-save" onClick={() => apply(plan.settings)}>Terapkan perubahan</button>
      </div>
      {sample?.frame && <img alt={'Pratinjau perintah pada detik ' + sample.at}
        src={'data:image/jpeg;base64,' + sample.frame.image} />}
      {sample?.src && <video aria-label="Pratinjau perintah" controls playsInline autoPlay src={sample.src} />}
    </div>}
    {!plan && undo && <div className="command-head">
      <span role="status">Perintah diterapkan ke editor.</span>
      <button type="button" onClick={undo}>Urungkan perintah</button>
    </div>}
  </fieldset>
}
