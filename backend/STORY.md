# Pemilihan klip berdasarkan alur cerita

## Meninjau hasil

1. Selesaikan transkripsi dan koreksi dialog jika perlu. **Cari highlight** langsung menampilkan kandidat ringan atau hasil analisis yang tersimpan.
2. Pilih **Analisis alur, audio dan video** untuk menjalankan seleksi di antrean. Simpan pilihan manual sebelum memulai. Rentang yang dicentang dan disimpan dipertahankan. Lepaskan centang dan simpan lagi jika ingin sistem mempertimbangkan batas baru untuk rentang tersebut.
3. Untuk menghasilkan MP4 sekaligus, gunakan **Buat klip otomatis**. Alur otomatis juga menilai cerita setelah transkripsi pada unggahan baru dan dapat mengganti pilihan sebelumnya.
4. Klik penanda **Pembukaan**, **Konflik**, **Klimaks** atau **Penutup** pada hasil. Waktu mengacu ke sumber. Pemutar mulai satu detik sebelumnya jika masih dalam batas klip. Label menandai perkiraan awal segmen, bukan waktu persis sebuah kata.
5. Periksa penutup secara manual jika ada peringatan. Klip dapat tetap muncul ketika penutup tidak ditemukan, misalnya saat rekaman berhenti di tengah pertanyaan.

## Cara kerja

Pemilih menggabungkan subtitle yang tumpang tindih, lalu membandingkan rentang utuh 20–60 detik yang memenuhi [syarat dialog dan sinyal multimodal](MULTIMODAL.md). Jeda lebih dari 4,5 detik dan penanda perpindahan topik yang eksplisit memisahkan bagian percakapan. Batas akhir selalu berimpit dengan akhir segmen.

Aturan lokal memeriksa setiap kandidat. Petunjuknya mencakup pengantar, hambatan, pertanyaan dan jawaban, kejutan, reaksi audio atau ekspresi, serta penyelesaian. Pemilih menurunkan prioritas cuplikan yang dimulai dari jawaban tanpa pertanyaannya atau diakhiri dengan kalimat menggantung. Ia memeriksa kemungkinan klimaks dan penutup pada 12 detik berikutnya. Kandidat yang dimulai lebih lambat bisa terpilih jika keseluruhan cerita melebihi satu menit.

Pemeringkatan memakai skor potensi ditambah penyesuaian konteks dan pemecah seri dari aturan seleksi. Keutuhan cerita dapat mengungguli skor viral yang lebih tinggi. Angka **Potensi viral** tetap pada skala 0–100. Penyesuaian konteks di API memakai skala terpisah. Penyaringan rentang bertumpuk atau teks berulang dilakukan setelah penilaian. Hasil maksimal lima klip.

## Bantuan Qwen lokal

Jika tersedia, model `qwen2.5:1.5b` membaca bagian transkrip di sekitar kandidat prioritas dan mengusulkan satu rangkaian nomor segmen. Setiap pekerjaan seleksi mengirim paling banyak satu permintaan ke `http://127.0.0.1:11434/api/generate`. Batas input 55 baris, maksimal 120 karakter dialog per baris dan anggaran sekitar 2.900 karakter. Pada rekaman panjang hanya sebagian dialog masuk ke model. Pemindai berbasis aturan tetap memeriksa seluruh kandidat.

- Pemrosesan menggunakan CPU dengan jumlah thread antrean, konteks 2.048 token, keluaran maksimal 200 token dan batas tunggu permintaan 120 detik. Pemrosesan bergantian dengan Whisper dan render.
- Pengiriman memakai koneksi lokal tanpa proksi atau pengalihan. Video, gambar, berkas audio dan metadata proyek tidak dikirim. Model harus sudah tersedia di Ollama. Aplikasi tidak memasang model secara otomatis.
- Pengaturan `CLIP_CONTEXT_AI=0` di `backend/.env` menonaktifkan permintaan otomatis setelah backend dimulai ulang. **Urutkan dengan AI lokal** tetap merupakan tindakan terpisah yang hanya mengurutkan daftar saat ini.
- Aplikasi memvalidasi tipe data, ID yang benar-benar dikirim, kronologi, batas percakapan, durasi dan akhir kalimat. Model tidak menghasilkan teks pengganti atau timestamp. Jika usulan salah, Ollama tidak tersedia atau permintaan gagal, aturan lokal tetap berjalan. Petunjuk konflik dan klimaks eksplisit dapat memperbaiki posisi di dalam usulan yang diterima.
- Sebuah usulan dapat kalah dari kandidat lain. **Qwen lokal** menandai klip yang mencakup rangkaian model. **Aturan lokal** menandai klip dengan penanda hasil analisis aturan. Keduanya memerlukan tinjauan manusia, terutama untuk obrolan campur bahasa, sarkasme dan suara gim.

## API dan kompatibilitas

`POST /api/v1/projects/{id}/highlights/analyze?revision=...` menjalankan seleksi manual. `POST /api/v1/projects/{id}/auto-clips` menjalankan alur otomatis. Baca `GET /api/v1/projects/{id}/highlights` setelah selesai. Klip hasil analisis dan pekerjaan render otomatis di `GET /api/v1/queue` membawa objek `story` dengan `method`, `adjustment`, `warning` dan `beats`. Setiap penanda menyimpan `role` dan `at` dalam detik dari awal sumber. Respons lama bisa tidak memiliki objek ini. Jalankan analisis ulang untuk memperbaruinya.

Ringkasan menggunakan penyimpanan analisis yang sudah ada. Membuka ulang panel, memutar video dan mengunduh subtitle tidak memanggil model lagi. Perubahan sumber atau transkrip membatalkan hasil lama.

## Verifikasi lokal 17 Desember 2026

Uji dialog Indonesia buatan tentang lomba sepeda menghasilkan rentang 0–36 detik. Dengan Qwen lokal aktif, sistem menandai pembukaan pada detik 0, konflik pada 12, klimaks pada 24 dan penutup pada 30. Pertanyaan tentang sarapan pada detik 36 masuk topik baru dan tidak ikut terpilih.

Uji antrean menggunakan kembali 33 segmen transkrip rekaman streamer 130 detik dari [uji multimodal](MULTIMODAL.md). Seleksi dan render tiga MP4 gaming selesai dalam 132,6 detik pada satu percobaan. Waktu ini tidak mencakup transkripsi. Qwen mengusulkan satu rentang. Pemeringkatan akhir memilih tiga klip dengan penanda aturan lokal.

| Klip | Rentang sumber (detik) | Durasi MP4 | Entri SRT |
|---|---|---:|---:|
| 1 | 45,056–72,608 | 27,57 dtk | 11 |
| 2 | 74,288–98,168 | 23,87 dtk | 11 |
| 3 | 21,392–42,056 | 20,67 dtk | 7 |

Pada versi sebelumnya klip yang memuat pertanyaan “apa?” berhenti pada detik 95,168. Klip kedua kini menyertakan dua baris sesudahnya hingga detik 98,168. Tidak ada penanda penutup yang cukup jelas pada ketiga klip ini. Hasil tersebut belum membuktikan tingkat keutuhan cerita pada kumpulan video yang lebih luas.

FFprobe memeriksa format 720 × 1280, H.264, AAC, 30 fps dan kesesuaian durasi. Di Chrome selebar 400 piksel, tombol Klimaks pada klip pertama memutar detik 8,008 pada hasil potong dan 53,064 pada sumber. Keduanya tepat satu detik sebelum segmen yang ditandai.

Jalankan dari direktori `backend` dengan lingkungan Python proyek aktif. Uji video memerlukan folder sumber hasil `auto_clips_e2e.py` dan folder keluaran baru.

```powershell
python -m unittest discover -s tests -p test_story.py
python -m unittest discover -s tests -p test_auto_clips.py
python storage/experiments/multimodal_e2e.py storage/experiments/adaptive_validation/source_demo storage/experiments/adaptive_validation/story_demo
```
