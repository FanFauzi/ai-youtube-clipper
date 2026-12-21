# Panduan kerja Clipforge

## Mulai dari keadaan aktual

1. Baca [serah terima](PROJECT_PROGRESS.md) dan [roadmap](ROADMAP.md). Gunakan [README](README.md) dan laporan modul di `backend/` untuk detail. Catatan riwayat percakapan hanya bahan referensi. Ikuti permintaan pengguna yang sedang berlaku.
2. Jalankan `git status -sb`, `git branch --show-current` dan `git log -5 --oneline`. Pada serah terima 19 Desember 2026 cabang fitur terbaru adalah `feat/social-oauth-calendar-insights`. Jika telah ada perubahan setelah itu, periksa riwayat dan cabang tujuan sebelum bekerja. Jangan otomatis pindah ke `main`.
3. Periksa perubahan lokal sebelum menyunting. Pisahkan berkas tugas dari pekerjaan lain. Pertahankan perubahan pengguna dan hindari staging massal. Sebelum mengirim commit, tinjau `git diff --cached --stat` dan `git diff --cached --check`. Gunakan akses GitHub yang diizinkan untuk sesi tersebut.
4. Berkomunikasi dalam bahasa Indonesia. Sertakan langkah Git Bash di Windows saat menjelaskan perintah. Jelaskan dampak terhadap CPU, RAM, waktu tunggu dan kualitas klip bila relevan.

## Keputusan yang perlu dijaga

- Proyek mengutamakan pemrosesan lokal. Jalankan satu backend per basis data dari `backend/`. Server juga menjalankan antrean dan pengiriman terjadwal. Periksa pekerjaan aktif sebelum restart.
- Untuk perbaikan durasi, cocokkan `quick_clips.py`, `highlights.py`, `job_queue.py`, `vertical.py` dan `QuickMoments.jsx`. Mode `fixed` merupakan bawaan pencarian cepat. Pertahankan ID dan rentang milidetik dari pratinjau hingga hasil. Hormati bab, batas sumber dan rentang pilihan. Jangan memperpanjang dengan gambar diam atau mengulang audio. Mode `flexible` mengikuti dialog.
- Preferensi editorial pengguna adalah humor dengan konteks dan punchline. Jangan memindah ujaran, menambah dialog buatan, atau menganggap tanda tawa sebagai bukti retensi. Tampilkan kutipan agar pengguna bisa menilai sebelum render.
- Pertahankan jalur cepat berbasis takarir tanpa inferensi besar. Utamakan penggunaan ulang data lokal dan pemrosesan selektif. Jalur Whisper standar adaptif ID/EN, Fokus Streamer dan eksperimen terpisah memiliki tujuan berbeda.
- Untuk perubahan ASR, bandingkan dengan jalur aktif pada audio yang sama. Laporkan kesalahan kata dan penghilangan kata, waktu CPU dan waktu berlalu. Pisahkan acuan manual, takarir otomatis, rekaman campuran dan data independen. Tinjau bukti sebelum mengaktifkan fitur eksperimental secara umum.
- Jangan memasukkan isi `.env`, token, kunci, data akun, basis data, rekaman, SRT pribadi, riwayat percakapan atau hasil eksperimen lokal ke Git atau contoh uji. Gunakan data sintetis. Pengujian pengiriman memakai simulasi. Hindari tindakan publikasi nyata tanpa persetujuan pengguna untuk tujuan dan konten tersebut.

## Pengujian dari akar repositori

Git Bash pada instalasi Windows yang sudah disiapkan, dengan subshell agar setiap perintah kembali ke akar proyek.

```bash
(cd backend && source .venv312/Scripts/activate && DATABASE_URL=sqlite:// python -m unittest discover -s tests)
(cd frontend && npm run lint && npm run build)
git diff --check
```

Untuk pemeriksaan terarah, tambahkan `-p 'test_quick_clips.py'` atau pola lain setelah `-s tests`. Uji perubahan antarmuka pada desktop dan layar sempit. Untuk perubahan ekspor, periksa MP4 dan SRT nyata sesuai [prosedur verifikasi](PROJECT_PROGRESS.md#verifikasi). Uji simulasi saja belum mengukur performa atau kualitas isi.

Perbarui panduan modul terkait bila perilaku berubah. Masukkan keputusan, hasil yang dapat direproduksi, dan kendala yang masih terbuka ke dokumen serah terima atau roadmap saat mencapai milestone berikutnya.
