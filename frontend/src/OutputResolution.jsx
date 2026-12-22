export default function OutputResolution({ resolution = 720, change, fastEncode, compact }) {
  return <div className="output-resolution">
    <label>Resolusi MP4
      <select value={resolution} onChange={event => change({ resolution: Number(event.target.value) })}>
        <option value="720">720 × 1280 · Ringan</option>
        <option value="1080">1080 × 1920 · Full HD</option>
      </select>
    </label>
    <label>Enkode MP4
      <select value={compact ? 'compact' : fastEncode ? 'fast' : 'standard'}
        onChange={e => change(compact === undefined ? { fastEncode: e.target.value === 'fast' }
          : { fast_encode: e.target.value === 'fast', compact: e.target.value === 'compact' })}>
        <option value="standard">Standar</option>
        <option value="fast">Cepat · eksperimen</option>
        {compact !== undefined && <option value="compact">Ukuran kecil · lebih lama</option>}
      </select>
    </label>
    {fastEncode && <p>Enkode cepat dapat memperbesar MP4 dan mengurangi detail pada gerakan cepat.</p>}
    {resolution === 1080 && <p>Full HD membutuhkan lebih banyak waktu, RAM dan ruang disk.
      Area sumber yang lebih kecil akan diperbesar tanpa menambah detail asli.</p>}
  </div>
}
