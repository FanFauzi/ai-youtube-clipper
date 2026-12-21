# Antrean pekerjaan lokal

## Penggunaan

Untuk [impor tautan](VIDEO_LINKS.md), pilih **Impor video** atau **Impor dan buat klip**. Gunakan **Keluarkan** saat masih menunggu atau **Batalkan impor** selama pengunduhan. Estimasi waktu untuk pekerjaan di belakang impor akan dihitung setelah impor selesai.

Jalankan satu proses Uvicorn per database dengan perintah di README. Perbarui dependensi dengan `python -m pip install -r requirements.txt` di lingkungan backend. Antrean menggunakan tabel SQLite `work_items` dan `queue_limits` yang dibuat saat backend dimulai.

- Setelah mengunggah minimal dua video ke proyek berbeda, klik **Antrekan … video baru · Adaptif**. Tombol ini memproses proyek berstatus `video_uploaded` sesuai urutan yang tampil. Dengan opsi [Klip otomatis](AUTO_CLIPS.md), tombol mengantrekan pemrosesan hingga render. Tahap seleksi menambahkan satu pekerjaan per klip layak setelah transkripsi selesai.
- Untuk render, simpan pilihan highlight dan klik **Antrekan render MP4** di editor 9:16. Tiap permintaan memakai pengaturan yang dipilih saat itu. Anda bisa menambahkan beberapa cuplikan. Render identik yang masih aktif akan ditolak.
- Antrean menjalankan satu pekerjaan pada satu waktu, sesuai urutan masuk. Pekerjaan berikutnya dapat berjalan setelah pekerjaan aktif selesai, dijeda atau gagal. Menutup tab tidak menghentikan backend. Daftar diperbarui setiap 2,5 detik selama ada pekerjaan aktif.
- **Keluarkan** membatalkan render atau Fokus streamer yang masih menunggu. Transkripsi standar yang dikeluarkan masuk status jeda agar checkpoint tetap bisa dipakai. Setelah transkripsi standar berjalan, gunakan **Jeda** dan **Lanjutkan** di tab **Transkrip**. Render dan Fokus streamer yang sudah berjalan perlu menunggu hingga selesai.
- **Riwayat dan hasil MP4** menampilkan sepuluh pekerjaan terakhir serta render lama yang selesai, gagal atau dibatalkan. Klik **Buka hasil** untuk membuka tab **Hasil** dengan klip yang sesuai ditandai. Dari sana Anda dapat memeriksa kualitas, mengunduh MP4 atau SRT dan menyiapkan unggahan. Pilih **Periksa klip** jika render gagal. Unduh hasil yang ingin disimpan sebelum mengganti video atau menghapus proyek. Ekspor lokal memakai ruang disk sampai video diganti atau proyek dihapus. Perubahan video dan transkrip dibatasi selama proyek memiliki pekerjaan aktif.
- Pilih **Ulangi klip** pada render yang gagal. Aplikasi memeriksa kembali revisi dan pilihan lalu menggunakan ID, posisi antrean dan template semula. Render ini bisa mendahului pekerjaan yang masuk lebih baru. Hasil dan draf lain tetap utuh.

## CPU dan RAM

Buka **Pengaturan CPU dan RAM**. Perubahan tersimpan untuk pekerjaan berikutnya dan bertahan setelah restart.

Pada Klip otomatis dan Cari momen cepat, **Hemat CPU dan RAM saat render** aktif secara bawaan di antarmuka. Setiap tahap render memakai satu thread sehingga waktu proses bisa lebih lama. Impor, transkripsi dan seleksi mengikuti pengaturan umum. API tanpa `render_plan.economy=true` tetap menggunakan jumlah thread umum. Saat merender kelompok, aplikasi hanya mempertahankan segmen transkrip yang menyentuh klip atau perluasan batasnya. Antrean memeriksa RAM kembali sebelum memulai klip berikutnya.

| Pengaturan | Bawaan | Pengaruh |
|---|---|---|
| Thread CPU per tahap | 2 | Pilih 1–4 untuk Whisper, PyTorch pada Fokus streamer, OpenCV dan tahap FFmpeg. Beberapa tahap FFmpeg dapat memakai thread secara bersamaan. |
| RAM tersedia sebelum mulai | 768 MiB | Masukkan 256–16.384 MiB. Pekerjaan menunggu jika RAM tersedia di sistem di bawah nilai ini. Pemeriksaan diulang setiap lima detik atau saat ada perubahan antrean. |

RAM backend adalah jumlah estimasi memori residen proses API dan proses anak. Halaman memori bersama bisa terhitung lebih dari sekali. Pengaturan ini mengendalikan paralelisme dan waktu mulai. Penggunaan CPU dalam persen serta puncak RAM tetap bergantung pada media, model dan perangkat.

Jika RAM tersedia turun di bawah 256 MiB pada pemeriksaan checkpoint, transkripsi standar dijeda otomatis. Setelah mengosongkan RAM, pilih **Lanjutkan**. Untuk input panjang, [pembacaan audio bertahap](TRANSCRIPTION_RESUME.md) membatasi jumlah sampel di memori. Render antrean menulis langsung ke disk dan melayani unduhan dari berkas. Render dan Fokus streamer tidak mendukung jeda otomatis di tengah proses.

## Estimasi selesai

Perkiraan mencakup sisa pekerjaan aktif dan semua pekerjaan di depan item tersebut. Awalnya, dengan dua thread, perkiraan memakai 2 detik proses per detik media untuk adaptif, 4 untuk dua bahasa, 5 untuk Fokus streamer, 1 untuk render 720p dan 2,25 untuk 1080p. Angka awal menyesuaikan jumlah thread dan berfungsi sebagai perkiraan kasar. Riwayat render dipisah berdasarkan resolusi dan opsi ukuran berkas. Pekerjaan lama tanpa pilihan resolusi memakai 720p.

Setelah ada riwayat, antrean memakai rasio total waktu proses terhadap durasi media dari maksimal lima pekerjaan berhasil yang sejenis dengan jumlah thread sama, di antara 50 pekerjaan terakhir. Sampel harus berdurasi setidaknya lima detik setelah memperhitungkan checkpoint. Untuk transkripsi aktif, setelah tambahan progres lima poin persentase, laju aktual diberi bobot 70% dan acuan sebelumnya 30%. Jika estimasi terlewati atau pekerjaan menunggu RAM, waktu selesai dapat belum tersedia. Kepadatan dialog, durasi hening dan proses lain di komputer dapat memengaruhi perkiraan.

## Pemulihan dan API

Sesudah backend dimulai ulang, pekerjaan yang menunggu tetap dalam antrean. Transkripsi standar yang terputus saat berjalan memakai checkpoint dan menunggu **Lanjutkan**. Render yang terputus diulang dari awal setelah validasi ulang pilihan dan revisi. Fokus streamer yang terputus harus dimulai ulang.

| Permintaan | Fungsi |
|---|---|
| `GET /api/v1/queue` | Pekerjaan aktif, riwayat, estimasi detik hingga selesai, thread dan memori |
| `PUT /api/v1/queue/limits` | Menyimpan `threads` dan `reserve_mb` |
| `DELETE /api/v1/queue/{id}` | Mengeluarkan pekerjaan yang masih menunggu |
| `POST /api/v1/queue/{id}/retry` | Mengantrekan ulang satu render gagal dan mengembalikan 202. Permintaan ganda saat menunggu, berjalan atau selesai ditolak. |
| `GET /api/v1/queue/{id}/video` | Mengunduh MP4 yang sudah selesai |
| `POST /api/v1/projects/{id}/transcribe` | Menambahkan transkripsi ke antrean dan mengembalikan 202 |
| `POST /api/v1/projects/{id}/highlights/{clip}/vertical/queue?revision=…` | Mengantrekan render dengan JSON pengaturan editor dan mengembalikan ID pekerjaan |

Rute sinkron lama `vertical/render` tetap dapat dipakai ketika antrean kosong dan RAM cukup. Pratinjau tetap sinkron. Jika backend sedang sibuk, coba perbarui pratinjau setelah pekerjaan aktif selesai.

## Pengujian 16 Desember 2026

Pengujian terisolasi memakai dua potongan tujuh detik untuk transkripsi adaptif dan satu highlight tersimpan dari rekaman streamer untuk render potret manual. Simulasi RAM tersedia 100 MiB menahan ketiga pekerjaan. Setelah restart backend dengan RAM tersedia yang sebenarnya, kedua transkripsi dan render selesai berurutan. Waktu mulai serta waktu selesai di database diperiksa untuk memastikan tidak ada pekerjaan yang tumpang tindih.

| Pengukuran | Estimasi awal hingga seluruh antrean selesai | Transkripsi pertama selesai | Transkripsi kedua selesai | MP4 selesai |
|---|---:|---:|---:|---:|
| Uji pertama | 59 dtk | 24,2 dtk | 44,6 dtk | 55,2 dtk |
| Uji ulang | 59 dtk | 27,8 dtk | 48,2 dtk | 59,7 dtk |

Waktu dihitung sejak pemantauan setelah restart dengan interval sekitar 0,6 detik. Estimasi pertama untuk transkripsi pertama hanya 14 detik. Kedekatan hasil total pada dua uji ini belum menunjukkan ketepatan pada video lain. FFprobe memverifikasi video H.264 720 × 1280 berdurasi 30,90 detik dan audio AAC 30,912 detik. Uji Chrome selebar 400 piksel mencakup penambahan dua video, pengeluaran satu pekerjaan, perubahan pengaturan, pemuatan hasil render dan tautan unduhan di riwayat.

Untuk mengulang dari direktori `backend`, gunakan folder hasil tahap `--prepare` pada [uji streamer](STREAMER_E2E.md) dengan highlight yang valid dan sedikitnya 13 detik audio berisi ucapan di awal. Siapkan model Whisper small lokal. Pengujian memakai salinan media dan database sementara.

```powershell
python -m unittest discover -s tests -p test_job_queue.py
python storage/experiments/queue_e2e.py "lokasi/folder-persiapan"
```
