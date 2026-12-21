# Klip otomatis dari satu unggahan

Mode ini membuat MP4 vertikal dan subtitle di komputer lokal. Aplikasi tidak memublikasikan hasil ke platform mana pun.

## Cara menggunakan

1. Di **Klip otomatis**, pilih batas 1–10 klip per video dan tata letak **Vertikal** atau **Gaming**. Pilihan awal adalah tiga klip vertikal. Buka **Subtitle untuk klip otomatis** untuk memilih [template](SUBTITLES.md#template-subtitle-dinamis) kelompok. Di **Atur template per klip**, pilih nomor urut awal lalu sesuaikan subtitle dan garis progres. Gunakan **Ikuti kelompok lagi** untuk menghapus pengaturan khusus. Tata letak kamera berlaku untuk seluruh kelompok.
2. Pilih **File lokal** atau impor biasa. Buka **Klip otomatis** lalu aktifkan **Proses otomatis setelah unggah atau impor**. Opsi ini awalnya mati agar unggahan biasa tetap tersedia. Untuk beberapa video yang sudah diunggah dan belum ditranskripsikan, aktifkan opsi tadi lalu pilih **Antrekan … video baru · Klip otomatis**. Setelan ini berlaku untuk permintaan yang dikirim dari halaman saat ini.
3. Pada proyek yang sudah ada, tombol **Buat hingga … klip** di tab **Buat klip** menjalankan pengaturan yang dipilih untuk proyek itu saja. Bila transkrip sudah selesai, aplikasi menggunakan versi aktif beserta koreksinya. Jika ada kandidat, pemilihan otomatis memperbarui pilihan highlight. Ekspor lama tetap dapat diunduh melalui riwayat.
4. Pantau [antrean](JOB_QUEUE.md). Anda boleh menutup tab selama backend masih hidup. Jika transkripsi dijeda, gunakan **Lanjutkan** untuk mempertahankan target jumlah klip dan tata letaknya.
5. Buka **Kualitas** untuk meninjau [hasil evaluasi MP4](CLIP_QUALITY.md). Skor **Potensi viral** tetap tersedia sebagai penilaian awal. Gunakan **MP4** dan **SRT** untuk mengunduh hasil. Bila perlu, buka highlight tersimpan dan gunakan [editor vertikal](VERTICAL_RENDER.md) untuk merender ulang dengan posisi manual.

## Cara kerja

- Transkripsi baru memakai [pemilihan bahasa adaptif](ADAPTIVE_LANGUAGE.md), petunjuk kamus dan [checkpoint](TRANSCRIPTION_RESUME.md). Ketika transkripsi selesai, pekerjaan seleksi dibuat dalam transaksi yang sama dengan pembaruan status pekerjaan awal.
- Seleksi menggunakan hingga 10 [kandidat highlight](HIGHLIGHTS.md) berdurasi 20–60 detik. Aplikasi mempertimbangkan [keutuhan cerita](STORY.md) bersama skor potensi, lalu menyaring rentang bertumpuk dan dialog yang terlalu mirip. Hanya kandidat yang punya subtitle yang bisa masuk antrean render. Jika ada 7 momen layak dari permintaan 10, template nomor 8–10 dilewati. Peringkat kualitas akhir tidak mengubah nomor klip.
- Jumlah klip adalah batas maksimum. Jika tidak ada kandidat, transkrip tetap tersedia untuk ditinjau. Aplikasi tidak menambah jeda hening untuk mencapai target. Seleksi dan pembuatan seluruh pekerjaan render disimpan dalam satu transaksi. Pembatalan seleksi tidak menghapus transkrip.
- Setiap klip dirender sebagai pekerjaan terpisah, dengan pelacakan otomatis dan [subtitle tertanam](SUBTITLES.md). Kegagalan satu render tidak membatalkan klip lain. Pilihan **Gaming** mempertahankan layar game penuh di bawah panel kamera. Jika wajah tidak terdeteksi, panel kamera memakai sudut kiri atas dan pengguna mendapat pemberitahuan untuk memeriksanya.
- MP4 720 × 1280 pada 30 fps dan SRT dengan waktu relatif terhadap awal klip tersedia di folder `exports` proyek. SRT dibuat dari revisi yang sama dengan MP4. Unduh hasil sebelum mengganti video atau menghapus proyek.

## Perbaikan setelah render

Opsi **Perbaiki klip secara otomatis** menjalankan [perbandingan sebelum dan sesudah](REFINEMENT.md) di pekerjaan render yang sama. Kirim `refine=false` pada parameter unggahan atau `"refine": false` pada JSON permintaan `/auto-clips` untuk melewati percobaan tambahan. Peringkat akhir memakai hasil yang lolos evaluasi.

## Arti skor potensi viral

Skor editorial lokal ini membantu menentukan urutan peninjauan. Aplikasi tidak mengambil statistik penonton, tren atau data performa platform. Skor 80/100 tidak berarti peluang viral 80%. Kesalahan transkripsi dapat memengaruhi penilaian.

Tabel ini menjelaskan skor awal dialog. Saat ada bukti audio atau visual, [analisis multimodal](MULTIMODAL.md) menggabungkannya dengan skor dialog sebelum menyaring kandidat yang bertumpuk. Klik waktu di rincian skor untuk memeriksa momen terkait pada MP4.

| Faktor | Poin maksimal | Perhitungan |
|---|---:|---|
| Pembuka menarik | 25 | Pertanyaan atau kata reaksi pada sepuluh kata pertama |
| Perubahan cerita | 15 | Kata yang menandakan peralihan atau kejutan dalam cerita |
| Reaksi | 15 | Kata reaksi atau tanda seru |
| Akhir kalimat | 10 | Teks ditutup tanda baca akhir kalimat |
| Kepadatan ucapan | 15 | Proporsi durasi klip dengan teks, dengan rentang bertumpuk dihitung sekali |
| Variasi kata | 10 | Bertambah sampai 40 kata berbeda |
| Durasi | 10 | Nilai tertinggi di sekitar 35 detik, turun satu poin per selisih 2,5 detik |

Penilaian ini memakai aturan tetap sehingga tidak memerlukan Ollama. Pemeringkatan Qwen tetap tersedia pada alur manual.

## API

| Permintaan | Fungsi |
|---|---|
| `POST /api/v1/projects/{id}/video?auto_clips_count=3&layout=gaming` | Unggah multipart dengan bidang `file`. Angka 0 atau tanpa parameter jumlah mempertahankan alur manual. |
| `POST /api/v1/projects/{id}/auto-clips` | Jalankan pada video yang sudah ada dengan JSON `{"count":3,"layout":"portrait"}`. Mengembalikan 202 dan ID pekerjaan pertama. |
| `render_plan` | Objek opsional pada setelan otomatis atau bidang JSON pada formulir unggah. Contoh `{"economy":true,"resolution":1080,"templates":[null,{"style":"pop"}]}`. Seluruh kelompok memakai [Full HD](VERTICAL_RENDER.md) dan klip kedua memakai gaya khusus. Bawaan resolusi adalah 720. Entri kosong (`null`) atau posisi yang tidak disertakan mengikuti `captions`. Jumlah entri tidak boleh melebihi jumlah klip yang diminta. |
| `GET /api/v1/queue` | Lihat tahap `transcribe`, `select` dan `render`. Render otomatis menyimpan ID seleksi pada `batch`, urutan awal pada `rank`, skor potensi pada `potential` dan jenis kamera pada `camera`. Periksa `quality`, `quality_rank` dan `best` setelah render. |
| `GET /api/v1/queue/{id}/video` | Unduh MP4 memakai ID render yang sudah selesai. |
| `GET /api/v1/queue/{id}/subtitles.srt` | Unduh SRT untuk render otomatis yang sama. |

Estimasi waktu antrean mencakup pekerjaan yang sudah dibuat. Biaya render baru muncul setelah jumlah dan durasi highlight diketahui.

## Verifikasi awal dari dialog pada 16 Desember 2026

Uji dari unggahan memakai 130 detik awal rekaman streamer RDR2 yang sama dengan [pengujian render](STREAMER_E2E.md). Model Whisper small CPU menghasilkan 33 segmen. Target tiga klip gaming menghasilkan dua kandidat berbeda. Transkripsi, seleksi dan dua render selesai dalam sekitar 251,7 detik pada satu pengujian dengan pemantauan setiap dua detik. Angka ini dapat berubah sesuai beban komputer.

| Peringkat | Rentang sumber (detik) | Skor | Durasi MP4 | Entri SRT |
|---|---|---:|---:|---:|
| 1 | 74,288–95,168 | 62/100 | 20,880 dtk | 9 |
| 2 | 35,392–72,608 | 53/100 | 37,216 dtk | 13 |

FFprobe memverifikasi H.264, AAC, 720 × 1280 dan 30 fps pada kedua hasil. Pemeriksaan gambar pada detik 4,5 di tiap hasil menunjukkan panel wajah, gameplay dan subtitle. Kamera asli yang menyatu dengan gameplay bisa muncul dua kali. Transkrip adaptif juga memuat dialog game. Data ini belum menguji respons penonton atau akurasi semua subtitle.

Di Chrome selebar 400 piksel, pengujian mencakup pemakaian ulang transkrip aktif dalam mode vertikal, rincian skor, pemuatan video, pengambilan SRT, pengunggahan dengan mode otomatis, serta antrean dua proyek dengan batas empat klip per video.

Untuk mengulang dari folder `backend`, siapkan Whisper small lokal, FFmpeg dan FFprobe. Gunakan sumber berizin dan folder keluaran baru. Skrip membuat database terpisah dan menyimpan hasil uji di perangkat. Gunakan video yang memiliki setidaknya satu percakapan utuh yang memenuhi kriteria.

```powershell
python -m unittest discover -s tests -p test_auto_clips.py
python storage/experiments/auto_clips_e2e.py storage/experiments/adaptive_validation/auto_demo "video-lokal.mp4" --seconds 130
```
