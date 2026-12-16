# Jeda dan lanjutkan transkripsi

Fitur ini berlaku untuk **Adaptif · hemat CPU** dan **Selalu cek ID + EN** pada backend lokal dengan satu worker. Aplikasi menerima video hingga 2 jam dan 500 MB. Fokus streamer masih memproses audio secara terpisah dalam satu proses. Jalur Fokus streamer dan pratinjau dialog dapat membutuhkan RAM lebih besar pada sumber panjang.

## Cara menggunakan

1. Klik **Transkripsikan**. Kartu proyek menampilkan persentase dan jumlah rentang ucapan yang selesai. Selama transkripsi berjalan, halaman memperbarui status setiap 2,5 detik.
2. Klik **Jeda** dan tunggu hingga tombol **Lanjutkan** muncul. Rentang yang sedang didekode diselesaikan terlebih dahulu. Menutup tab saja membiarkan backend bekerja.
3. Jika backend mati, hidupkan kembali seperti petunjuk di README. Pilih **Lanjutkan** untuk memakai mode bahasa yang tersimpan. Setelah aplikasi terhenti mendadak, satu rentang yang belum tersimpan mungkin perlu didekode ulang.
4. Pilih **Mulai ulang** untuk membuang progres dan memakai pengaturan baru. Mengganti video, memilih transkripsi baru termasuk Fokus streamer, menyimpan koreksi dialog atau menghapus proyek juga menghapus checkpoint.

Progres dihitung dari posisi audio yang selesai diproses terhadap durasi video. Angka bisa meloncat saat terdapat jeda panjang dan dibatasi hingga 99% selama pemrosesan. Transkrip final diterbitkan saat proses berhasil. Perkiraan waktu tersisa tidak dihitung karena biaya pemrosesan setiap rentang berbeda.

## Penyimpanan dan pemulihan

- Saat startup, backend membuat tabel tambahan `transcription_jobs` dan `transcription_parts` di database proyek. Gunakan satu proses server per database. Pekerjaan yang masih menunggu di [antrean](JOB_QUEUE.md) tetap terjadwal. Transkripsi standar yang terputus saat berjalan dapat dilanjutkan secara manual.
- Setiap rentang menyimpan hanya segmen baru beserta posisi dan statistik kumulatif dalam satu transaksi. Rentang dengan keluaran kosong turut dihitung agar dapat dilewati. Isi checkpoint bersifat lokal dan memuat teks percakapan. Daftar proyek hanya mengirim ringkasan progres.
- Pada sumber hingga 10 menit, pembacaan audio dan deteksi aktivitas suara (VAD) tetap seperti pada [jalur adaptif](ADAPTIVE_LANGUAGE.md). Untuk sumber lebih panjang, FFmpeg membaca audio mono 16 kHz per 5 menit dengan tambahan konteks hingga 25 detik. Jika ucapan melintasi batas 5 menit, jendela berikutnya dimulai setelah ucapan itu selesai.
- Saat dilanjutkan, model dimuat ulang. Pembacaan audio dan VAD dijalankan ulang pada jendela aktif, lalu Whisper melewati rentang yang sudah tersimpan. Aplikasi memeriksa identitas proyek, nama, ukuran, waktu modifikasi dan durasi video, konfigurasi model, mode bahasa serta petunjuk kamus. Hash sampel audio dan batas VAD diperiksa untuk jendela yang sedang dipulihkan. Perubahan yang tidak cocok memerlukan **Mulai ulang**.
- Hasil akhir ditulis ke berkas sementara dan dipindahkan ke `transcript.json`. Data checkpoint dihapus ketika proyek selesai. Bila proses gagal di tengah jalan, checkpoint tetap tersedia. Video yang selesai dipindai tanpa menghasilkan ucapan perlu ditinjau atau ditranskripsikan ulang.

## API proyek

Semua rute di bawah menggunakan awalan `/api/v1/projects/{id}`.

| Permintaan | Hasil |
|---|---|
| `POST /transcribe?language_mode=adaptive` | Memulai pekerjaan baru. Gunakan `dual` untuk dua bahasa. |
| `GET` pada URL proyek | Saat ada checkpoint, `transcription_progress` berisi `percent`, `completed`, `mode` dan `pause_requested`. |
| `POST /transcribe/pause` | Mengembalikan 202 saat permintaan jeda diterima. Tunggu status `transcription_paused`. |
| `POST /transcribe?resume=true` | Melanjutkan proyek yang dijeda atau gagal dengan checkpoint yang cocok. Konflik status atau pengaturan mengembalikan 409. |
| `GET /transcript` | Membaca hasil yang sudah diterbitkan. Proyek berstatus `transcribed` setelah selesai dan `transcription_progress` kembali `null`. |

## Verifikasi pada 16 Desember 2026

- Pada [rekaman streamer 60 detik](STREAMER_E2E.md), proses uji dihentikan setelah empat dari sebelas rentang, pada posisi 27%. Proses Python baru memulihkan status jeda dan mendekode tujuh rentang tersisa. Seluruh JSON sama dengan hasil tanpa jeda, termasuk 18 segmen, waktu dan statistik bahasa. Highlight tetap pada detik 21,392–52,304.
- Di Chrome dengan lebar 400 piksel, video uji 630 detik menggunakan dua cuplikan audio streamer berdurasi sembilan detik pada detik 297 dan 605. Pengujian memakai tombol Jeda dan Lanjutkan pada posisi 47%. Enam rentang terdeteksi, tiga pada masing-masing cuplikan. Durasi hasil tetap 630 detik walaupun trek audio berakhir pada detik 614. Pengujian ini memeriksa navigasi waktu dan pemulihan. Video penuh dua jam belum diuji.
- Dari folder `backend`, jalankan `python -m unittest discover -s tests -p test_transcription_checkpoint.py` untuk memeriksa jeda, restart, kegagalan, perubahan pengaturan, penggantian video, penghapusan proyek, keluaran kosong dan batas jendela tanpa mengunduh model.
