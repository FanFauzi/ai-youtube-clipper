# Perbaikan otomatis klip

## Cara menggunakan

Di **Klip otomatis**, biarkan **Perbaiki klip secara otomatis** tercentang. Pengaturan berlaku untuk unggahan otomatis, pembuatan klip dari proyek lama, dan antrean beberapa video. Render manual mengikuti pengaturan pengguna tanpa percobaan perbaikan tambahan.

Setelah render awal, aplikasi menjalankan [evaluasi kualitas](CLIP_QUALITY.md). Bila ada tindakan yang sesuai dan RAM tersedia, pekerja mencoba satu render tambahan memakai sumber asli. Semua penyesuaian yang dipilih diterapkan bersama. Proses mengikuti batas thread antrean, berjalan berurutan, dan tidak mengulangi transkripsi atau permintaan Qwen.

Pada kartu klip atau riwayat, buka rincian perbaikan. Tabel memperlihatkan skor setiap faktor pada versi awal dan versi uji. Jika perbaikan diterima, tombol **Putar**, **MP4** dan **SRT** utama memakai versi baru. Pemutar pembanding serta tautan **MP4 awal** dan **SRT awal** tersedia di rincian. Hasil lama yang dibuat sebelum fitur ini tetap tersedia. Untuk mencoba fitur pada proyek lama, jalankan **Buat klip otomatis**.

## Kapan sistem mencoba perbaikan

| Faktor | Tindakan |
|---|---|
| Cerita | Periksa segmen utuh hingga 12 detik sebelum atau sesudah klip. Perluasan harus menambahkan pembukaan atau penutup yang teridentifikasi dan menaikkan skor cerita. Sistem mempertahankan rentang awal, jenis penanda cerita dan batas 60 detik. Perluasan tidak melintasi jeda lebih dari 4,5 detik, perpindahan topik yang terdeteksi atau klip lain yang dipilih dalam kelompok yang sama. |
| Wajah | Jika evaluator memperingatkan posisi wajah, YuNet memeriksa sumber sekitar sekali per detik. Kamera mengikuti titik wajah yang dihaluskan dan menyesuaikan zoom. Diperlukan sedikitnya dua sampel dan deteksi pada seperempat sampel. Tanpa [model YuNet terverifikasi](MULTIMODAL.md) atau bukti memadai, langkah ini dilewati. |
| Subtitle | Rapikan pembagian baris, gunakan hingga 400 ms jeda yang tersedia, atau gabungkan frasa pendek dengan frasa berdekatan. Jeda antarfrasa yang digabung maksimal 120 ms. Hasil harus memenuhi batas 650–5.500 ms, dua baris, 32 karakter per baris dan 20 karakter per detik. Kata tidak dihapus atau ditulis ulang. Subtitle tertanam dan SRT keluaran memakai daftar waktu yang sama. |
| Audio | Jika level bicara di luar −32 sampai −7 dBFS atau sedikitnya 0,1% sampel hampir mencapai batas digital, arahkan level bicara ke −18 dBFS. Perubahan dibatasi ±12 dB dan diikuti pembatas puncak FFmpeg. Audio tanpa pengukuran level bicara dilewati. |

Penanda cerita memanfaatkan analisis transkrip dan sinyal multimodal yang sudah tersedia. Pembukaan yang lemah tanpa konteks tambahan, suara yang sudah pecah, musik yang menutupi ucapan, serta kesalahan kosakata masih memerlukan pemeriksaan. Skor akhir yang tinggi tetap dapat berstatus **Perlu ditinjau**.

## Pemilihan hasil

Sistem menerima versi uji jika skor total naik, status publikasi tidak memburuk, tidak ada kegagalan teknis, tidak ada nilai faktor terukur yang turun atau hilang dan tidak ada peringatan yang memburuk. Skor seri mempertahankan versi awal. MP4 uji yang ditolak dibuang, sedangkan ringkasan perbandingan tetap tersedia. Jika percobaan gagal, versi awal tetap dapat diunduh.

Hanya hasil terpilih yang dipakai dalam peringkat kualitas. Penyimpanan tambahan diperlukan untuk versi perbaikan yang diterima. Mengganti video proyek membersihkan kedua pasangan hasil seperti ekspor lainnya.

## API

- `POST /api/v1/projects/{id}/video?auto_clips_count=3&layout=gaming&refine=true`
- `POST /api/v1/projects/{id}/auto-clips` menerima JSON `{"count":3,"layout":"gaming","refine":true}`. Jika parameter tidak diberikan, perbaikan aktif untuk permintaan otomatis baru.
- `GET /api/v1/queue` mengembalikan `refinement` untuk percobaan otomatis. Nilai `state` berupa `skipped`, `failed`, `kept` atau `accepted`. Bila ada perbandingan, lihat `changes`, `before`, `after`, `original_start`, `original_end`, `start`, `end` dan `bounds_changed`.
- `clip_id` mengacu ke pilihan highlight semula. `export_clip_id`, `start`, `end`, `story`, `potential`, `camera` dan `quality` di tingkat pekerjaan menggambarkan versi unduhan utama. Perluasan batas hanya berlaku untuk ekspor. Pilihan manual dan transkrip tetap utuh.
- `GET /api/v1/queue/{id}/video` dan `GET /api/v1/queue/{id}/subtitles.srt` memakai `version=best` secara bawaan. Gunakan `?version=original` untuk versi awal.

## Verifikasi 17 Desember 2026

Uji antrean memakai kembali transkrip rekaman streamer 130 detik. Seleksi, tiga render awal, satu render ulang dan evaluasi selesai dalam 149,5 detik pada satu pengujian lokal. Angka ini tidak mencakup transkripsi.

| Klip | Awal | Uji | Keputusan |
|---|---:|---:|---|
| 1 | 89 | 90 | Diterima. Skor subtitle naik dari 95 ke 100. |
| 2 | 85 | — | Tidak ada perbaikan yang sesuai. |
| 3 | 77 | — | Tidak ada perbaikan yang sesuai. |

Pada klip pertama, frasa setengah detik digabung ke frasa sebelumnya. SRT berubah dari 11 menjadi 10 entri dengan urutan 40 kata yang sama. Chrome lebar 400 piksel memutar kedua MP4, memuat kedua SRT dan menampilkan lima baris perbandingan. Ketiga klip masih perlu ditinjau karena penutup cerita belum jelas.

Uji terpisah pada salinan klip kedua memakai sumber dengan volume diturunkan 20 dB dan kamera awal diperbesar dua kali. Setelah perbaikan, 12 dari 12 sampel wajah berada di area aman, semula 0 dari 12. Level bicara berubah dari −38,4 menjadi −26,4 dBFS dan skor total dari 61 menjadi 85. Ini pengujian dengan gangguan buatan. Perluasan batas cerita diuji memakai dialog simulasi dan pemeriksaan pasangan MP4/SRT.

Dari direktori `backend`, jalankan dengan lingkungan proyek aktif. Uji video memakai direktori sumber dari [uji klip otomatis](AUTO_CLIPS.md) dan folder hasil baru.

```powershell
python -m unittest discover -s tests -p test_refinement.py
python -m unittest discover -s tests -p test_auto_clips.py
python storage/experiments/multimodal_e2e.py storage/experiments/adaptive_validation/source_demo storage/experiments/adaptive_validation/refinement_demo
```
