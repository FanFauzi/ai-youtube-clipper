# Evaluasi kualitas klip

## Membaca hasil

Setelah render, buka **Kualitas** di kartu klip otomatis, editor vertikal atau riwayat antrean. Waktu pada laporan dihitung dari awal MP4. Pada kartu dan editor, tombol memulai pemutaran satu detik sebelum waktu yang ditandai jika memungkinkan.

Hasil dalam satu kelompok otomatis baru diurutkan setelah semua pekerjaan render selesai, gagal, atau dibatalkan. Nomor klip tetap mengikuti seleksi awal. Aplikasi mendahulukan status kelayakan, kemudian skor kualitas tertinggi, lalu nomor awal terkecil jika seri. Pekerjaan gagal, dibatalkan, belum dievaluasi dan evaluasi yang tidak lengkap dikeluarkan dari peringkat.

| Status | Tindakan |
|---|---|
| Siap publikasi | Skor minimal 80 dan seluruh pemeriksaan lulus. Periksa informasi, ejaan dan izin penggunaan sebelum membagikan. |
| Perlu ditinjau | Ada peringatan atau skor di bawah 80. Klik waktu untuk meninjau bagian yang ditandai. |
| Perlu perbaikan | Ada masalah teknis serius atau skor di bawah 55. Perbaiki sumber atau pengaturan dan render ulang. |
| Evaluasi belum lengkap | Pemeriksaan gagal. MP4 yang berhasil dirender tetap tersedia. |

Klip pertama yang lolos mendapat label **Rekomendasi terbaik**. Jika hasil terbaik masih perlu ditinjau, labelnya **Prioritas tinjauan**. Tidak ada rekomendasi jika semuanya bermasalah atau belum dinilai. Aplikasi tidak menerbitkan video secara otomatis.

Jika [perbaikan otomatis](REFINEMENT.md) aktif, evaluator yang sama menilai kandidat perbaikan. Kartu **Kualitas** menampilkan nilai versi yang dipilih. Rincian perbaikan menyertakan perbandingan kedua laporan.

## Faktor penilaian

Nilai tiap faktor berada pada skala 0–100. Skor akhir adalah rata-rata berbobot yang dibulatkan. Faktor tanpa nilai dikeluarkan dari pembagi dan memicu pemeriksaan manual atau status tidak lengkap.

| Faktor | Bobot | Bukti dan batas pengukuran |
|---|---:|---|
| Keutuhan cerita | 25% | [Penanda alur](STORY.md) dari Qwen atau aturan lokal, termasuk klimaks dan penutup. Pertanyaan akhir atau kalimat menggantung menurunkan skor. Tanpa penutup yang jelas, klip perlu ditinjau. |
| Pembukaan | 15% | Awal ucapan, teks subtitle yang mulai dalam tiga detik pertama, pertanyaan, reaksi dan pengantar. Jeda minimal dua detik atau pembukaan yang bergantung pada kalimat sebelumnya memicu tinjauan. |
| Subtitle | 20% | Durasi minimal 650 ms, maksimal 20 karakter per detik, dua baris dan 32 karakter per baris. Waktu bicara diperkirakan dengan Silero VAD dan dibandingkan dengan rentang subtitle, toleransi 150 ms. Cakupan di bawah 85% perlu diperiksa, di bawah 50% perlu perbaikan. |
| Posisi wajah | 15% | YuNet atau detektor Haar OpenCV memeriksa wajah terbesar setiap dua detik pada MP4. Mode gaming hanya memeriksa panel kamera 720 × 400 atau 1080 × 600. Nilai menunjukkan persentase sampel dengan ukuran, posisi dan jarak tepi yang sesuai. Di bawah 70% perlu diperiksa. |
| Kejernihan audio | 25% | Level saat bicara, puncak tiap kanal AAC sebelum pencampuran, dan perbedaan level terhadap jeda bila tersedia. Level di luar −32 sampai −7 dBFS, kontras di bawah 6 dB atau minimal 0,1% sampel mendekati batas digital memicu peringatan. |

Pemeriksaan teknis juga mencakup H.264, ukuran sesuai pilihan 720 × 1280 atau 1080 × 1920, 30 fps, AAC dan kecocokan durasi masing-masing aliran dengan rentang klip dalam toleransi 250 ms. Suara hening, level bicara di bawah −45 dBFS atau minimal 1% sampel di dekat batas digital memerlukan perbaikan.

Keputusan ini menggunakan ambang editorial awal. VAD dapat menangkap dialog gim. Kontras terhadap jeda hanya perkiraan, bukan pengukuran pemahaman penonton. Pemeriksaan teks menggunakan data yang dipakai saat membuat subtitle. Kesalahan transkripsi, tampilan huruf pada setiap frame dan identitas pembicara tetap perlu ditinjau. Tanpa wajah pada mode potret yang mengikuti objek, faktor wajah tidak diberi nilai.

## Integrasi

- `GET /api/v1/queue` menyertakan `quality` dengan `version`, `score`, `status`, `checks` dan `errors`. Setiap pemeriksaan menyertakan nilai, catatan, metrik, tingkat masalah serta waktu relatif `at` bila tersedia.
- `quality_rank` dan `best` dihitung per proyek dan `batch`. Nilai `best=true` dapat berarti prioritas tinjauan. Baca `quality.status` untuk membedakan `ready`, `review`, `fix` dan `incomplete`. Render manual tidak ikut peringkat kelompok otomatis.
- Ekspor langsung lewat `POST /api/v1/projects/{id}/highlights/{clip_id}/vertical/render` mengembalikan MP4 dan laporan JSON di header `X-Clip-Quality`. Pratinjau gambar tidak menjalankan evaluasi.
- Evaluasi berjalan lokal di dalam pekerjaan render. Model suara berasal dari faster-whisper. Model wajah opsional mengikuti [pemasangan multimodal](MULTIMODAL.md). Evaluator tidak memanggil Qwen lagi. Ringkasan disimpan dalam opsi pekerjaan tanpa menyimpan sampel gambar atau suara tambahan.
- Ekspor lama dapat diunduh seperti semula. Render ulang untuk memperoleh penilaian. Skor kualitas akhir terpisah dari skor potensi viral yang digunakan sebelum render.

## Pengujian 17 Desember 2026

Rekaman streamer 130 detik dengan transkrip aktif 33 segmen menghasilkan tiga MP4 gaming dan SRT. Seleksi, tiga render dan evaluasi memerlukan 159,8 detik pada satu pengujian lokal. Pengukuran tidak mencakup transkripsi. Seluruh laporan dan peringkat tetap sama setelah aplikasi dimulai ulang.

| Klip | Cerita | Pembukaan | Subtitle | Wajah | Audio | Total | Status |
|---|---:|---:|---:|---:|---:|---:|---|
| 1 | 70 | 100 | 95 | 86 | 100 | 89 | Perlu ditinjau |
| 2 | 40 | 100 | 100 | 100 | 100 | 85 | Perlu ditinjau |
| 3 | 30 | 65 | 100 | 100 | 100 | 77 | Perlu ditinjau |

Klip pertama menjadi prioritas tinjauan. Semua klip masih memerlukan pemeriksaan akhir cerita. Pada browser Chrome lebar 400 piksel, kelima faktor terlihat tanpa gulir horizontal dan tombol cerita membuka detik 23,552 pada klip pertama. Hasil ini belum mengukur kesesuaian penilaian dengan penilai manusia.

Dari direktori `backend`, gunakan lingkungan Python proyek dan folder masukan dari [uji unggahan otomatis](AUTO_CLIPS.md). Tentukan direktori keluaran yang belum ada.

```powershell
python -m unittest discover -s tests -p test_clip_quality.py
python storage/experiments/multimodal_e2e.py storage/experiments/adaptive_validation/source_demo storage/experiments/adaptive_validation/quality_demo
```
