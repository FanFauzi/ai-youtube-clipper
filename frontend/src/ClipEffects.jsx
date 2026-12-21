import './ClipEffects.css'

function Range({ label, value, onChange, min = 0, max, step = 1, unit = '%' }) {
  return <label className="fx-range">{label}<output>{value}{unit}</output>
    <input type="range" aria-label={label} value={value} min={min} max={max} step={step}
      onChange={event => onChange(Number(event.target.value))} />
  </label>
}

export default function ClipEffects({ value = {}, change, layout, duration, at, onUpload, musicName, sample, queueActive }) {
  const camera = ['portrait', 'gaming'].includes(layout)
  const fx = {
    zoom: 'off', amount: 10, start: 0, end: Math.min(2, duration ?? 2), saturation: 100,
    transition: 'off', fade: .35, music: 'off', music_volume: 16, duck: true,
    sfx: 'off', sfx_volume: 30, ...value,
  }
  const active = [fx.zoom, fx.transition, fx.track || fx.music, fx.sfx].filter(item => item !== 'off').length
    + Number(!!fx.beat) + Number(fx.saturation !== 100)
  const update = patch => change({ ...value, ...patch })
  const range = (label, key, max, min, step, unit) => <Range label={label} value={fx[key]}
    max={max} min={min} step={step} unit={unit} onChange={n => update({ [key]: n })} />

  return <details className="clip-effects">
    <summary>Gerak dan audio · {active ? active + ' aktif' : 'Nonaktif'}</summary>
    <div className="fx-controls">
      {sample && (fx.beat || fx.saturation !== 100) && <section>
        <strong>Gaya yang diterapkan</strong>
        {range('Saturasi aktif', 'saturation', 150, 50)}
        {fx.beat && range('Tempo aktif', 'beat', 6, 1, .1, ' dtk')}
        <button type="button" onClick={() => update({ saturation: 100, beat: null })}>Reset saturasi dan tempo</button>
      </section>}
      <section>
        <label>Zoom dinamis
          <select disabled={!camera} value={fx.zoom} onChange={e => update({ zoom: e.target.value })}>
            <option value="off">Tanpa zoom tambahan</option>
            <option value="auto">{fx.beat ? 'Otomatis · setiap ' + fx.beat + ' dtk' : 'Otomatis · penekanan dialog'}</option>
            {sample && <option value="manual">Atur waktu sendiri</option>}
          </select>
        </label>
        {!camera && <p>Gunakan Vertikal atau Gaming untuk zoom dinamis.</p>}
        {fx.zoom !== 'off' && <>
          <p>Kamera mendekat lalu kembali. {layout === 'gaming' && 'Hanya panel kamera yang bergerak.'}</p>
          {range('Kekuatan zoom', 'amount', 25, 3)}
        </>}
        {fx.zoom === 'manual' && <>
          {range('Mulai zoom', 'start', Number((fx.end - .3).toFixed(1)), 0, .1, ' dtk')}
          {range('Akhir zoom', 'end', duration, Number((fx.start + .3).toFixed(1)), .1, ' dtk')}
        </>}
      </section>
      <section>
        <label>Transisi awal dan akhir
          <select value={fx.transition} onChange={e => update({ transition: e.target.value })}>
            <option value="off">Tanpa transisi</option>
            <option value="black">Pudar ke hitam</option>
            <option value="white">Pudar ke putih</option>
          </select>
        </label>
        {fx.transition !== 'off' && range('Durasi tiap transisi', 'fade', 1, .1, .05, ' dtk')}
      </section>
      <section>
        <label>Musik latar
          <select value={fx.track ? 'local' : fx.music} onChange={e => {
            const next = { ...value, music: e.target.value }
            delete next.track
            change(next)
          }}>
            <option value="off">Tanpa musik</option>
            <option value="calm">Santai · 100 BPM</option>
            <option value="pulse">Energik · 125 BPM</option>
            {fx.track && <option value="local">{musicName || 'Musik lokal'}</option>}
          </select>
        </label>
        {onUpload && <>
          <label>Musik sendiri
            <input type="file" accept=".mp3,.wav" onChange={e => {
              const file = e.target.files[0]
              if (file) onUpload(file)
              e.target.value = ''
            }} />
          </label>
          <p>Pilih MP3 atau WAV berizin, maksimal 12 MiB. Aplikasi menyimpan hingga 60 detik pertama di proyek dan mengulang musik pendek.</p>
        </>}
        {(fx.track || fx.music !== 'off') && <>
          {range('Volume musik', 'music_volume', 60)}
          <label className="fx-duck"><input type="checkbox" checked={fx.duck}
            onChange={e => update({ duck: e.target.checked })} />Redupkan musik saat ada dialog</label>
        </>}
      </section>
      <section>
        <label>Efek suara
          <select value={fx.sfx} onChange={e => update({ sfx: e.target.value })}>
            <option value="off">Tanpa efek suara</option>
            <option value="pop">Pop</option>
            <option value="chime">Lonceng</option>
            <option value="whoosh">Desir</option>
          </select>
        </label>
        {fx.sfx !== 'off' && <>
          {range('Volume efek', 'sfx_volume', 80)}
          {sample && <button type="button" onClick={() => update({ sfx_at: fx.sfx_at == null ? at : null })}>
            {fx.sfx_at == null ? 'Pasang pada ' + at + ' dtk' : 'Di ' + fx.sfx_at + ' dtk · Kembali otomatis'}
          </button>}
        </>}
      </section>
    </div>
    <p>Waktu otomatis mengutamakan tanda tanya atau seru pertama, lalu awal dialog. Efek diterapkan satu kali per klip.</p>
    <div className="crop-actions">
      {sample && <button type="button" disabled={queueActive} onClick={sample}>Pratinjau 4 detik dari {at} dtk</button>}
      {active > 0 && <button type="button" onClick={() => change({})}>Matikan semua efek</button>}
    </div>
  </details>
}
