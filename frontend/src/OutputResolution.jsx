export default function OutputResolution({ resolution = 720, change }) {
  return <div className="output-resolution">
    <label>Resolusi MP4
      <select value={resolution} onChange={event => change({ resolution: Number(event.target.value) })}>
        <option value="720">720 × 1280 · Ringan</option>
        <option value="1080">1080 × 1920 · Full HD</option>
      </select>
    </label>
    {resolution === 1080 && <p>Full HD membutuhkan lebih banyak waktu, RAM dan ruang disk.
      Area sumber yang lebih kecil akan diperbesar tanpa menambah detail asli.</p>}
  </div>
}
