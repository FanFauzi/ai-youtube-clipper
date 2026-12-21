# Analisis multimodal lokal

## Penggunaan

**Buat klip otomatis** memindai rekaman setelah transkripsi dan mengantrekan render hasil terpilih. Di **Cari highlight**, tombol **Analisis alur, audio dan video** hanya menjalankan seleksi. Simpan pilihan manual terlebih dahulu agar rentangnya dipertahankan di awal daftar. Pemindaian otomatis baru dapat mengganti pilihan tersebut. [Penilaian alur cerita](STORY.md) kini ikut menentukan batas dan urutan akhir.

Buka **Potensi viral** dan klik waktu untuk memutar dari satu detik sebelum sinyal, paling awal dari batas klip. Waktu yang tertera selalu mengacu ke video asli, termasuk di kartu MP4. Gunakan skor untuk membandingkan kandidat pada rekaman yang sama dengan konfigurasi serupa. Tinjau alur cerita, suara dan subtitle sebelum publikasi.

## Model opsional

Dari direktori `backend` dengan lingkungan Python proyek aktif, jalankan sekali dengan koneksi internet.

```powershell
python -m pip install -r requirements.txt
python media_models.py
```

Tiga berkas ONNX berukuran total sekitar 21 MB disimpan di `models/moments`. Pemasang memeriksa SHA-256 dari revisi yang ditetapkan di `media_models.py`. Pemindaian tidak mengunduh berkas dan melewati model yang hilang atau gagal verifikasi. Intensitas suara dan perubahan adegan tetap dapat diperiksa tanpa model tambahan.

- [YAMNet ONNX dari AudioMagic](https://huggingface.co/audiomagic/yamnet-onnx) memakai [pemetaan kelas AudioSet](https://github.com/tensorflow/models/blob/master/research/audioset/yamnet/yamnet_class_map.csv). Periksa lisensi Apache 2.0 pada sumber model.
- [YuNet](https://huggingface.co/opencv/face_detection_yunet) mendeteksi wajah dan titik acuan. Model tersedia dengan lisensi MIT.
- [Model ekspresi wajah OpenCV](https://huggingface.co/opencv/facial_expression_recognition) memakai MobileFaceNet dan lisensi Apache 2.0. Lima titik acuan dipakai untuk [penyelarasan wajah](https://github.com/opencv/opencv_zoo/blob/main/models/facial_expression_recognition/facial_fer_model.py).

## Cara menentukan peringkat

Pemindai memakai batas thread antrean. FFmpeg mendekode audio mono 16 kHz per 24 detik dengan tambahan setengah detik untuk batas jendela. Gambar 448 × 256 diambil dua kali per detik dalam potongan 16 detik. Setiap jenis sinyal menyimpan puncak per detik selama pemindaian.

| Komponen | Poin maksimum | Pengukuran |
|---|---:|---|
| [Dialog](AUTO_CLIPS.md#arti-skor-potensi-viral) | 60 | Skor awal 0–100 dikalikan bobot dialog |
| Intensitas suara | 6 | Sedikitnya dua blok RMS 100 ms dalam setengah detik melampaui −38 dBFS dan median suara aktif lebih dari 6 dB |
| Indikasi tawa | 11 | Nilai tertinggi kelas 13–18 YAMNet minimal 0,20 |
| Indikasi teriakan | 9 | Nilai tertinggi kelas 6–11 minimal 0,20 |
| Perubahan adegan | 5 | Perubahan warna dan susunan gambar bertahan hingga sampel berikutnya |
| Perubahan ekspresi | 9 | Perubahan distribusi keluaran model minimal 0,35 antara dua sampel wajah pada posisi yang bertumpuk, satu kali per detik |

Untuk setiap kandidat, sistem mencari kelompok sinyal terkuat di sekitar satu kejadian dalam rentang ±1,25 detik. Hanya puncak tiap jenis di dalam batas klip yang menyumbang poin. Nilai kekuatan dikalikan bobot lalu dibulatkan. Bobot saluran yang tidak tersedia kembali ke dialog. Jika seluruh pemindaian tidak menemukan kejadian, seleksi memakai aturan dialog awal.

Tawa atau teriakan dengan kekuatan minimal 0,40, atau kombinasi perubahan ekspresi minimal 0,55 dan lonjakan suara minimal 0,60, membuka peluang bagi dialog pendek. Syaratnya tetap 20–60 detik, cakupan dialog minimal 25%, delapan kata, enam kata berbeda, rasio kata berbeda minimal 25% dan jeda maksimal 4,5 detik. Video tanpa transkrip yang bisa diberi subtitle tidak menghasilkan klip. Skor dihitung sebelum penyaringan rentang bertumpuk dan pengulangan. Maksimal lima kandidat disimpan.

Suara gim, musik, batuk dan dialog karakter bisa memicu deteksi. Wajah kecil, gerakan kepala, perpindahan kamera atau karakter gim dapat mengganggu pengukuran. Aplikasi mengukur perubahan keluaran model tanpa menentukan identitas atau menyimpulkan perasaan. Tidak ada klaim prediksi performa platform.

## API dan penyimpanan

- `GET /api/v1/projects/{id}/highlights` mengembalikan `revision`, `channels`, `method`, `selected` dan `clips`. Sebelum pemindaian, `channels` bernilai null.
- `POST /api/v1/projects/{id}/highlights/analyze?revision=...` mengembalikan 202 dan ID pekerjaan `select`. Pantau `GET /api/v1/queue`, lalu baca ulang daftar saat selesai. Revisi kedaluwarsa atau pekerjaan aktif pada proyek yang sama menghasilkan 409.
- `potential.factors` memuat poin akhir. Pada hasil multimodal, `potential.events` memuat jenis, label, waktu absolut dalam detik dan kontribusi poin. `text_score` serta `text_factors` menjelaskan nilai awal dialog.
- Tabel SQLite `moment_analysis` menyimpan revisi, saluran dan ringkasan kandidat. Teks diambil kembali dari transkrip aktif. Gambar wajah dan vektor model tidak disimpan. Perubahan video atau transkrip membuat hasil analisis lama tidak berlaku.

## Pengujian lokal 16 Desember 2026

Dengan 33 segmen Whisper small dari rekaman streamer 130 detik yang sama, pemeringkatan dialog memilih 74,288–95,168 dan 35,392–72,608 detik. Analisis multimodal memilih rentang berikut.

| Urutan | Rentang sumber | Skor | Waktu sinyal utama | Entri SRT |
|---|---|---:|---|---:|
| 1 | 50,804–95,168 dtk | 60 | Suara 92,55 dan ekspresi 94,25 | 16 |
| 2 | 27,672–50,804 dtk | 45 | Suara 30,75 dan ekspresi 32,25 | 9 |

Satu uji antrean memerlukan 87,4 detik untuk seleksi dan dua render gaming dengan transkrip yang sudah ada. FFprobe memeriksa ukuran 720 × 1280, 30 fps, H.264, AAC dan selisih durasi kurang dari 0,08 detik. Di Chrome pada lebar 400 piksel, tombol waktu membuka detik 91,55 pada sumber dan 40,746 pada klip pertama. Dua pilihan tetap tersimpan setelah analisis manual.

Pada video ini tawa dan teriakan tidak mencapai ambang. Untuk pemeriksaan terpisah, 10 berkas WAV pertama per kelas menurut nama dari [sampel publik Deeply](https://github.com/deeplyinc/Nonverbal-Vocalization-Dataset/tree/3be16dc74cbf40e0d6f8372d2657b41f8a2ba284/dataset) diproses di memori. Terdeteksi 6 dari 10 tawa dan 6 dari 10 teriakan. Satu dari 10 batuk terdeteksi sebagai teriakan. Sampel terbatas ini belum cukup untuk mengukur akurasi pada streamer Indonesia atau dampak terhadap jumlah penonton. Sampel berlisensi CC BY-NC-ND 4.0 tidak disertakan di proyek.

Untuk mengulang uji video, gunakan dua folder keluaran baru. Langkah terakhir memakai kembali transkrip langkah sebelumnya.

```powershell
python -m unittest discover -s tests
python storage/experiments/auto_clips_e2e.py storage/experiments/adaptive_validation/source_demo "video-lokal.mp4" --seconds 130
python storage/experiments/multimodal_e2e.py storage/experiments/adaptive_validation/source_demo storage/experiments/adaptive_validation/moments_demo
```

Uji integrasi ini memerlukan video dengan dialog yang memenuhi syarat serta sinyal audio atau visual yang terdeteksi.
