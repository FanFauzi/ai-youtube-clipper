const feedback = {
  fit: 'Teks sumber akan terpotong. Layar utuh dipakai agar teks terbaca tanpa subtitle ganda.',
  source: 'Teks sumber terdeteksi. Tidak ada subtitle tambahan.',
  detected: 'Teks sumber terdeteksi. Periksa apakah subtitle muncul dua kali.',
  cropped: 'Teks sumber mungkin terpotong. Posisi pilihan Anda dipertahankan. Untuk menghindari teks ganda, pilih Layar utuh.',
}

export function CaptionNotice({ action }) {
  return feedback[action] ? <p role="status">{feedback[action]}</p> : null
}

export default function CaptionPolicy({ value, change }) {
  return <div className="caption-policy">
    <label>Subtitle dalam MP4
      <select value={value} onChange={e => change(e.target.value)}>
        <option value="auto">Deteksi teks sumber</option>
        <option value="add">Selalu tambah subtitle</option>
        <option value="source">Jangan tambah subtitle</option>
      </select>
    </label>
    <p>{value === 'auto' ? 'Jika teks terdeteksi, Clipforge menghindari subtitle ganda. Vertikal otomatis tanpa zoom dapat beralih ke layar utuh agar teks tidak terpotong. Periksa pratinjau.' :
      value === 'source' ? 'Teks yang sudah ada tetap terlihat. File SRT tetap tersedia.' :
        'Pakai gaya subtitle pilihan Anda meski ada teks pada video sumber.'}</p>
  </div>
}
