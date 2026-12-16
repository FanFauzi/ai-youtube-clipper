# Subtitle otomatis untuk highlight

**16 Desember 2026** · Subtitle menggunakan transkrip aktif, termasuk koreksi yang telah disimpan. Pemrosesan berlangsung di perangkat pengguna tanpa menjalankan ulang Whisper atau Ollama.

## Cara menggunakan

1. Buka [Cari highlight](HIGHLIGHTS.md) setelah transkripsi selesai. Centang satu atau beberapa cuplikan dan klik **Simpan pilihan**. Pilihan yang sudah tersimpan pada versi sebelumnya juga didukung.
2. Klik **Pratinjau**. Subtitle mengikuti waktu pemutar video asli, termasuk ketika dijeda atau digeser. Gunakan menu subtitle atau CC pada pemutar untuk menampilkan atau menyembunyikan **Percakapan asli**.
3. Klik **SRT** atau **VTT** di bawah cuplikan untuk mengunduh satu berkas UTF-8. Pasangkan berkas dengan video yang dipotong tepat pada rentang highlight. Contohnya, ucapan pada detik 47 di highlight detik 40–67 muncul pada detik 7 di berkas unduhan. Jeda di awal klip tetap dipertahankan jika kata pertama dimulai setelah awal klip.
4. Untuk membetulkan teks, gunakan [Pulihkan dialog](DIALOGUE_REVIEW.md) lalu pilih dan simpan ulang highlight. Jika transkrip atau video berubah, aplikasi menolak permintaan dari daftar versi lama. Berkas yang sudah diunduh perlu diunduh kembali.

Pratinjau menggunakan jalur subtitle WebVTT bawaan browser. Subtitle bisa dimatikan dan tidak mengubah berkas video asli. Untuk menghasilkan MP4 dengan teks permanen, aktifkan **Tanam subtitle di video** pada [pengaturan 9:16](VERTICAL_RENDER.md).

## Waktu dan keterbacaan

- Hasil **Fokus streamer** baru menyimpan waktu kata yang sudah dihitung Whisper. Setiap kata dipetakan kembali ke waktu video asli sesudah penyambungan potongan suara. Jeda antarkata minimal 500 ms memisahkan frasa.
- Transkrip bilingual, hasil lama dan koreksi manual umumnya hanya memiliki waktu segmen. Pembagian frasa memperkirakan waktu di dalam segmen sesuai panjang kata. Hal yang sama berlaku jika waktu kata tidak valid atau teksnya berbeda dari hasil koreksi. Kecepatan bicara yang berubah dan jeda di dalam segmen bisa membuat frasa muncul terlalu awal atau terlambat.
- Pemisahan frasa mempertimbangkan tanda baca dan panjang tampilan. Targetnya sekitar tiga detik dengan maksimal dua baris berisi 32 karakter per baris per frasa. Satu kata yang sangat panjang atau lambat tetap utuh. Beberapa ucapan bersamaan dapat memakai lebih banyak baris. Pada bagian yang bertumpuk, kedua teks muncul bersama hanya selama keduanya aktif.
- Waktu memakai milidetik. Teks di luar rentang cuplikan dibatasi pada tepi highlight. Jeda di antara segmen tetap kosong. Waktu subtitle mengikuti ketepatan transkrip dan belum dibandingkan dengan penandaan kata manusia.

## API lokal

`GET /api/v1/projects/{project_id}/highlights/{clip_id}/subtitles.{extension}` memerlukan parameter `revision` dari daftar highlight. Gunakan `srt` atau `vtt` sebagai ekstensi. Parameter bawaan `timeline=clip` menghasilkan berkas unduhan. Pemutar memakai `timeline=source` dengan `vtt`. Hanya cuplikan yang sudah disimpan dan cocok dengan versi sumber aktif yang dilayani. Server menghasilkan subtitle saat diminta tanpa menyimpan salinan baru ke disk.

## Pengujian

Dari folder `backend`, jalankan perintah berikut dengan FFprobe tersedia di PATH.

```powershell
& ./.venv312/Scripts/python.exe -m unittest discover -s tests
& ./.venv312/Scripts/python.exe storage/experiments/benchmark_subtitles.py
```

Skrip menguji tiga cuplikan simulasi. Jika tersedia, skrip juga membaca dua transkrip eksperimen dari rekaman game yang sama serta dua hasil Whisper lokal di `adaptive_validation`. Tidak ada media atau transkrip pribadi yang disertakan dalam repositori.

Pada uji lokal, FFprobe membaca waktu mulai dan durasi yang sesuai hingga milidetik untuk 54 entri di setiap format. Dalam pengujian terpisah, pemutaran ulang 53 kata dari dua sampel Whisper menghasilkan 11 frasa dengan batas sesuai waktu kata tersimpan. Uji Chrome pada lebar 400 piksel memeriksa delapan frasa pada cuplikan 27 detik, perpindahan waktu maju dan mundur, jeda, pembukaan ulang, serta isi kedua unduhan.
