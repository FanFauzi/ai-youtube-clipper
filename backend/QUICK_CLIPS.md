# Cari momen cepat dari YouTube

Mode ini memadukan daftar kandidat dan pemilihan banyak klip dari [demo Nalarka](https://www.youtube.com/watch?v=Xu7Y6bV_ZOM&t=169s) dengan [rentang dan SRT](https://www.youtube.com/watch?v=Y7J3vRb-NRU&t=809s), [pencarian momen](https://www.youtube.com/watch?v=Y7J3vRb-NRU&t=993s) dan [pilihan tampilan](https://www.youtube.com/watch?v=Y7J3vRb-NRU&t=1131s) dari Maliki Saputra.

## Model lokal untuk klip 60–120 detik

Pilih **Durasi klip → Hook dan konteks · 60–120 detik (uji coba)**. Pencarian cepat menggunakan takarir Indonesia dari YouTube atau SRT. Tinjau pembuka dan penutup pada video asli sebelum render. Skor ini belum memprediksi retensi. Mode Tepat, Fleksibel dan Humor tetap terpisah.

Latih dari akar repositori di Git Bash pada Windows. Model yang dihasilkan hanya berisi bobot, nama fitur dan jumlah contoh. Pelatihan ulang mengganti model lokal. Pratinjau baru akan memakai bobot baru tanpa mengunduh ulang takarir yang masih tersedia di memori.

```bash
(cd backend && source .venv312/Scripts/activate && python train_editorial.py "$HOME/Downloads/dataset-klip.jsonl" "$HOME/Downloads/review-klip.csv")
```

- CSV dan JSONL dicocokkan lewat ID, identitas video, pasangan, waktu dan skor. Setiap pasangan memerlukan dua alternatif berdurasi 60–120 detik. Skor hook, nilai dan konteks masing-masing 0–2. Label usulan positif memerlukan tiga skor 2. Label manusia 0 atau 1 menggantikan usulan setelah verifikasi waktu. Jangan gabungkan alternatif dari dua video menjadi satu pasangan.
- `train_editorial.py` melatih regresi logistik berpasangan dengan regularisasi L2. Fitur diambil dari `input.transkrip_asr` saja. Judul, waktu, urutan, bukti editorial dan ID tidak menjadi fitur. Dengan satu video, pengujian menyisihkan satu pasangan bergantian. Dengan beberapa video, seluruh pasangan dari satu video disisihkan sekaligus. Angka keluaran tiap metode berurutan menang, seri, kalah. Pembanding adalah skor dialog lama pada teks yang sama dengan durasi dan cakupan yang disamakan.
- `editorial_rank.py` memakai enam kata awal selama pelatihan. Saat mencari, gunakan takarir yang mulai dalam tiga detik, perkirakan porsi teks yang beririsan dan nilai kalimat pertama. Takarir panjang atau pengenalan ucapan yang salah mengurangi presisi. Sistem belum menilai ekspresi wajah atau memverifikasi isi ucapan.
- Kandidat harus tetap dalam satu bab dan rentang pilihan. Pembuka perlu pemantik dan istilah spesifik. Cari tanda reaksi atau penjelasan, akhir kalimat dan indikasi kembali ke topik atau simpulan. Periksa hingga empat penutup per pembuka. Bobot maksimum pembuka 30, nilai 25, konteks 20 dan model 25 poin. Pencarian membatasi hasil ke 30 rentang terpisah. Kata kunci dapat mengubah urutan. Jika tidak ada hasil, perluas rentang atau gunakan mode lain.
- Penyesuaian waktu manual dan usulan jeda menjaga durasi 60–120 detik. Saat batas berubah, skor kembali ke skor dialog umum. Klip panjang meningkatkan waktu encoding dan ukuran berkas. Untuk jalur Reels aplikasi saat ini pilih maksimal 90 detik.
- Simpan berkas masukan dan `backend/models/editorial-pairs.json` di komputer lokal. Git tidak menyertakan bobot yang dilatih maupun data pribadi. Setelah memasang kode baru, mulai ulang backend bila masih memakai versi lama dan antrean sudah kosong.

## Uji pembuka tanpa skor

Di **Cari momen cepat**, pilih fokus yang ingin dipakai untuk render dan buka **Opsi pencarian**, centang **Uji Umum dan Humor tanpa melihat skor**. Tekan **Cari momen**. Jika memilih Otomatis, aplikasi menentukan fokus utama dari kata kunci. Uji ini membantu memilih klip humor dengan konteks dan punchline.

1. Aplikasi mencari dua kali secara berurutan dengan tautan, SRT, rentang, durasi, kata kunci dan opsi penyempurnaan yang sama. Hanya fokus yang berubah. Pencarian kedua memakai takarir dalam cache. Bila sumber pembanding tidak cocok atau belum tersimpan, aplikasi tetap menampilkan hasil utama dan membatalkan perbandingan.
2. Setiap fokus menyumbang maksimal lima kandidat sebelum penilaian pribadi, audio atau statistik. Urutan diacak. Rentang milidetik yang identik cukup dinilai sekali dan hasilnya berlaku bagi kedua fokus. Rentang yang hanya beririsan dinilai terpisah.
3. Baca dialog dan cek video dari tautan waktu atau salinan lokal. Jawab empat pertanyaan tentang pembuka lima detik, konteks, punchline dan penutup. Klip layak jika semua jawaban “Ya”. Gunakan **Kembali** untuk meninjau jawaban atau **Lewati uji** untuk membuka kandidat utama tanpa laporan.
4. **Lihat perbandingan** menampilkan hasil per kriteria dengan jumlah kandidat aktual sebagai penyebut. Tanda “—” berarti tidak ada kandidat. Pilih **Simpan di Uji pembuka** untuk uji independen atau **Unduh hasil JSON** sebelum mengubah pencarian. Laporan memuat setelan waktu, urutan awal, skor, rentang, penanda usulan kontras dan jawaban. Tautan, transkrip dan kata kunci tidak disertakan. Hasil belum tersimpan sampai Anda memilih salah satu tindakan tersebut.
5. Periksa kembali rentang yang layak dalam daftar utama dan centang pilihan render. Hasil uji tidak mengubah pilihan, peringkat atau penilaian pribadi. Jika ingin merender dari fokus pembanding, cari ulang dengan fokus tersebut. Tiket pratinjau berlaku 15 menit. Jika kedaluwarsa, simpan laporan lalu ulangi pencarian.

Gunakan episode yang berbeda dari data pengembangan. Pisahkan laporan durasi Tepat dan Fleksibel. Catat secara terpisah bila beberapa rentang mengulang topik yang sama. Jumlah klip layak mengukur penilaian editorial pribadi. Dampak terhadap penonton memerlukan [data publikasi](HOOK_PERFORMANCE.md).

## Validasi pembuka lintas episode

Pilih episode sebelum melihat hasil. Gunakan episode baru dari beberapa pembicara, masing-masing dengan tautan asli. Singkirkan materi yang pernah dipakai untuk menyetel aturan atau diunggah ulang. Gunakan setelan pencarian yang sama untuk tiap episode, termasuk kata kunci yang sebanding. Simpan juga catatan percobaan tanpa kandidat di kedua fokus karena percobaan tersebut tidak menghasilkan laporan.

1. Di **Cari momen cepat**, buka **Opsi pencarian**, centang **Uji Umum dan Humor tanpa melihat skor** lalu **Uji independen** sebelum mencari. Selesaikan penilaian dan pilih **Simpan di Uji pembuka** untuk setiap episode. Laporan uji biasa tetap terpisah.
2. Di menu **Uji pembuka**, buka **Validasi pembuka lintas episode**. Buka **Arsip peramban**. Secara bawaan semua laporan lokal yang valid dicentang. Hapus centang untuk mengecualikan laporan dari perhitungan ini. Anda juga bisa memilih hingga 50 berkas JSON sekaligus dengan ukuran maksimal 64 KB per berkas. Untuk laporan versi awal tanpa kode episode, isi ID YouTube 11 karakter dan konfirmasikan bahwa penilaiannya independen. Abaikan berkas yang tidak diketahui asalnya.
3. Klik **Hitung hasil validasi**. Periksa berkas tidak valid dan konflik. Pilih **Unduh rekap JSON** untuk menyimpan ringkasan lokal. **Lepas berkas impor** mengeluarkan berkas dari panel dan mempertahankan arsip. Membaca laporan tidak memerlukan jaringan, pemrosesan video atau Whisper.
4. Periksa jumlah episode dengan kandidat per fokus, proporsi klip layak, dan perbandingan di episode yang memiliki kedua fokus. Ulangi dengan episode terpisah setelah perubahan algoritma. Jangan memasukkan kembali episode yang sudah dipakai untuk menyetel algoritma sebagai uji independen berikutnya.

**Arsip peramban.** Hanya hasil uji independen yang Anda simpan di Clipforge yang masuk arsip. Gunakan peramban dan alamat aplikasi yang sama. Arsip menampung maksimal 50 laporan, masing-masing dengan tanggal simpan dan kode singkat episode. Jika ada hasil berbeda untuk sumber dan kelompok setelan yang sama, aplikasi mempertahankan hasil pertama. Gunakan **Unduh JSON** untuk cadangan dan **Hapus** untuk membuang satu hasil lokal. Menghapus laporan tidak menghapus penilaian latihan. Data dapat hilang saat penyimpanan situs dibersihkan. Jika peramban menolak penyimpanan, gunakan unduhan dan impor JSON.

**Tiga teratas.** Setiap episode yang punya kandidat dihitung satu kali per fokus. Jika ada klip layak pada posisi 1–3, episode dihitung berhasil, termasuk bila daftar hanya memuat satu atau dua klip. Jika klip layak pertama baru muncul pada posisi 4–5, urutan berpeluang diperbaiki. Jika tak satu pun layak, mengurutkan ulang lima kandidat tersebut tidak akan menghasilkan klip layak. Buka **Bandingkan dengan urutan pribadi** untuk melihat jumlah episode yang memiliki klip layak di tiga teratas sebelum dan sesudah pengurutan pada kelompok uji yang sama.

**Cara membaca angka.** Klip layak memenuhi keempat kriteria. Jumlah klip layak dan tersedia dijumlahkan per fokus. Perbandingan berpasangan memakai selisih proporsi layak Humor dikurangi Umum di setiap episode dengan kedua fokus, kemudian merata-ratakannya dengan bobot sama per episode. Jika hanya satu fokus memiliki kandidat, episode tetap masuk hitungan cakupan. Rentang yang sama pada kedua fokus dihitung sekali dalam jumlah rentang unik dan masuk ke kedua daftar dengan jawaban yang sama.

**Urutan tepat** mengukur urutan awal sebelum pengaruh audio, preferensi pribadi dan statistik. Dalam tiap daftar, pasangkan setiap klip layak dengan setiap klip yang gagal. Hitung bagian pasangan yang menempatkan klip layak lebih tinggi. Rata-ratakan antar-episode yang punya kedua jenis klip. Daftar dengan semua klip layak atau semua gagal tidak memberi informasi tentang urutan. Ukuran ini hanya menilai lima teratas yang sudah dipilih, bukan semua kandidat yang terlewat.

**Batas validasi.** Mode Tepat dan Fleksibel, target durasi dan opsi batas dialog dipisahkan. Dalam satu kelompok, laporan identik per sumber dihitung sekali. Dua hasil berbeda dari satu sumber mengeluarkan sumber itu dari kelompok. Kode episode memakai SHA-256 dari ID video dengan awalan tetap di peramban pada localhost atau HTTPS. Kode ini bisa dicocokkan jika ID sudah diketahui. Kode tidak membuktikan kebaruan materi, mengenali unggahan ulang, atau mengidentifikasi penilai. Rekap tidak memuat kode, nama berkas, tautan atau transkrip. Penilaian ini bersifat deskriptif dan tidak mengaktifkan perubahan peringkat otomatis.

## Urutan pribadi dari pilihan klip

1. **Latihan**. Di Cari momen cepat, pilih Umum atau Humor dan gunakan pencarian biasa. Pada satu episode, beri sedikitnya satu nilai **Cocok** dan satu **Kurang cocok** pada klip yang cirinya berbeda. Periksa **Latihan episode ini** untuk melihat jumlah kedua jenis nilai dan apakah cirinya dapat dibedakan. Ulangi pada beberapa episode. Penilaian positif dan negatif harus berasal dari fokus, mode durasi, target detik dan opsi batas dialog yang sama. Centang render, klip tanpa nilai dan jawaban uji tanpa skor tidak menjadi label latihan.
2. **Perbandingan**. Gunakan peramban dan alamat Clipforge yang sama. Cari video lain dengan setelan yang sama, tanpa opsi Dahulukan klip yang saya nilai cocok. Buka **Urutan pribadi → Coba urutan pribadi**. Perhatikan ciri yang sering muncul dalam pilihan Anda dan posisi awal tiap klip. **Pulihkan urutan awal** membatalkan perubahan. Peringkat pribadi tidak ditumpuk dengan urutan dari performa atau audio. Perubahan batas waktu membatalkan perbandingan. Mode Hook dan konteks 60–120 detik tetap memakai model terpisah.
3. **Evaluasi**. Sisihkan episode yang belum dipakai untuk latihan atau penyetelan. Selesaikan uji independen sebelum melihat skor. Pilih laporan dari arsip atau berkas JSON di Uji pembuka. Klik **Hitung hasil validasi → Bandingkan dengan urutan pribadi**. Saat menghitung, aplikasi mengabaikan nilai latihan dari semua ID episode uji yang dikonfirmasi, termasuk sumber yang berkonflik dan kelompok durasi berbeda. Pertahankan data latihan yang sama selama membandingkan eksperimen. Mengganti nilai lokal dapat mengubah hasil hitung ulang.

**Perhitungan**. Untuk setiap episode, kurangi rata-rata ciri klip Kurang cocok dari rata-rata ciri klip Cocok. Ini setara dengan merata-ratakan selisih setiap pasangan. Setiap episode yang memberi sinyal punya bobot sama. Ciri diperoleh sebelum jawaban pengguna diketahui, mencakup pertanyaan, angka, emosi, kontras, pengantar menggantung, panjang pembuka, akhir kalimat, takarir terpotong, jarak reaksi dari akhir dan peralihan topik. Ini perkiraan dari takarir. Jika tidak ada perbedaan, urutan tetap. Jika ada, normalkan bobot dengan jumlah nilai absolutnya. Prioritas per klip adalah tiga kali hasil kali titik bobot dan ciri dikurangi posisi awal. Saat seri, urutan awal menang. Hanya lima posisi pertama yang dapat bertukar. Skor dasar, ID, waktu, templat dan pilihan render tidak berubah.

**Membaca hasil**. Semua laporan dapat menunjukkan jumlah jawaban positif per kriteria. Laporan versi 2 menyertakan ciri biner setiap kandidat tanpa dialog. Perbandingan pribadi memakai daftar dengan setidaknya dua kandidat, pada episode yang sama untuk kedua urutan. Periksa pembuka menarik dan kelayakan 4/4 di posisi pertama serta proporsi pasangan yang terurut tepat. Jika satu kelompok tak punya profil atau laporan yang memadai, belum ada hasil pembanding. Data ini tidak mengukur kandidat di luar lima besar atau dampak pada retensi.

**Penyimpanan**. Maksimal 100 nilai lokal. **Hapus semua penilaian** juga menghapus ciri latihan. Laporan yang diimpor dibaca di memori dan tidak menjadi data latihan. Bila penyimpanan peramban ditolak, nilai sementara dapat hilang ketika berganti halaman.

## Meninjau batas dan menyelaraskan subtitle

1. Jalankan **Cari momen**. Jika ada sumber lokal lengkap, pilih **Bandingkan audio 5 teratas** untuk memeriksa potongan pendek satu per satu. Aplikasi memeriksa volume di batas klip, detik pertama dan sekitar reaksi yang dikenali pada teks. Kenaikan volume juga bisa berasal dari musik atau suara game. Dengarkan pembuka dan penutup sebelum memutuskan.
2. Pembanding hanya bisa menukar kandidat bersebelahan yang sama-sama terukur, dengan selisih skor editorial hingga tiga poin. Skor asli dan pilihan pengguna tetap tersedia. Gunakan **Pulihkan urutan sebelum audio** untuk kembali.
3. Buka **Atur waktu klip dan subtitle**. Geser batas hingga lima detik dari posisi awal, sesuai batas bab, pencarian, pengantar dan akhir lelucon yang terdeteksi. Mode Tepat menggeser kedua ujung sekaligus. Mode Fleksibel mengizinkan perubahan panjang antara 5 dan 60 detik.
4. **Cari jeda audio** menawarkan pergeseran hingga 600 ms berdasarkan energi suara di kedua ujung. Saran ini membutuhkan salinan lokal lengkap. Hasilnya bisa tetap di tempat semula. Suara yang lebih pelan belum tentu berarti kalimat sudah selesai.
5. Geser subtitle hingga dua detik ke depan atau belakang. Nilai positif menunda teks. Klik **Terapkan waktu** sebelum meninjau ulang. Pratinjau lokal memakai WebVTT pada waktu sumber. Ekspor menghitung waktu relatif terhadap klip dan membatasi takarir pada durasinya. MP4 dan SRT memakai pergeseran yang sama.

API menggunakan tiket pratinjau dan ID rentang dalam milidetik. `POST /api/v1/moments/local/{project_id}/audio` memerlukan `ticket` dan `clip_id`. `POST /api/v1/moments/timing` juga menerima `start_ms`, `end_ms` dan `subtitle_ms`. Gunakan tiket dan ID hasil suntingan saat mengirim pilihan. Ulangi pencarian jika tiket kedaluwarsa.

## Impor rentang pilihan

Untuk video YouTube publik yang boleh diproses, nonaktifkan penggunaan salinan lokal dan pilih **Coba unduh rentang klip terpilih saja**. Fitur uji coba ini menggabungkan rentang dengan jarak maksimal lima detik, lalu menyalin paket video dari bingkai kunci sebelumnya bersama audio tanpa pengodean ulang. ID klip tetap mengikuti waktu sumber. Pembacaan memakai blok 1 MiB dengan cache empat blok per trek.

Jika perkiraan cakupan termasuk cadangan lima detik tiap bagian melebihi 60% atau sumber tidak mendukung akses rentang yang tepat, aplikasi menggunakan jalur unduhan penuh. Percobaan yang gagal dapat menambah waktu dan lalu lintas data. Pilih salinan lokal lengkap jika sudah ada.

Proyek parsial menyimpan bagian yang dipilih untuk pratinjau dan render ulang. Transkripsi, analisis seluruh video, pencarian klip otomatis dan penggunaan ulang sebagai sumber lengkap memerlukan video penuh. Untuk meninjau kandidat lain, buat pencarian baru.

## Memilih alur

| Kondisi | Pilihan |
|---|---|
| Ingin memeriksa isi video dulu | Tempel tautan YouTube publik dan pilih **Cari momen cepat**. Tidak ada proyek atau MP4 yang dibuat saat mencari. |
| Punya transkrip sendiri | Sertakan SRT UTF-8 hingga 1 MB untuk tautan itu. Waktu harus dihitung dari awal video. Pencarian SRT tidak menghubungi YouTube. |
| Video sudah pernah diimpor | Jika tersedia, gunakan **salinan lokal** agar aplikasi menyalin video ke proyek baru. Periksa apakah video sumber masih sama. Nonaktifkan bila ingin unduhan baru. |
| Bandwidth terbatas | Pilih **Hemat data** untuk membatasi sisi pendek sumber hingga 480 piksel. Wajah dan teks kecil bisa kurang tajam saat dipotong. |
| Takarir hilang, tidak tepat, atau momen mengandalkan suara dan ekspresi | Gunakan **Impor biasa · Whisper**, kemudian transkripsikan atau aktifkan **Klip otomatis** untuk pemindaian multimodal. |

## Contoh

1. Tempel tautan Maliki dan pilih target 15 detik. Isi **Mulai** dengan `18:10`, **Sampai** dengan `20:10`, dan kata kunci `subtitle`.
2. Klik **Cari momen**. Buka kutipan, periksa alasan dan skor, lalu gunakan tautan waktu untuk meninjau sumber. Ubah pilihan klip sebelum impor. Jumlah teratas hanya mengatur pilihan awal.
3. Untuk rekaman layar gunakan **Layar utuh**. Gunakan **Podcast dua sisi** untuk dua pembicara yang terlihat bersamaan di sisi kiri dan kanan satu gambar lebar. Pemotongan dua sisi memakai posisi tetap. **Vertikal** mengikuti wajah atau gerakan dan **Gaming** menyediakan panel kamera terpisah.
4. Pilih [template subtitle](SUBTITLES.md#template-subtitle-dinamis) **Podcast**, **Gaming**, **Edukasi** atau muat template tersimpan. Buka **Atur template per klip** untuk menyesuaikan gaya dan garis progres pada pilihan tertentu. Selama pencarian yang sama, pengaturan khusus mengikuti rentang klip walaupun nomor urut berubah. Saat dikirim ke API, entri `render_plan.templates` mengikuti urutan `ids` dengan `null` untuk gaya bersama. SRT unduhan tetap berupa teks biasa.
5. Pilih **Resolusi MP4** 720 × 1280 atau 1080 × 1920. **Unduhan** mengatur batas sumber terpisah pada 480p, 720p atau 1080p. Penggunaan salinan lokal mempertahankan resolusi sumber yang tersedia. Klik **Impor & render**. Aplikasi memeriksa durasi sumber dan membuat pekerjaan terpisah untuk setiap pilihan. MP4, SRT dan laporan kualitas tersedia per klip. Gunakan **Siapkan unggahan** untuk mengubah judul, sampul dan deskripsi. Publikasi membutuhkan tindakan terpisah.

## Memilih durasi

Pilih **Durasi klip → Tepat 60 detik** untuk mendapatkan satu menit per video. Periksa tulisan **× 60 dtk** di tombol impor. Tersedia juga 15 dan 30 detik. Pilihan **Fleksibel** mengikuti dialog. Pendek, sedang, dan panjang memakai acuan pencarian 15, 30, dan 60 detik. Lelucon singkat bisa berakhir dalam beberapa detik meskipun memilih **Fleksibel · panjang**.

Setelah mengubah durasi, klik **Cari momen** lagi. Pencarian menggunakan video asli dalam rentang dan bab yang sama. Jika waktunya kurang, perluas rentang atau pilih target lebih pendek. Klip lama tetap memakai rentang tersimpan. Untuk membuat versi baru, gunakan kembali tautan dan SRT yang sama jika sebelumnya memakai SRT. Pilih salinan lokal jika tersedia untuk menghindari unduhan ulang.

Pada fokus Humor, mode tepat mempertahankan awal lelucon dan menambahkan bagian sesudahnya. Di dekat akhir bab, aplikasi dapat mengambil konteks sebelumnya agar lelucon tetap utuh. Batas potongan bisa jatuh di tengah kalimat. Kutipan menampilkan blok takarir yang bersinggungan dengan klip, sedangkan waktu subtitle ekspor dibatasi pada rentang klip.

Untuk API pratinjau, kirim `seconds` dan `duration_mode` bernilai `fixed` (bawaan) atau `flexible`. Saat impor, kirim `quick.fixed_seconds` sesuai kandidat atau `null` untuk fleksibel. Klien lama yang menghilangkan kolom ini mengikuti tiket pratinjau. Aplikasi mencocokkan ID, awal dan akhir pada presisi milidetik. Sebelum menyelesaikan render tetap, aplikasi membaca indeks MP4 untuk memeriksa durasi gambar dan jumlah bingkai pada 30 fps. Hasil satu menit harus berisi 1.800 bingkai. Jika durasi tidak sesuai, pekerjaan gagal dengan pesan pemeriksaan sumber.

## Uji kontras dialog dan durasi tepat

Perbandingan 20 Desember 2026 memakai kode `5bfd863` dan `e3680ca`, [empat sumber uji sebelumnya](VALIDATION_2026_12_20.md), Humor tanpa kata kunci dan penyempurnaan aktif. Takarir tetap sama pada kedua versi. Satu pemanasan dan lima pengukuran bergantian per versi memakai `process_time` dan `perf_counter` pada fungsi `quick_clips.candidates`. Waktu median dalam milidetik tidak mencakup jaringan atau render.

| Tepat 60 detik | Kandidat lama → baru | CPU lama → baru | Waktu berlalu lama → baru |
|---|---:|---:|---:|
| Podcast A mulai 17:50 | 6 → 7 | 109 → 94 | 101 → 102 |
| Gameplay B | 4 → 5 | 78 → 62 | 75 → 74 |
| Ngobrol Sama Pelawak | 0 → 2 usulan | 125 → 203 | 131 → 207 |
| Obrolan Orang Pendiam | 0 → 2 usulan | 62 → 78 | 112 → 108 |

Pada lima teratas A dan B, tersedia 9 klip lama dan 10 klip baru. Median sisa waktu setelah reaksi turun dari 47,52 menjadi 34,10 detik. Akhir klip dalam jarak 250 ms dari awal atau akhir kelompok takarir naik dari 4/9 menjadi 8/10. Secara ketat, akhir di dalam takarir masih terjadi pada 8/9 klip lama dan 9/10 klip baru. Empat usulan dari dua sumber lainnya juga berakhir di dalam takarir. Periksa penutup sebelum render. Kedekatan batas belum membuktikan kata utuh atau peningkatan kelucuan.

Saat penyempurnaan dimatikan, seluruh hasil sama dengan pembanding pada empat sumber untuk Tepat dan Fleksibel 60 detik. Uji tambahan pada takarir otomatis [Ngobrol Seperti di Podcast Podcast](https://www.youtube.com/watch?v=xBh3PGjJ-jI) dan [Obrolan Receh Podcast Seminggu](https://www.youtube.com/watch?v=2wxY2AJo66U) menghasilkan 4 dan 5 usulan melalui opsi kontras. Semua rentang tetap berdurasi 60.000 ms. Penilaian editorial independen masih diperlukan.

Sebanyak 368 tes backend dan 28 tes frontend lulus bersama ESLint dan build. Chrome pada lebar 1.366 dan 390 piksel memakai API simulasi untuk memeriksa penjelasan, pilihan manual dan pengiriman ID. Uji FFmpeg terpisah memakai video dan SRT sintetis. Pengantar mulai pada 2,300 detik. Rentang terpilih 2,000–62,000 menghasilkan MP4 720 × 1280 dengan 1.800 bingkai, audio dan video masing-masing 60 detik. SRT relatif mulai pada 0,300 dan berakhir pada 60,000 detik tanpa membawa pergantian topik berikutnya.

## Mencari humor dengan konteks

Pilih **Humor · konteks dan punchline** untuk mencari lelucon. Pilihan **Otomatis dari kata kunci** mengaktifkannya saat mendeteksi kata seperti `lucu`, `komedi` atau `ngakak`. **Umum** mempertahankan pencarian sebelumnya.

- Untuk humor tentang subjek tertentu, pilih **Humor** dan isi subjeknya saja, misalnya `kantor`. Setidaknya satu kata kunci harus cocok. Jika kata `lucu` juga disertakan, kata lain hanya menambah skor.
- Pencarian menelusuri dialog sebelum tanda tawa atau perubahan arah cerita. Pembuka pendek yang memberikan konteks, pertanyaan dan kata yang muncul kembali mendapat nilai tambahan. Tanpa tanda tawa, diperlukan pertanyaan diikuti perubahan arah yang jelas. Lelucon tanpa petunjuk tertulis bisa terlewat.
- Bila durasi fleksibel dipilih, target menjadi batas maksimum dan durasi minimum 5 detik. Klip bisa selesai lebih awal agar percakapan selanjutnya tidak ikut terpotong. Pencarian menampilkan hingga 30 kandidat dan memilih maksimal 10 untuk render. Hasil bisa lebih sedikit jika momen yang memenuhi syarat terbatas.
- Periksa kutipan pembuka dan bagian akhir di kartu, lalu dengarkan sumber melalui tautan waktu. Waktu reaksi mengikuti awal kelompok takarir. Penanda tawa dapat berasal dari penonton atau latar. Aplikasi tidak menambahkan ucapan, memindahkan punchline atau menjalankan model tambahan.
- API menerima `hook` bernilai `auto`, `humor`, atau `general` pada permintaan pratinjau. Antarmuka memilih `auto`. Klien lama yang tidak mengirim nilai tetap memakai `general`. Perubahan fokus dapat memakai kembali takarir yang tersimpan di cache.

## Meninjau lima kandidat teratas

Centang **Utamakan batas dialog dan variasi topik** untuk menguji pemeringkatan alternatif. Parameter API `refine_hooks` bernilai `false` secara bawaan. Coba kedua urutan pada sumber dan pengaturan yang sama. Peringkat dapat berbeda dari skor teks karena mempertimbangkan kata kunci, batas potongan dan variasi.

### Ketika takarir tidak menandai tawa

Pada fokus Humor, jika pencarian utama kosong dan opsi di atas dicentang, Clipforge menawarkan **Kontras dialog · perlu ditinjau**. Aplikasi mencari ekspektasi atau pengulangan subjek yang disusul perubahan arah seperti “ternyata” atau “padahal”. Jawaban dapat mencakup hingga dua kelompok takarir berikutnya jika kalimat terpisah. Pencarian mematuhi batas waktu, bab, jeda percakapan dan filter subjek.

Penjelasan serius juga bisa memiliki pola ini. Usulan tersebut memiliki `hook.inferred=true` dan `hook.laughter=false`. Usulan tidak dicampur dengan hasil utama dan tidak dicentang otomatis meski pengguna memilih beberapa klip teratas. Baca kutipan lalu centang sendiri kandidat yang punya konteks dan punchline. Jika hasil tetap kosong, pertimbangkan fokus **Umum** atau SRT dengan penanda reaksi yang sudah diperiksa.

### Mempertahankan satu menit

Jika takarir otomatis YouTube memuat waktu kata yang berurutan dan valid, mode Humor dengan **Tepat 60 detik** dan **Utamakan batas dialog dan variasi topik** juga memeriksa batas kalimat di dalam satu takarir. Waktu mulai kata setelah titik, tanda tanya atau tanda seru menjadi batas baru. Aplikasi memeriksa waktunya sesudah membatasi takarir yang bertumpang tindih. Blok tanpa waktu tepercaya tetap utuh. SRT dan takarir manual tetap mengikuti waktu blok.

Pencarian pengantar dan reaksi tetap memakai blok asli. Pemilihan rentang mengutamakan akhir kalimat yang sudah selesai, kemudian batas terdekat dalam jarak 250 ms. Kutipan, pergeseran waktu, SRT dan render memakai versi takarir yang sesuai dengan tiket pilihan. Batas kalimat merupakan petunjuk dari teks. Periksa audio bila kata terakhir terdengar terpotong.

Pada **Tepat 60 detik** dengan penyempurnaan aktif, aplikasi memeriksa hingga 50 kelompok takarir sebelum pengantar. Pembuka yang lebih jauh memerlukan kaitan kata dengan percakapan dan batas kalimat atau pertanyaan. Pencarian berhenti ketika berpindah topik secara eksplisit atau jeda melebihi 1,2 detik. Jika ada ruang kosong sebelum pembuka, waktu dapat dimajukan hingga 450 ms untuk mengakhiri klip di batas takarir. Seluruh pergeseran mempertahankan pengantar, reaksi dan durasi 60.000 ms dalam bab dan rentang pilihan.

Kartu menunjukkan sisa waktu bila klip berlanjut setidaknya 20 detik setelah reaksi atau kontras yang terdeteksi. Dengarkan bagian akhir untuk memastikan topiknya masih sesuai. Saran ini memakai takarir dan tidak memerlukan unduhan video, Whisper atau analisis audio. Gunakan **Fleksibel** bila penutup alami lebih penting daripada panjang satu menit.

Pada mode umum yang disempurnakan, pertanyaan dalam kalimat berikutnya tidak memberi bonus pembuka. Tanda baca setelah akhir klip tidak mendapat poin penutup. Durasi tetap mendapat penalti jika berakhir di tengah takarir. Pada mode humor, pencarian menilai pembuka di dekat reaksi dan mempertahankan konteks serta punchline. Takarir yang panjang atau rapat masih dapat terpotong pada durasi tetap.

Satu pencarian memakai ulang token tiap kelompok takarir. Pencarian identik dalam cache mengembalikan tiket baru tanpa menghitung ulang peringkat (`ranked_cached`). Perubahan topik, rentang, mode, durasi atau penyempurnaan menghitung ulang daftar dari takarir yang sama. Perubahan isi SRT atau video memisahkan cache. Penghematan ini berlaku untuk tahap pencarian sebelum impor dan render.

- Pada Humor dengan durasi tepat, aplikasi membandingkan awal pengantar dengan hingga enam awal takarir sebelumnya dalam lima detik. Pengantar dan reaksi harus utuh di bab dan rentang yang sama. Posisi di dekat akhir bab bisa memerlukan pengantar lebih panjang. Pergantian topik eksplisit setelah reaksi, akhir menggantung dan potongan di tengah takarir mengurangi prioritas. Mode fleksibel mempertahankan waktu lelucon.
- Pada Umum, aplikasi menilai ujaran pembuka. Mode tepat juga mengurangi prioritas akhir yang memotong takarir. Kedua fokus menyaring interval bertumpuk dan frasa yang sangat mirip. Lima posisi pertama mengutamakan variasi bila sedikitnya tiga kata penting berulang dan nilai kandidat berdekatan. Kata kunci pencarian dikecualikan dari perbandingan topik.
- Kartu menampilkan hingga 240 karakter dari takarir yang menyentuh lima detik pertama dan hingga 240 karakter terakhir dari takarir yang selesai dalam lima detik terakhir. Takarir yang melewati batas akhir tetap tersedia di kutipan lengkap. Periksa waktu pengantar, reaksi dan peringatan akhir. **Putar pembuka** dan **Putar penutup** memakai satu pemutar lokal saat diklik jika tersedia salinan impor yang cocok. API video lokal memeriksa proyek, ID video, nama, lokasi dan ukuran berkas serta mendukung permintaan rentang byte. Tanpa salinan lokal, tautan penutup membuka YouTube sekitar lima detik sebelum akhir dan video dapat terus berjalan.
- Pada durasi tetap dengan penyempurnaan, penalti potongan bertambah hingga jarak 540 ms dari tepi terdekat kelompok takarir. Pada fokus umum, bila kurang dari seperempat kelompok terakhir masuk klip dan ada kelompok sebelumnya, isinya tidak dipakai untuk kecocokan kata kunci dan skor dialog. Ini perkiraan dari waktu takarir, tanpa pelacakan audio per kata. Pilihan tidak menggeser ID yang sudah ditinjau.
- **Cocok** dan **Kurang cocok** mencatat hingga 100 penilaian terakhir di peramban. Untuk rentang asli dalam pencarian biasa, peramban menyimpan ID video, batas milidetik, pilihan atau alasan, kelompok pencarian dan sepuluh ciri biner klip. Nilai lama tanpa ciri tetap berlaku untuk rentang yang sama. Klik kembali pilihan aktif untuk membatalkannya atau pilih **Hapus semua penilaian**. Bila penyimpanan diblokir, perubahan hanya bertahan sementara.
- **Dahulukan klip yang saya nilai cocok** mengurutkan hasil pada pencarian berikutnya untuk video dan rentang klip yang persis sama. Klip cocok muncul pertama, disusul yang belum dinilai lalu yang kurang cocok. Pilihan otomatis mengikuti urutan tersebut. Penilaian tidak dikirim ke server, tidak mengubah skor dan belum digunakan untuk mempelajari preferensi lintas video.

## Batasan dan perilaku

- Rentang membatasi pencarian. Unduhan baru tetap mencakup satu video lengkap untuk menjaga ketepatan waktu, pratinjau dan render ulang. Batas impor 2 jam dan 500 MB tetap berlaku.
- Sumber takarir diprioritaskan menurut ketersediaan bahasa Indonesia, Inggris dan trek asli lain. Periksa kesesuaian takarir dengan bahasa audio. SRT tidak menyediakan bab dan tidak mengonfirmasi kecocokan isi.
- Catatan dalam tanda kurung dengan waktu mulai dan akhir yang sama dilewati. Dialog dan keterangan berdurasi positif tetap dibaca. Bila SRT hanya mencakup sebagian video, pencarian berhenti pada akhir takarir terakhir. Untuk mencari lebih jauh, gunakan SRT lengkap, coba takarir YouTube tanpa SRT, atau pilih impor biasa dengan Whisper.
- Pencarian cepat memakai aturan lokal, kata kunci dan kelompok kata seperti lucu, tips, sedih atau senang. Pencocokan bersifat alternatif dengan bobot lebih tinggi untuk kecocokan lebih banyak. Tidak ada model awan. Skor 0–100 membantu peninjauan editorial dan tidak memprediksi jumlah tayangan.
- Kandidat dijaga di dalam bab bila tersedia. Pada fokus Umum dengan durasi fleksibel, durasi mengikuti batas takarir, sekitar 70–125% target dengan maksimum 60 detik. Kandidat yang bertumpuk atau sangat mirip disaring. Jika waktunya meleset, periksa subtitle atau pilih jalur Whisper.
- Cache dalam memori mempertahankan hingga 12 sesi hasil pencarian selama 15 menit per sesi. Jika kedaluwarsa atau server dimulai ulang sebelum mengimpor, cari kembali. Sesudah konfirmasi, data yang diperlukan masuk ke antrean lokal agar proses bisa dilanjutkan setelah restart. Mode cepat melewati Whisper, pemindaian multimodal penuh, pemeringkatan model dan render ulang otomatis. Pemeriksaan kualitas MP4 tetap berjalan.
- API lokal memakai `POST /api/v1/moments/preview` dengan `source_url`, `seconds`, `topic`, `start`, `end` dan `srt` opsional. Setelah meninjau hasil, gunakan `quick` berisi `ticket` dan `ids` pada pembuatan proyek dengan `import_video=true` atau endpoint impor proyek kosong. Tiket harus cocok dengan URL dan kandidat dari server.

## Uji pemeringkatan 19 Desember 2026

Pembanding awal memakai `92bdb18` dengan batas 20. Tabel membandingkan `refine_hooks=false` dan `true` pada versi baru dengan batas 30 untuk keduanya. Lima posisi pertama pembanding awal pada mode tepat memotong takarir sama seringnya dengan opsi nonaktif. Kolom potongan menghitung akhir yang jatuh di dalam blok takarir, termasuk bila selisihnya hanya beberapa milidetik. Satu blok dapat memuat beberapa kalimat.

| Sampel dan fokus | Kandidat biasa → uji | Akhir memotong takarir dari 5 | CPU rata-rata (ms) | Waktu median (ms) |
|---|---:|---:|---:|---:|
| Podcast 60 detik, Humor | 7 → 7 | 5 → 5 | 40,6 → 43,8 | 40,8 → 43,0 |
| Podcast 60 detik, Umum | 21 → 20 | 5 → 5 | 103,1 → 150,0 | 102,2 → 134,9 |
| A 30 detik, Humor | 0 → 0 | Tidak ada | 43,8 → 43,8 | 41,2 → 41,1 |
| A 30 detik, Umum | 30 → 30 | 5 → 3 | 118,8 → 143,8 | 117,8 → 146,9 |
| B 30 detik, Humor | 25 → 25 | 4 → 4 | 100,0 → 103,1 | 97,3 → 103,3 |
| B 30 detik, Umum | 30 → 30 | 5 → 4 | 331,2 → 415,6 | 337,3 → 406,2 |
| C 30 detik, Humor | 14 → 14 | 5 → 4 | 100,0 → 103,1 | 100,2 → 103,7 |
| C 30 detik, Umum | 30 → 30 | 5 → 5 | 240,6 → 287,5 | 239,5 → 291,3 |

Uji lokal memanggil `quick_clips.candidates` setelah satu pemanasan, lalu lima kali per kombinasi dengan `time.process_time_ns` dan `time.perf_counter_ns`. Rentang 0–3.060 detik dibatasi akhir takarir, tanpa bab. SRT podcast memakai kata kunci `lucu, tips hidup, informasi kesehatan` dengan Otomatis atau Umum. A, B dan C memakai 793, 1.950 dan 2.526 baris transkrip lokal tanpa kata kunci. Biaya tidak mencakup jaringan, pembacaan berkas atau render.

Pada pengukuran terpisah, puncak alokasi Python terbesar yang terpantau melalui `tracemalloc` adalah 2,91 MiB untuk opsi nonaktif dan 2,84 MiB untuk opsi aktif. Pengukuran ini hanya mencakup alokasi selama pencarian. Penggunaan RAM keseluruhan aplikasi tidak diukur.

Pada podcast, mode fleksibel mempertahankan 7 kandidat humor dan tidak memotong takarir pada lima teratas. Pada mode tepat, akhir yang berjarak maksimal 250 ms dari batas takarir turun dari 3 menjadi 2 pada lima kandidat humor podcast. Hasilnya beragam. Uji ini belum mengukur kelucuan, retensi atau kualitas berdasarkan pilihan penonton. Urutan alternatif tetap opsional sampai ada peninjauan manusia pada episode baru.

## Uji lokal 18 Desember 2026

Pengukuran berikut menggunakan durasi fleksibel sebelum pilihan durasi tepat tersedia.

Pada satu SRT podcast Indonesia berdurasi 30 menit dengan 510 blok dialog, kata kunci `lucu, tips hidup, informasi kesehatan` dan setelan 60 detik menghasilkan 20 kandidat umum dan 7 kandidat humor. Dari lima teratas, 0 klip umum dan 5 klip humor berakhir pada kelompok takarir yang menandai tawa. Ini menguji batas potongan sesuai aturan, tanpa penilaian manusia atas kelucuan atau data retensi penonton.

Median waktu CPU fungsi `candidates` adalah 0,234 detik untuk Umum dan 0,047 detik untuk Humor. Pengukuran menggunakan `time.process_time()` dengan satu pemanasan dan tujuh ulangan bergantian per mode setelah pembacaan SRT. Angka ini tidak mencakup unduhan atau render dan bergantung pada frekuensi penanda tawa.

Video Maliki berdurasi 22 menit 46 detik. Impor lama sampai pemeriksaan berkas memerlukan 55,91 detik, belum termasuk transkripsi, pencarian dan render. Uji awal tanpa kata kunci memberi 20 kandidat dalam 4,45 detik. Pencarian ulang kata `subtitle` memerlukan 0,16 detik dengan cache. Video Nalarka menghasilkan 19 kandidat dalam 3,05 detik. Angka dan isi kandidat bergantung pada takarir yang tersedia.

| Percobaan pada rentang 18:10–20:10 | Pratinjau | Transfer video | Selesai satu MP4 + SRT |
|---|---:|---:|---:|
| Standar, podcast dua sisi, sorot kata | 4,00 dtk | 133,49 MB dalam 54,41 dtk | 69,97 dtk |
| Hemat data, vertikal, pop kapital | 5,42 dtk | 80,58 MB dalam 38,65 dtk | 59,64 dtk |
| Salinan lokal, layar utuh, sorot kata | 3,83 dtk | Tanpa unduhan video | 16,89 dtk |

Pengukuran menggunakan salinan sementara, metadata langsung dan satu klip 13,6 detik dengan audio per percobaan. Tata letak berbeda dan kondisi jaringan berubah sehingga angka hanya menggambarkan percobaan di perangkat ini.

Pada uji terpisah dengan salinan lokal, pencarian seluruh video dan render 10 kandidat teratas selesai dalam 86,22 detik, termasuk 4,39 detik pencarian. Semua pekerjaan selesai. Pemeriksaan berkas menemukan 10 MP4 berukuran 720 × 1280 dengan trek audio dan 10 SRT berisi teks. Durasi klip 14,33–15,60 detik dengan tata letak Layar utuh, Sorot kata dan garis progres. Belum ada pembandingan akurasi takarir terhadap transkripsi manusia atau publikasi ke media sosial.
