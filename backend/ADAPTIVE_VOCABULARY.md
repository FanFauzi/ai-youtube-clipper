# Kamus adaptif

**16 Desember 2026.** Jika Whisper berulang kali salah mengeja nama, istilah gim, atau kata daerah, dengarkan cuplikan dan perbaiki ejaannya sekali. Aplikasi dapat mengingat kata yang Anda pilih dan mengirimkannya sebagai petunjuk ke Whisper lokal pada proses berikutnya. Bobot model tetap sama. Whisper bisa mengabaikan petunjuk atau menyisipkan kata pada konteks yang keliru.

## Menyimpan dan mengelola kata

1. Buka [Pulihkan dialog](DIALOGUE_REVIEW.md), pilih profil percakapan, buat pratinjau lalu putar audio. Misalnya, jika terdengar “batire” dan draf menulis “patirnya”, perbaiki teks dan periksa centang **batire**.
2. Pilih hingga enam kata. Jika ada teks pembanding dan paling banyak enam kata baru, kata baru otomatis dicentang untuk proyek ini. Jika draf serta teks lama kosong, atau ada lebih dari enam kata baru, pilih sendiri. Lepas centang pada informasi pribadi dan kata umum yang tidak perlu diingat.
3. Gunakan **Ingat di proyek ini**, **Lewati untuk koreksi ini**, atau **Pakai juga di proyek lain pada perangkat ini**. Untuk berbagi, centang kembali kata yang diizinkan. Semua proyek pada basis data lokal yang sama dan kamusnya aktif bisa menggunakan kata yang dibagikan.
4. Tekan **Tambahkan dialog** atau **Simpan koreksi**. Membuat atau membatalkan pratinjau tidak menambah kata. Perubahan kamus dan pengaktifan transkrip tersimpan dalam satu transaksi SQLite.
5. Setelah panel pemulihan ditutup, buka **Kamus adaptif** pada kartu proyek. Daftar menampilkan profil, jumlah bagian yang mendukung ejaan itu, dan status berbagi. **Lupakan** menghapus semua catatan kata untuk profil tersebut di proyek asal. Teks yang sudah disimpan tetap utuh. Jika proyek lain membagikan kata yang sama, kata itu masih dapat muncul dari sana.

Menonaktifkan kamus menghentikan penambahan kata, pemakaian petunjuk otomatis, dan berbagi dari proyek itu sampai diaktifkan kembali. Petunjuk manual tetap tersedia. Mengganti video mempertahankan kamus proyek. Menghapus proyek menghapus seluruh kontribusinya. Transkripsi penuh yang dijalankan ulang akan mengaktifkan hasil baru, tanpa menggabungkan koreksi lama ke dalamnya.

## Pemilihan petunjuk

- Aplikasi membandingkan hasil akhir dengan draf, atau dengan teks lama jika draf kosong. Perubahan kapitalisasi, tanda baca di tepi kata dan urutan kata saja tidak menambah istilah. Kandidat terdiri dari 3–24 karakter, termasuk minimal dua huruf. Filter melewati pola umum tautan, alamat surel dan angka murni. Tetap periksa kata yang dipilih.
- Tabel lokal `learned_terms` menyimpan ejaan, kunci pencocokan, profil, pilihan berbagi, proyek, waktu penyimpanan, versi video dan rentang waktu. Tabel ini tidak menyimpan salinan audio atau kalimat. Saat aplikasi dijalankan, SQLite menambahkan tabel dan kolom `projects.dictionary_enabled` secara otomatis. Kamus aktif secara bawaan dan dimulai kosong.
- Satu rentang pada versi video yang sama dihitung sekali untuk setiap kata. Jika koreksi berikutnya menghapus kata dari rentang itu, dukungan dari rentang tersebut dicabut, termasuk saat pembelajaran dilewati. Ejaan dengan lebih banyak bagian diprioritaskan, lalu yang lebih baru. Istilah proyek sendiri didahulukan dari istilah bersama.
- Pratinjau memakai profil terpilih saja (Indonesia informal, campuran Jawa atau campuran Sunda). Petunjuk manual mengisi kuota terlebih dahulu. Transkripsi penuh menggabungkan profil dan memberikan hingga enam kata ke dekode bahasa Indonesia. Dekode Inggris tetap berjalan tanpa petunjuk. Fokus streamer meneruskan kata ke dekode awal. Kamus sendiri tidak memicu pengulangan dekode atau penggantian teks otomatis.

## Uji eksploratif pada CPU

Tiga contoh dipilih manual dari audio lokal. Untuk tiap rekaman, skrip membuat draf awal, menyimulasikan satu koreksi kata dalam SQLite terpisah, kemudian menguji cuplikan yang waktunya berbeda dari rekaman yang sama. Kedua kondisi memakai Whisper small INT8, dua thread, profil dan audio yang sama. Satuan waktu pada tabel adalah detik dalam cuplikan lokal.

| Kata | Profil | Koreksi simulasi | Uji berikutnya | Tanpa kamus | Dengan kamus |
|---|---|---|---|---|---|
| referral | Jawa | 16,8–19,7 | 21,9–23,6 | Terlewat | Terlewat |
| sereh | Sunda | 5–8 | 17–20 | Terlewat | Dikenali |
| batire | Jawa | 9,2–11,1 | 20,8–23,6 | Terlewat | Dikenali |

Kata sasaran muncul persis pada 0 dari 3 cuplikan tanpa kamus dan 2 dari 3 dengan kamus. Kata lain masih bisa salah. Pengukuran ini hanya memeriksa kemunculan istilah sasaran. Sampel kecil dan dipilih setelah eksplorasi, sehingga belum cukup untuk menyimpulkan perubahan tingkat kesalahan kata (WER), risiko penyisipan kata, atau kecepatan CPU secara umum.

Untuk mengulang dari folder `backend`, siapkan model lokal serta berkas mono float32 16 kHz `natural_id3.npy`, `gap_sparse_4.npy` dan `gap_sparse_9.npy` sesuai [data uji dialog](DIALOGUE_REVIEW.md#reproduksi-pengujian). Audio dan basis data pengguna tidak disertakan dalam Git.

```powershell
Set-Location storage/experiments/adaptive_validation
& ../../../.venv312/Scripts/python.exe ../benchmark_adaptive_vocabulary.py
```
