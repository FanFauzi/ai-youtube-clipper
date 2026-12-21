# Impor video dari tautan

Gunakan video yang Anda miliki atau punya izin untuk diunduh dan diproses. Impor menghubungi server sumber lewat internet. Video dan hasil olahan tersimpan di komputer ini.

## Mulai

1. Di lingkungan Python backend, jalankan `python -m pip install -r requirements.txt`. Pastikan `node --version`, `ffmpeg -version` dan `ffprobe -version` berfungsi di terminal backend, lalu mulai ulang backend. Impor YouTube memakai `yt-dlp[default]` dengan Node.js untuk [dukungan JavaScript YouTube](https://github.com/yt-dlp/yt-dlp/wiki/EJS).
2. Tempel tautan di **Proyek baru → Tautan**. Kosongkan nama agar aplikasi memakai judul YouTube atau nama file. Untuk impor penuh YouTube pilih **Impor biasa · Whisper**. Klik **Impor video**. Untuk membuat klip sekaligus, buka **Klip otomatis**, aktifkan **Proses otomatis setelah unggah atau impor** dan pilih **Impor dan buat klip**.
3. Untuk proyek kosong yang sudah ada, pilih **Sumber → Tautan**. Periksa alamat dan klik **Impor video** atau cari momen cepat pada tautan YouTube. Nama proyek lama dipertahankan. Impor tidak dapat mengganti video yang sudah ada.
4. Pantau antrean atau kartu proyek. Saat ukuran diketahui, aplikasi menampilkan persentase. Bila ukuran belum diketahui, aplikasi menampilkan jumlah MB yang diterima. Setelah video lolos pemeriksaan, aplikasi dapat memulai transkripsi otomatis.

## Sumber dan batas

- **YouTube** mendukung tautan satu video publik, termasuk `watch?v=…`, `youtu.be/…`, Shorts, embed dan rekaman siaran yang sudah tersedia. Parameter waktu dan daftar putar diabaikan. Aplikasi mengambil video lengkap. Kanal, daftar putar tanpa ID video, siaran aktif dan video dengan akses khusus tidak didukung. Impor biasa memilih MP4 H.264 hingga 720p. Jalur cepat menawarkan batas 480p, 720p atau 1080p untuk unduhan baru. Aplikasi dapat memilih resolusi lebih rendah sesuai ketersediaan trek dan perkiraan ukuran video serta audio. Ukuran aktual tetap diperiksa.
- **File langsung** memerlukan HTTPS pada port 443 dengan nama file berakhiran MP4, MOV, MKV, WebM atau M4V. Tautan halaman berbagi yang menampilkan pemutar HTML tidak dapat digunakan. Aplikasi memeriksa alamat IP publik dan sertifikat TLS untuk setiap tujuan, termasuk maksimal lima pengalihan.
- Maksimal 500 MB dan dua jam per video. Batas waktu 30 menit diperiksa selama transfer. Sisakan ruang untuk file sementara dan penggabungan audio dengan FFmpeg. FFprobe memeriksa durasi dan keberadaan trek video sebelum file diterima.
- Gunakan **Keluarkan** saat menunggu atau **Batalkan impor** saat berjalan. Pembatalan dapat menunggu operasi jaringan atau pemeriksaan media selesai. Jika backend terhenti, impor yang terputus masuk antrean lagi dari awal. Menutup tab tidak menghentikan backend.
- Jika gagal, buka kembali **Sumber → Tautan**. Untuk tautan sementara, tempel ulang alamat lengkap yang masih berlaku. Saat impor, parameter kueri file HTTPS disimpan di pekerjaan aktif dalam database lokal dan dihapus dari pekerjaan setelah selesai, gagal atau dibatalkan. Mode **Proyek baru → Draf** menyimpan alamat lengkap di proyek. Hindari menyimpan tautan rahasia sebagai referensi.
- Jika YouTube tidak menyediakan format yang sesuai atau akses publik gagal, gunakan unggahan file lokal yang berizin.

## API

Kirim `POST /api/v1/projects` dengan badan JSON berikut, menggunakan tautan video Anda sendiri.

```json
{
  "source_url": "https://cdn.example.org/episode.mp4",
  "import_video": true,
  "automatic": { "count": 3, "layout": "gaming", "refine": true }
}
```

Respons 201 memuat proyek berstatus `importing`. Hilangkan `automatic` untuk berhenti setelah impor. Tanpa `import_video: true`, pembuatan proyek memerlukan `title` dan hanya menyimpan referensi.

Untuk proyek kosong, kirim `POST /api/v1/projects/{project_id}/import` dengan `source_url` dan opsi `automatic` atau `{}` untuk memakai referensi tersimpan. Respons 202 menyertakan ID pekerjaan. Proyek yang sedang diproses atau sudah memiliki video akan menghasilkan 409.

Pantau `GET /api/v1/queue` untuk pekerjaan berjenis `import`. Objek `progress` mencakup `stage`, `bytes` dan `total`. Tahapannya adalah `waiting`, `connecting`, `downloading` dan `checking`. Gunakan `DELETE /api/v1/queue/{id}` untuk membatalkan. Jika gagal, proyek berstatus `import_failed` dan pesan kegagalan ada di `error` pekerjaan.
