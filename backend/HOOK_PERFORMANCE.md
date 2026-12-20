# Performa hook

**20 Desember 2026** · Pembanding opsional untuk **Cari momen cepat** dan **Cari highlight**. Pengguna memutuskan apakah akan meninjau urutan berbasis performa. Urutan awal, durasi, ID kandidat dan pilihan render tetap tersedia.

## Alur penggunaan

1. Buat postingan dari hasil render Clipforge dengan takarir. Setelah kiriman publik mendapat setidaknya 100 tayangan dan berumur satu hari, buka **Media sosial → Statistik → Perbarui statistik**. Gunakan akun asal. Lakukan pengukuran pada umur serupa di beberapa video, misalnya hari kedua atau ketiga. Perbandingan kandidat sendiri tidak menghubungi platform.
2. Jika tersedia, buka **Isi retensi** di baris kiriman. Masukkan rata-rata persentase video yang ditonton sesuai waktu pengukuran dari dasbor platform. Angka 64,5 berarti rata-rata 64,5% durasi ditonton. Persentase penonton yang menonton sampai selesai merupakan metrik berbeda. Biarkan kosong bila data tidak tersedia. Nol adalah pengukuran yang sah. Nilai persentase di atas 100 karena pemutaran ulang dibatasi menjadi 100 dalam skor. Pilih umur kiriman untuk memperbaiki atau menghapus angka historis.
3. Di hasil pencarian klip lain, buka **Performa hook**, pilih platform lalu **Bandingkan & urutkan**. Periksa rincian di bawah kandidat untuk melihat skor awal, skor usulan dan kontribusi setiap sinyal. **Urutan awal** mengembalikan daftar. Setelah memperbarui statistik, klik pembanding lagi untuk memuat hasil terbaru.
4. Centang sendiri kandidat yang ingin digunakan. Pembanding tidak mengubah pilihan awal, pengaturan per klip, urutan antrean atau publikasi. Klip otomatis tetap memakai peringkat editorial. Preferensi pribadi yang aktif saat pencarian cepat tetap didahulukan.

## Data yang memenuhi syarat

Di **Statistik**, pilih platform lalu buka **Uji skor hook**. Laporan menampilkan jumlah sumber berbeda untuk setiap sinyal serta waktu paling awal untuk memeriksa ulang kiriman yang belum diukur setelah 24 jam. Jika waktu itu sudah lewat, perbarui statistik. Waktu ini membantu menentukan kapan mengukur ulang. Kelayakan tetap bergantung pada tayangan, ketersediaan metrik dan keragaman sumber. Beberapa klip dari satu episode tetap dihitung sebagai satu sumber.

- Gunakan kiriman dari hasil render dengan SRT yang cocok. Saat mengantrekan kiriman, aplikasi memilih versi ekspor yang dipakai, termasuk versi perbaikan yang diterima. Sinkronisasi bisa melengkapi catatan lama apabila MP4 lokal masih cocok dengan tanda ukuran dan waktu modifikasi serta SRT masih tersedia. Berkas MP4 lepas tidak mempunyai kaitan ini.
- Profil versi 2 menyimpan penanda sumber dan pengaturan render, ID interval aktual, varian, durasi, jenis pembuka dan skor editorial bila tersedia. Teks dialog tidak disalin ke profil. Klasifikasi mengambil maksimal 12 kata dari kalimat pertama pada takarir yang menyentuh lima detik awal. Titik di antara angka dipertahankan. Urutan pola adalah pertanyaan, perubahan arah, reaksi, angka, tips, lalu pernyataan. Penanda suara pendek dalam kurung siku diabaikan. Ujaran yang tersisa harus memiliki setidaknya dua kata. Tanpa tanda baca atau waktu per kata, pergantian penutur masih bisa terlewat. Jalankan **Perbarui statistik** untuk menghitung ulang profil lama dari ekspor yang masih cocok. Profil versi lama tidak ikut pemeringkatan selama belum diperbarui.
- Hanya akun yang sedang terhubung untuk platform pilihan yang menjadi pembanding. Kiriman privat, tidak terdaftar, belum selesai, tertolak, TikTok tanpa tepat satu ID video publik, tayangan kurang dari 100, serta kiriman dari sumber kandidat dikeluarkan. Identitas sumber menggunakan URL yang dinormalisasi untuk YouTube atau ID proyek bila tidak ada URL. Mengunggah ulang berkas lokal pada proyek lain dapat terhitung sebagai sumber terpisah.
- Umur adalah selisih waktu sinkronisasi dengan waktu kirim. Penundaan pemrosesan atau publikasi di platform dapat menggeser umur sebenarnya. Kelompok umur dimulai pada 1, 2, 4, 8, 16 dan 32 hari, masing-masing berakhir sebelum dua kali batas bawahnya. Sinkronisasi berikutnya memperbarui rasio pada kelompok yang sama. Retensi manual tetap menyimpan waktu pengukurannya. Kegagalan sinkronisasi tidak menghapus pengukuran terakhir.
- Maksimal enam catatan per tujuan. Menghapus catatan postingan lokal juga menghapus datanya dari pembanding berikutnya. Perubahan disimpan di JSON yang sudah ada tanpa migrasi tabel.

## Cara menghitung skor

Untuk setiap kandidat, ambil klip dengan selisih durasi maksimal lima detik. Dalam tiap kelompok umur, gunakan pengukuran terbaru per sumber dan interval. Rata-ratakan rasio klip satu sumber per kelompok pembuka, lalu bandingkan median antar sumber untuk jenis pembuka yang sama dan jenis lainnya. Setiap sinyal memerlukan setidaknya tiga sumber di setiap kelompok. Satu sumber boleh menyumbang beberapa jenis pembuka. Pilih kelompok umur dengan dukungan terkecil antarkelompok yang paling besar, dengan prioritas umur lebih muda jika seri.

| Sinyal | Poin maksimum absolut | Selisih untuk bobot penuh sebelum pengurangan sampel |
|---|---:|---:|
| Suka per tayangan | 2 | 2 poin persentase |
| Komentar per tayangan | 1 | 0,5 poin persentase |
| Dibagikan per tayangan | 1 | 0,5 poin persentase |
| Rata-rata persentase ditonton | 4 | 20 poin persentase |

Bagi selisih median dengan skala pada tabel, batasi hasil pada −1 sampai 1, lalu kalikan dengan bobot dan faktor `n / (n + 3)`. Nilai `n` adalah jumlah sumber dari kelompok yang lebih kecil. Sinyal kosong tidak menambah atau mengurangi poin. Bobotnya tidak dialihkan. Batasi skor usulan pada 0–100. Maksimum perubahan adalah delapan poin. Angka dan bobot merupakan keputusan awal yang perlu diuji pada riwayat nyata.

Dua kandidat hanya bisa bertukar posisi bila keduanya punya bukti, serta kandidat yang naik memiliki skor usulan dan penyesuaian lebih tinggi. Perpindahan maksimal tiga posisi dari urutan aktif. Saat seri, tanpa bukti atau ketika akun terputus, urutan dasar dipertahankan. Data historis juga dipengaruhi isi episode, distribusi, jadwal dan kemasan video. Skor tidak membuktikan hubungan sebab akibat atau menjamin kenaikan penonton.

## Uji skor hook

Di **Media sosial → Statistik**, pilih satu platform lalu klik **Uji skor hook**. Permintaan lokal `GET /api/v1/social/validation?platform=facebook` memakai semua tanggal akun aktif tanpa sinkronisasi jaringan. Satu kiriman dapat sekaligus terlalu muda dan kekurangan tayangan. Jumlah klip yang memenuhi syarat menghitung interval unik dengan setidaknya satu pengukuran interaksi atau retensi yang sah. Pengukuran lama tetap berguna walau kiriman kini lebih tua.

Untuk tiap pasangan klip berbeda jenis pembuka dari satu sumber, durasi berselisih maksimal lima detik, kelompok usia sama dan skor editorial tercatat, sistem membandingkan dua prediksi. Pertama, klip mana yang unggul menurut skor editorial. Kedua, klip mana yang unggul setelah penyesuaian. Seluruh video uji dikeluarkan dari riwayat pembanding. Hanya statistik video lain yang diukur sebelum kiriman pertama dalam pasangan yang boleh digunakan. Retensi manual untuk pelatihan juga harus sudah dicatat sebelum itu. Perubahan data lama bisa mengurangi riwayat yang dapat diuji karena hanya satu pengukuran disimpan per kelompok usia.

Kedua klip harus memiliki bukti pembanding. Setiap metrik dinilai terpisah dengan mengabaikan nilai kosong dan hasil publikasi seri. Prediksi benar bernilai satu, salah nol dan seri setengah. Persentase adalah jumlah poin dibagi jumlah pasangan. Penghitungan dibatasi pada sepuluh klip per sumber per kelompok usia dan maksimal 60 pasangan berbeda, dari kelompok usia terbesar dahulu. Beberapa pasangan dari satu video saling berkaitan. Laporan menguji kesesuaian skor historis pada klip yang terbit. Urutan akhir di layar juga mempertimbangkan batas perpindahan, topik dan preferensi pengguna. Dampak kausal terhadap penonton memerlukan pengujian tersendiri.

## Pemeriksaan teknis

- `POST /api/v1/social/performance` menerima `platform` dan `ticket` pencarian cepat atau pasangan `project_id` dan `revision`. Kandidat dibaca dari cache tiket atau proyek lokal. Respons hanya berisi perbandingan agregat. Tidak ada permintaan jaringan ke platform, pengunduhan video atau transkripsi ulang.
- `PUT /api/v1/social/posts/{post_id}/retention` menerima `revision`, `platform`, `age` berupa teks batas bawah umur dan `percent` numerik 0–1000 atau `null` untuk menghapus. Gunakan header lokal `X-Clipforge: social`. Perubahan bersamaan ditolak jika revisi berbeda.
- Untuk validasi nyata, pisahkan episode uji dari riwayat, catat kedua urutan sebelum publikasi, bandingkan hasil pada umur dan akun yang sama, lalu tinjau kandidat yang berubah posisi. Hindari menilai kandidat yang belum dipublikasikan sebagai berkinerja nol.
