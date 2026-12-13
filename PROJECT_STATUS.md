# Status proyek AI YouTube Video Clipper

**Tahap terakhir per 13 Desember 2026 — transkripsi lokal Indonesia–Inggris.** Cabang pengembangan terbaru sudah mencakup alur membuat proyek, mengunggah video, dan menghasilkan transkrip JSON bertimestamp. Seleksi highlight dan pembuatan klip Shorts masih menunggu implementasi.

Branch `main` pada commit `6a04e78` berisi kerangka React/Vite dan FastAPI dengan endpoint `/` dan `/health`. Kode terlengkap ada di `fix/indonesian-transcription` pada commit `b6f30dc` (10 Desember 2026, WIB). Empat PR pengembangan masih terbuka saat diperiksa. [Commit main](https://github.com/FanFauzi/ai-youtube-clipper/commit/6a04e78514ae7b57de733ad0d32285461d86397b) · [Commit pengembangan terbaru](https://github.com/FanFauzi/ai-youtube-clipper/commit/b6f30dcc640a7304408febe9948f643510a65e8d)

## Pekerjaan yang sudah ada di cabang pengembangan

| Tahap | Implementasi | PR |
| --- | --- | --- |
| 1. Fondasi aplikasi | Dashboard React untuk membuat, melihat, dan menghapus proyek. Backend FastAPI menyimpan data di SQLite. URL YouTube disimpan sebagai referensi proyek. | [#1](https://github.com/FanFauzi/ai-youtube-clipper/pull/1) |
| 2. Impor video lokal | Unggah file MP4, MOV, MKV, WEBM, atau M4V, dengan batas 500 MB dan 10 menit. FFprobe memvalidasi stream dan durasi video. | [#2](https://github.com/FanFauzi/ai-youtube-clipper/pull/2) |
| 3. Transkripsi lokal | Faster-Whisper berjalan di latar belakang pada CPU. API dan dashboard menyediakan status proses dan hasil transkrip JSON bertimestamp. | [#3](https://github.com/FanFauzi/ai-youtube-clipper/pull/3) |
| 3a. Penyempurnaan Indonesia–Inggris | Setiap potongan audio 20 detik diuji dengan kandidat `id` dan `en`. Skor kualitas menentukan kandidat yang dipilih, dan dashboard menyediakan tombol untuk mengulang transkripsi. | [#4](https://github.com/FanFauzi/ai-youtube-clipper/pull/4) |

PR disusun berurutan. #1 menargetkan `main`, #2 menargetkan cabang #1, #3 menargetkan cabang #2, dan #4 menargetkan cabang #3.

## Tahap berikutnya

1. Uji akurasi transkripsi dengan video Indonesia–Inggris yang representatif, terutama saat penutur berganti bahasa dalam satu potongan audio.
2. Pilih highlight dari transkrip dan tentukan batas waktu tiap calon klip.
3. Buat subtitle, crop vertikal 9:16, pratinjau klip, dan ekspor MP4 dengan FFmpeg.

## Verifikasi sesi ini

- `npm run build` lulus pada commit `b6f30dc`.
- `npm run lint` menemukan satu pelanggaran `react-hooks/set-state-in-effect` pada `frontend/src/App.jsx:31`, saat efek memanggil `loadProjects()`.
- Uji API lokal lulus untuk membuat dan menghapus proyek di SQLite, memvalidasi video sintetis dengan FFprobe, menolak file video rusak, mengulang transkripsi, dan mereset transkrip saat video diganti.
- Uji transkripsi menggunakan model dan dekode audio tiruan untuk memeriksa pemilihan kandidat `id`/`en` dan timestamp JSON. Akurasi dan performa Faster-Whisper pada video nyata belum diverifikasi.
