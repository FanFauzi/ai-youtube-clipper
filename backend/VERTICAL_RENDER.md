# Crop vertikal dan render MP4 lokal

**20 Desember 2026** · Ekspor 9:16 pada 30 fps mendukung 720 × 1280 (bawaan) dan 1080 × 1920. Video sumber tetap utuh.

## Cara menggunakan

1. Di [Cari highlight](HIGHLIGHTS.md), centang cuplikan dan klik **Simpan pilihan**. Buka **Atur video 9:16 dan render MP4** di bawah cuplikan.
2. Pilih **Resolusi MP4** dan tata letak. **Vertikal** mengikuti satu subjek. **Gaming** memakai panel kamera 400 piksel di atas gameplay 880 piksel pada 720p, atau 600 dan 1320 piksel pada 1080p. **Podcast** membagi dua panel sama tinggi. **Layar utuh** mempertahankan gambar dengan latar buram.
3. Geser **Waktu pratinjau** dan klik **Perbarui pratinjau** untuk melihat satu gambar dari posisi tersebut. Waktu ini dihitung sejak awal cuplikan. Periksa beberapa posisi, khususnya saat pembicara atau adegan berganti.
4. Untuk mengunci area tertentu, matikan pelacakan otomatis. Jika pratinjau sesuai dengan pengaturan terakhir, posisi awal manual mengikuti titik fokus pada gambar tersebut. **Posisi horizontal** bergerak dari kiri ke kanan dan **Posisi vertikal** dari atas ke bawah. Naikkan **Perbesaran** bila gambar sudah memenuhi batas sumber pada salah satu sumbu. Perbesaran berlebihan dapat mengurangi ketajaman.
5. Di mode gaming, **Tampilkan seluruh layar game** mempertahankan tepi layar, skor, peta dan elemen permainan lain. Ruang yang kosong diisi latar buram. Matikan untuk memperbesar gameplay hingga panel terisi dan geser **Posisi gameplay** agar bagian penting tetap terlihat. Kedua panel berasal dari video yang sama. Kamera yang sudah menyatu dengan gambar game dapat terlihat di kedua panel.
6. Pada **Subtitle dalam MP4**, deteksi teks sumber aktif secara bawaan. Pilih [template subtitle](SUBTITLES.md#template-subtitle-dinamis) atau atur font, warna, posisi dan batas baris. Klik **Perbarui pratinjau** pada bagian yang berisi dialog. Teks tertanam bersifat permanen dalam MP4 dan tidak mengikuti sakelar CC pada pratinjau sumber. Pilih **Jangan tambah subtitle** bila hanya ingin memakai SRT atau WebVTT terpisah.
7. Render bawaan memakai pengaturan x264 `superfast` pada CRF 21. Jika ukuran berkas lebih penting, pilih **Enkode MP4 → Ukuran kecil** untuk memakai `veryfast` pada CRF yang sama. Resolusi, audio dan waktu subtitle tetap sama. Lihat [uji rekaman streamer](STREAMER_E2E.md) untuk hasil pengukurannya.
8. Buka [Gerak dan audio](CLIP_EFFECTS.md) untuk zoom dinamis, transisi awal dan akhir, musik latar atau satu efek suara. Geser waktu dan putar pratinjau empat detik sebelum render.
9. Klik **Antrekan render MP4**. Panel boleh ditutup sambil menunggu hasil. Putar hasil di editor yang masih terbuka atau pilih **Unduh MP4** di **Riwayat dan hasil MP4**. Unduh hasil yang ingin disimpan sebelum mengganti video atau menghapus proyek.

Pengaturan yang dikirim ke [antrean](JOB_QUEUE.md) dan pilihan highlight disimpan di SQLite. Perubahan yang belum dikirim hanya berada di sesi halaman. Pratinjau dan render memeriksa versi video, transkrip, dan status pilihan. Jika sumber berubah, pilih ulang cuplikan.

### Deteksi teks sumber dan wajah streamer

Di editor 9:16, **Klip otomatis** dan **Cari momen cepat → Pengaturan render**, pilih **Subtitle dalam MP4**.

- **Deteksi teks sumber** menjadi pilihan awal antarmuka. Jika baris teks dialog sudah terlihat utuh, aplikasi melewati penanaman subtitle tambahan. Untuk Vertikal dengan kamera otomatis dan zoom efek mati, aplikasi dapat beralih ke Layar utuh agar kalimat tidak terpotong. Teks sumber mungkin terlihat kecil. Periksa satu bingkai sebelum mengantrekan video.
- Kamera manual, zoom dinamis, Podcast dua sisi dan posisi gameplay yang dipotong tetap dipertahankan. Saat teks berisiko terpotong, aplikasi tetap menanam subtitle dan menampilkan peringatan. Pilih Layar utuh bila dibutuhkan.
- **Selalu tambah subtitle** menjaga gaya pilihan meski ada teks sumber. **Jangan tambah subtitle** menonaktifkan penanaman. SRT tetap berasal dari transkrip. Teks yang sudah menyatu dengan gambar tidak dihapus.

Deteksi memeriksa bentuk huruf terang di bagian bawah tengah pada sampel abu-abu 1 Hz. Posisi harus konsisten dan panjang baris perlu berubah. Ambang minimal empat sampel positif dan 55% dari sampel klip membantu menyaring logo statis. Keputusan berlaku untuk seluruh klip. Teks sementara, aksara kecil, teks berwarna dan antarmuka game dapat luput atau memicu deteksi keliru. Tidak ada OCR atau panggilan API. Grafik menyisihkan ruang untuk pita teks yang terdeteksi.

Panel Gaming memprioritaskan wajah kecil yang berulang di sudut. Untuk wajah yang luput dari pemeriksaan biasa, aplikasi memeriksa bagian bawah kiri dan kanan secara selektif, maksimal 20 waktu tambahan dari bingkai yang sama. Fokus ditahan selama jeda. Perpindahan sisi memerlukan dua pengamatan pendukung. Pemilihan tidak mengenali identitas. Jika posisi kurang tepat, matikan **Cari wajah untuk panel kamera** dan atur posisi manual.

API batch menerima `caption_mode` bernilai `auto`, `add` atau `source`. Klien lama yang tidak mengirim pengaturan ini tetap memakai `add`. Pada editor tunggal, `detect_embedded=true` mengaktifkan deteksi saat `burn=true`. Tinjau `caption_action` dan `streamer` pada hasil pratinjau serta antrean.

### Koreksi kamera mengikuti waktu

Matikan pelacakan di **Vertikal** atau **Gaming**. Geser waktu, atur posisi dan klik **Tandai posisi**. Geser waktu ke titik kedua lalu ubah posisi. Setelah titik pertama, setiap perubahan posisi pada waktu baru menyimpan titik secara otomatis. Klik waktu titik untuk menyunting atau menghapusnya. Periksa hasil dengan **Perbarui pratinjau**.

Kamera mengikuti garis lurus di antara dua titik dan mempertahankan posisi terdekat di luar rentang itu. Perbesaran tetap sama sepanjang klip. Maksimal 12 titik dengan jarak minimal 0,1 detik. Pelacakan otomatis mengabaikan titik manual. Contoh JSON pengaturan editor berikut memindahkan kamera dari kiri ke kanan antara detik 1 dan 4.

```json
{
  "layout": "portrait", "resolution": 1080, "auto": false,
  "focus_points": [{"at": 1, "x": 0.25, "y": 0.5}, {"at": 4, "x": 0.75, "y": 0.5}]
}
```

### Memilih resolusi

Gunakan 720p untuk pemrosesan ringan. Pilihan 1080p menerapkan skala langsung pada bagian sumber yang dipakai, lalu menanam subtitle dan garis progres sesuai ukuran keluaran. Bagian gambar yang lebih kecil dari panel tujuan akan diperbesar. Contohnya, video mendatar 1920 × 1080 yang dipotong vertikal hanya menyediakan sekitar 608 × 1080 piksel sebelum diperbesar. Gunakan sumber vertikal asli beresolusi tinggi bila tersedia.

Pada Klip otomatis dan Cari momen cepat, `render_plan.resolution` berlaku untuk satu kelompok. Batas unduhan YouTube pada jalur cepat diatur terpisah melalui `max_resolution`. Antrean memakai riwayat resolusi yang sama untuk estimasi waktu. Estimasi awal tanpa riwayat mengalikan waktu 720p dengan 2,25 berdasarkan jumlah piksel. Batas laju video x264 adalah 4 Mbit/detik pada 720p dan 8 Mbit/detik pada 1080p.

### Enkode MP4 cepat

Pilihan **Enkode MP4 → Cepat · eksperimen** memakai x264 `ultrafast` dengan CRF 21, batas bitrate, jumlah thread, resolusi, frekuensi bingkai dan audio yang sama dengan mode standar. Ukuran MP4 bisa bertambah dan detail bisa berkurang pada adegan bergerak. Untuk klip tunggal pilih **Ukuran kecil** jika ruang lebih penting. API memakai `fast_encode: true` pada pengaturan klip atau `render_plan` untuk seluruh kelompok. Mode ini tidak dapat digabung dengan `compact: true`. Riwayat estimasi antrean dipisahkan menurut preset enkode.

Untuk mengulang uji berpasangan dari Git Bash di akar repositori, gunakan jalur lokal Anda.

```bash
(cd backend && source .venv312/Scripts/activate && DATABASE_URL=sqlite:// python benchmark_canvas.py "C:/media/video.mp4" "C:/media/transcript.json" --encoding --start 30 --seconds 8 --resolution 1080 --preset comedy --repeats 2)
```

Mode ini membandingkan dua encoder x264 dengan preset berbeda dan ASS yang sama, bergantian urutan setiap pasangan. SSIM diukur terhadap hasil standar setelah pengukuran waktu selesai. Angka mendekati satu menunjukkan kemiripan kedua ekspor, tanpa mengukur kehilangan detail terhadap sumber asli. [Hasil uji dan batas interpretasi](../PROJECT_PROGRESS.md#animasi-dialog-dan-enkode-cepat).

## Gaya referensi

Untuk MP4 asli hasil Clipforge, aplikasi memeriksa ukuran dan kecocokan SHA-256 dengan maksimal 100 ekspor lokal terbaru. Jika berkas cocok dan pengaturan tersedia, preset mengambil gaya subtitle, saturasi, tempo, zoom dan transisi dari konfigurasi render. Zoom manual diterjemahkan menjadi zoom otomatis agar titik waktu proyek lama tidak terbawa. Musik dan teks dialog tidak disalin.

Jika video sudah dikodekan ulang, ekspor asli sudah tidak ada atau pengaturan lama tidak lengkap, aplikasi kembali memperkirakan gaya dari sampel gambar. Periksa terutama nama font pada pratinjau. Estimasi visual bisa salah meski posisi teks terbaca baik.

Di Windows, bila lima keluarga font editor tersedia dan FFmpeg mendukung `drawtext`, Clipforge membuat contoh bentuk huruf sekali per proses. Analisis membandingkan bentuk huruf yang terbaca dengan Arial, Verdana, Georgia, Trebuchet MS dan Impact. Panel menampilkan pilihan terdekat dan alternatifnya. Gunakan **Font referensi** untuk membandingkan keduanya sebelum menerapkan preset. Jika bentuknya ambigu atau font lokal kurang lengkap, periksa saran berdasarkan ketebalan dan lebar huruf secara manual.

Pengambilan sampel menggunakan proses FFmpeg yang sama dengan analisis gerakan. Jalur pencocokan membaca hingga empat bingkai tambahan, satu per detik pada awal video dengan sisi maksimal 960 piksel. Aplikasi membandingkan hingga 24 bentuk per bingkai di sekitar posisi teks yang stabil dan memerlukan bukti pada sedikitnya dua bingkai. Hanya contoh alfabet dari berkas font lokal yang disimpan dalam cache. Video yang hurufnya muncul terlambat, menggunakan font di luar daftar, atau memiliki beberapa baris teks bersaing bisa menghasilkan perkiraan yang meleset.

Di editor satu highlight, buka **Gaya referensi**. Analisis dijalankan hanya saat **Analisis gaya** diklik. Berkas lokal MP4, MOV, M4V, WebM atau MKV dikirim ke backend Clipforge. Gunakan berkas berizin minimal dua detik dan maksimal 48 MiB. Seluruh berkas ditransfer, sehingga cuplikan pendek mempercepat pembacaan. Backend menghapus salinan sementara setelah pengambilan sampel. Antrean aktif atau RAM di bawah cadangan menunda penggunaan fitur. Preset yang sudah ada tetap bisa dimuat.

### Meninjau dan memakai hasil

1. Periksa jumlah bingkai, potongan dan indikasi teks. Sesuaikan perkiraan dengan video yang Anda lihat. Jika teks tidak konsisten, gaya subtitle lama dipertahankan. Centang **Terapkan gaya teks dan tanam subtitle** untuk menyusun gaya teks sendiri.
2. **Cek gaya** meninjau satu bingkai pada waktu klip tujuan. **Coba gaya** menampilkan hingga empat detik pertama klip tujuan dalam 720p dengan audio klip. Setelah mengubah usulan, jalankan pratinjau lagi.
3. Isi nama lalu pilih **Simpan preset**. Hingga 12 preset tersedia di peramban dan origin yang sama. Untuk memperbarui, simpan dengan nama yang sama dan setujui penimpaan. Untuk menghapus, muat nama lalu klik **Hapus preset**. Preset hanya menyimpan parameter visual. Buka klip lain dan pilih **Muat preset** tanpa mengirim ulang referensi.
4. **Terapkan gaya** mengganti saturasi, tempo, zoom dinamis dan transisi. Opsi teks aktif juga menanam subtitle dengan tampilan pilihan. Tata letak, titik fokus, resolusi, musik, efek suara, judul dan nama pembicara tujuan tetap dipakai. **Urungkan gaya** tersedia sebelum perubahan editor berikutnya. Panel **Gerak dan audio** mengizinkan pengaturan kembali tempo dan saturasi. Simpan revisi preset dari panel **Gaya referensi**. Render dijalankan secara terpisah.

### Yang diukur

| Parameter | Perkiraan dan penerapan |
|---|---|
| Warna | Selisih kanal warna mengusulkan saturasi relatif. Sesuaikan pada 50–150%. Koreksi diterapkan sebelum subtitle dan grafis. Warna huruf diambil dari bagian terang pada baris teks. |
| Tipografi | Pencocokan bentuk huruf memberi dua usulan dari lima font editor ketika bukti cukup. Huruf gelap, kecil, dekoratif, logo, atau latar ramai bisa mengganggu deteksi. |
| Animasi teks | Perubahan tinggi huruf memberi petunjuk Pop kapital. Perubahan proporsi karakter berwarna pada baris campuran memberi petunjuk sorot kata. Periksa hasil pada dialog klip tujuan. |
| Tempo | Median jarak antar batas adegan termasuk tepi sampel memberi target 1–6 detik. Tanpa potongan, tempo khusus nonaktif. Tempo mengubah pembagian frasa subtitle tertanam dan periode zoom otomatis. Durasi, urutan gambar dan berkas takarir terpisah tetap dipertahankan. |
| Zoom | Pergerakan titik yang konsisten di beberapa area gambar memberi perkiraan perubahan skala. Zoom otomatis 3–25% berlaku untuk Vertikal atau panel kamera Gaming. Gerakan subjek dapat menyerupai zoom. |
| Transisi | Pudar hitam atau putih di awal atau akhir sampel memberi usulan untuk kedua tepi klip. Bila sampel berakhir sebelum akhir referensi, pudar akhir video bisa terlewat. Durasi dapat diatur 0,1–1 detik. |

Endpoint `POST /api/v1/projects/{project_id}/highlights/{clip_id}/vertical/reference?revision=…` menerima formulir `file`. FFmpeg dan OpenCV memakai satu utas pemrosesan masing-masing. Analisis gerakan memakai maksimal 48 bingkai, sisi panjang 320 piksel, 6 fps selama 8 detik. Pembacaan video dibatasi 25 detik dan persiapan alfabet lokal maksimal 6 detik. Tidak ada inferensi Whisper atau permintaan ke layanan AI. Respons berisi `preset`, ringkasan pengukuran serta `typeface` jika pencocokan tersedia. Editor memetakan preset ke pengaturan render, termasuk `effects.saturation` (100 bawaan) dan `effects.beat` (null bawaan). Tidak ada pembacaan referensi saat render.

## Grafis bergerak

Fitur ini opsional dan mati secara bawaan. FFmpeg menggambar pelat, aksen, teks dan takarir dalam satu filter ASS. Video tetap menggunakan waktu sumber. Tidak ada layanan AI tambahan untuk grafis.

### Grafis otomatis

Di **Cari momen cepat → Pengaturan render** atau **Klip otomatis**, pilih gaya untuk kelompok. Buka **Atur template dan grafis per klip** untuk mengganti gaya atau mematikannya pada klip tertentu. Pilihan cepat mengikuti ID interval, termasuk saat waktu disunting. Pada pemilihan otomatis, nomor mengikuti urutan awal. Pekerja antrean memproses maksimal 10 klip bergiliran. Biarkan **Hemat CPU dan RAM saat render** aktif bila perlu membatasi thread.

| Gaya | Gerak dan tempo | Contoh prioritas kata |
| --- | --- | --- |
| Podcast | Masuk lembut, judul 2,7 dtk | cerita, pengalaman |
| Komedi | Pantulan singkat, judul 2,05 dtk | kaget, absurd |
| Gaming | Geser cepat, judul 1,8 dtk | clutch, level |
| Edukasi | Masuk bertahap, judul 3 dtk | rumus, solusi |

- Perencana lokal membaca transkrip pada batas akhir klip. Judul mengutip hingga delapan kata dari awal giliran pertama dalam tiga detik pertama, maksimal 54 karakter sebelum elipsis. Bila kutipan terlalu pendek atau terlambat, judul dilewati.
- Sorotan mengikuti waktu kata atau estimasi dari panjang kata dalam segmen. Prioritas mempertimbangkan istilah preset, singkatan, persentase, topik berulang di segmen berbeda dalam 12 detik, penanda topik dan jawaban setelah pertanyaan. Pengulangan dalam segmen yang sama tidak menambah bobot. Varian akhiran -nya dapat menyumbang bukti topik yang sama. Kata yang ditampilkan mengikuti ucapan asal. Setiap istilah tampil paling banyak sekali. Minimal, Seimbang dan Dinamis membatasi jumlah ke 3, 5 dan 8 sorotan dengan jarak awal minimal 14, 8 dan 4,5 detik. Sorotan menghindari judul dan label. Perencana menyaring kata percakapan umum dan memberi nilai tambahan untuk kata berhuruf awal kapital di tengah segmen. Durasi judul dan sorotan otomatis dapat bertambah sesuai panjang teks. Elemen dilewati bila waktu tersisa terlalu pendek.
- Nama kanal opsional tampil sekali. Label pembicara manual di editor menggantikan nama kanal. Tidak ada penebakan identitas. **Simpan gaya di peramban** menyimpan maksimal 12 gaya termasuk nama kanal. Nama dan waktu pembicara tidak ikut tersimpan.
- Untuk pratinjau satu highlight, pilih **Grafis bergerak → Grafis otomatis**, terapkan gaya yang sama dan klik **Cek bingkai** atau **Pembuka 4 dtk**. Daftar menampilkan waktu dan teks. Pratinjau tersedia setelah sumber video disimpan.
- API batch menggunakan `render_plan.motion` untuk gaya kelompok dan `render_plan.motions` untuk pilihan setiap klip. Nilai `null` mengikuti kelompok, `"off"` mematikan grafis, dan objek menggantikan gaya kelompok. Editor tunggal memakai `graphics.automatic`. Permintaan lama tetap didukung.

### Canvas eksperimental

Untuk mencoba tampilan pembuka yang berbeda, pasang modul opsional di mesin backend. Gunakan Git Bash dari akar proyek dengan Node.js dan npm tersedia.

```bash
(cd backend/canvas_lab && npm ci --ignore-scripts --no-audit --no-fund)
```

1. Buka **Grafis bergerak** pada editor satu klip atau **Grafis otomatis** pada pengaturan kelompok. Pilih **Animasi grafis**. Mode baru bersifat eksperimental dan tidak disimpan saat menyimpan gaya peramban.
2. Di editor, klik **+ Label pada … dtk**, isi nama pembicara dan atur waktunya. Nama tidak ditebak dari wajah atau suara. Pada mode otomatis, label manual menggantikan nama kanal. Pada mode manual, isi kata penting dari dialog, pisahkan dengan koma.
3. Klik **Cek bingkai** untuk melihat waktu dan peringatan. Klik nama grafis lalu gunakan **Gerak sekitar … dtk** untuk memeriksa cuplikan. Periksa kembali hasil ekspor, terutama saat ada beberapa pembicara atau teks tertanam.

| Animasi grafis | Perilaku |
| --- | --- |
| Standar · ASS | Bawaan lama. Tidak memakai Node. |
| ASS dinamis | Label nama bergerak masuk, kata penting mengikuti dialog dan garis aksen tumbuh di bawah teks. |
| Otomatis · CPU dan RAM | Memilih Canvas selektif atau ASS dinamis saat setiap render atau pratinjau dimulai. |
| Canvas selektif | Meminta latar berkilau untuk judul, label pertama dan sorotan pertama yang layak. Sisanya memakai ASS dinamis. |
| Canvas hanya untuk judul | Perilaku eksperimen sebelumnya pada preset otomatis dengan kutipan pembuka. |

**Keputusan otomatis.** Ambang awal lokal adalah minimal 1.024 MiB RAM tersedia untuk 720p atau 1.280 MiB untuk 1080p, serta utilisasi CPU sistem di bawah 75% dalam sampel 50 ms. Pembacaan yang gagal memilih ASS. Ini pengukuran sesaat. Pratinjau 720p dapat memakai mode berbeda dari ekspor 1080p. Lihat status di pratinjau, hasil dan antrean. Batas RAM antrean tetap berlaku untuk semua mode.

**Pemeriksaan keterbacaan.** Posisi memakai batas wajah, judul lain dan takarir yang sudah terdeteksi. Jika tidak ada ruang, grafis dilewati. Peringatan muncul jika durasi kurang dari 300 ms ditambah waktu membaca 15 karakter per detik, atau jika ukuran font dikali skala horizontal kurang dari 24 piksel pada bidang desain selebar 720 piksel. Ketiga mode baru menampilkan teks berisiko secara statis di atas latar ASS dan melewatkannya saat memilih animasi Canvas. Jangan memanjangkan label melewati giliran pembicara. Pemeriksaan ini tidak memastikan semua orang bisa membaca teks.

**API.** Gunakan `renderer` bernilai `"ass"`, `"auto"` atau `"canvas"` pada `graphics` manual, `graphics.automatic` atau objek gaya batch. Pilih satu saja. Untuk kembali ke standar, kosongkan `renderer` dan nonaktifkan `canvas_title`. Permintaan lama `canvas_title: true` tetap didukung tanpa `renderer`. Kegagalan membuat salah satu latar, termasuk batas waktu 10 detik per pemanggilan Node, mengembalikan seluruh grafis pada render tersebut ke ASS. Kegagalan FFmpeg tetap dilaporkan sebagai kegagalan ekspor.

Canvas 2D lokal (`@napi-rs/canvas`) menggambar gradasi, kilau dan garis aksen di dalam batas latar yang telah dipilih. Worker menerima ukuran, warna dan jumlah bingkai melalui stdin. Animasi berisi 10–16 bingkai pada 30 fps. Untuk menghemat CPU, Node hanya menggambar latar setinggi 64 piksel dengan lebar 64–384 piksel mengikuti rasio grafis terdekat. FFmpeg menyesuaikannya ke ukuran persis yang dipilih perencana lalu menahan bingkai terakhir sampai memudar. Pemrosesan ini tidak memperpanjang video. ASS menggambar semua teks pada resolusi keluaran. Sudut dan garis dekoratif dapat terlihat sedikit lebih lembut setelah diperbesar.

Clipforge menyimpan hingga empat animasi terakhir yang dipakai dalam memori proses backend, maksimal 6 MiB data piksel. Warna, jumlah bingkai dan kelompok rasio menentukan kapan animasi dapat digunakan kembali. Klip dengan teks, waktu dan resolusi berbeda bisa memakai latar yang sama. Node hanya dijalankan saat animasi belum tersedia. Hasil tidak lengkap dibuang dan dapat dicoba lagi. Cache tidak menyimpan teks, suara, wajah, video atau kredensial. Tiap latar menulis berkas RGBA sementara maksimal 1,5 MiB. Batas tiga latar per render berarti maksimal 4,5 MiB berkas RGBA. Tidak ada browser, model AI atau layanan eksternal untuk tahap ini.

#### Membandingkan dengan ASS

Jalankan saat mesin senggang. Ganti jalur dan waktu awal dengan sumber lokal yang memiliki kutipan pembuka. Gunakan transkrip Clipforge dengan `duration` dan `segments` pada garis waktu video penuh.

```bash
(cd backend && source .venv312/Scripts/activate && DATABASE_URL=sqlite:// python benchmark_canvas.py "C:/media/video.mp4" "C:/media/transcript.json" --start 30 --seconds 8 --resolution 1080 --preset comedy --repeats 2)
```

- Untuk gameplay gunakan `--preset gaming`. Uji berikutnya bisa memakai `--seconds 60 --repeats 4`. Skrip memproses satu ekspor pada satu waktu dan membalik urutan ASS dan Canvas pada setiap pasangan. Analisis kamera digunakan bersama. Pengunduhan, transkripsi, analisis awal dan waktu menunggu RAM tersedia minimal 768 MiB tidak dihitung. Node bila diperlukan, FFmpeg dan penulisan SRT masuk pengukuran.
- Opsi `--canvas-first` memulai pasangan pertama dengan Canvas. Gunakan `--cold` agar tiap pengulangan Canvas membuat latar baru. Bawaan mempertahankan cache selama percobaan. Periksa `node_runs` untuk membedakan render dengan dan tanpa pemanggilan Node.
- Skrip membatalkan perbandingan jika tidak ada judul, Canvas gagal aktif, daftar teks atau waktu grafis berubah, SRT berbeda atau kosong, atau pemeriksaan MP4 gagal. Hasil media dihapus setelah pengujian.
- `wall_s` adalah waktu berlalu. `cpu_s` memperkirakan jumlah detik CPU Python dan proses anak langsung. `peak_mib` merupakan puncak gabungan RSS yang tersampel setiap 40 ms. Sampel dapat melewatkan lonjakan singkat dan sebagian waktu CPU. `node_cpu_s` dan `node_peak_mib` adalah bagian dari pengukuran tersebut. Puncak Node dan FFmpeg terjadi pada waktu berbeda. Bandingkan selisih tiap pasangan pada perangkat yang sama.
- [Hasil percobaan dan batas pengujian](../PROJECT_PROGRESS.md#optimasi-canvas-dan-10-ekspor-berurutan).

#### Memeriksa satu kelompok hingga 10 klip

Gunakan format [evaluasi rekaman lokal](#evaluasi-rekaman-lokal). Pilih rentang berdurasi bulat dan tambahkan `"canvas_title":true` di dalam objek `motion` tiap klip yang ingin diuji. Untuk uji ekspor saja, isi `relevant` dengan daftar kosong dan abaikan skor prediksi kata.

```bash
(cd backend && source .venv312/Scripts/activate && DATABASE_URL=sqlite:// python evaluate_motion.py ../../uji-lokal.jsonl --render --progress)
```

Setiap baris hasil melaporkan satu klip yang telah lolos pemeriksaan MP4 dan SRT. Periksa status `canvas` dan `node_runs`. Nilai `active` atau `selective` dengan nol pemanggilan Node berarti latar digunakan kembali. Hasil `fallback` memakai ASS dan `no_title` melewatkan judul. Ringkasan menghitung status secara terpisah.

Uji ini menggunakan pengaturan batch 1080p, penanaman subtitle, satu thread per tahap FFmpeg dan direktori sementara. Pengukuran meliputi analisis kamera tiap klip dan ekspor, dengan sampel CPU dan RSS setiap 100 ms. Tidak ada pekerjaan yang dikirim ke antrean produksi. Waktu tunggu RAM, validasi berkas setelah ekspor, pengunduhan, transkripsi dan publikasi tidak termasuk.

### Pengukuran grafis

Dari akar proyek dengan Git Bash untuk Windows, jalankan saat antrean dan pengujian lain sudah selesai.

```bash
(cd backend && source .venv312/Scripts/activate && DATABASE_URL=sqlite:// python benchmark_motion.py)
```

Skrip membuat sumber sintetis 640×360 30 fps dengan audio di direktori sementara dan menghapus hasil setelah pengujian. Setiap pasangan memakai klip, takarir, tata letak vertikal, satu thread per tahap dan resolusi yang sama. Urutan mati dan Komedi dibalik pada pengulangan berikutnya. Setiap ekspor memakai kunci cache kamera baru. Skrip memeriksa durasi MP4, jumlah bingkai, resolusi, audio AAC, kesamaan SRT dan kemunculan grafis.

Bawaan menguji tiga pasang klip 12 detik pada 720p. Tambahkan `--seconds 60 --resolution 1080 --repeats 3` untuk pengujian yang lebih berat. Kolom `wall_s` mencatat waktu nyata, `cpu_s_est` memperkirakan total detik CPU Python dan FFmpeg, dan `rss_mib_est` memperkirakan puncak gabungan memori proses dalam MiB. Pengambilan sampel setiap 100 ms bisa melewatkan lonjakan singkat dan sebagian waktu CPU. Durasi tidak mencakup unduhan, Whisper atau antrean. Hasil sintetis tidak mewakili semua rekaman.

### Evaluasi rekaman lokal

Siapkan berkas JSONL di luar repositori. Gunakan satu baris per cuplikan sesuai contoh sintetis ini. Waktu dihitung dalam detik sejak awal video penuh. Transkrip Clipforge perlu memuat `duration` dan `segments`. Jalur relatif mengikuti direktori JSONL.

```json
{"video":"contoh.mp4","transcript":"transcript.json","layout":"gaming","start":30,"end":45,"motion":{"preset":"gaming","channel":"Studio"},"relevant":["kompas","peta"]}
```

Tentukan kata acuan dari dialog tanpa melihat prediksi. Gunakan bentuk kata seperti yang diucapkan. Daftar kosong berarti tidak ada kata yang perlu disorot. Pisahkan rekaman pengembangan dan penilaian. Jangan memasukkan video, teks, daftar penilaian atau hasil lokal ke Git.

Dari akar proyek di Git Bash untuk Windows, sesuaikan lokasi daftar uji.

```bash
(cd backend && source .venv312/Scripts/activate && DATABASE_URL=sqlite:// python evaluate_motion.py ../../uji-lokal.jsonl)
(cd backend && source .venv312/Scripts/activate && DATABASE_URL=sqlite:// python evaluate_motion.py ../../uji-lokal.jsonl --render)
```

Perintah pertama menilai rencana grafis. Kolom `video` boleh dihilangkan. Perintah kedua menilai kejadian setelah penempatan grafis dengan merender maksimal 10 rentang berdurasi detik bulat hingga 120 detik, satu per satu pada 1080 × 1920, 30 fps dan satu thread per tahap. Gunakan sumber dengan audio dan takarir yang sesuai. Skrip memakai pengaturan batch dan mesin render langsung tanpa menjalankan layanan, publikasi atau pekerja basis data. Skrip menunggu hingga 90 detik bila RAM tersedia di bawah 768 MiB sebelum setiap klip. MP4 dan SRT sementara dibersihkan setelah pemeriksaan.

- `matched / keywords` mengukur proporsi sorotan yang ada dalam acuan tanpa membedakan kapital. `covered / eligible` menghitung cuplikan dengan setidaknya satu kecocokan di antara cuplikan yang punya kata acuan.
- `brief / events` menghitung grafis yang terlalu singkat menurut patokan internal 15 karakter per detik ditambah 300 ms untuk gerak masuk dan pudar. Patokan ini membantu menemukan teks berisiko sulit dibaca. Periksa visual secara terpisah, terutama saat ada teks tertanam di sumber.
- `hidden` menghitung grafis yang dilewati saat area penuh. `total_s` menjumlahkan waktu render, tanpa menunggu RAM. CPU dan RSS adalah estimasi menggunakan metode pengukuran sintetis di atas.

### Grafis manual

Di **Grafis bergerak**, klik **Atur manual**. Saran judul dan kata berasal dari teks klip yang tersedia. Editor memakai kalimat pertama, frekuensi kata dan singkatan. Pemrosesan berlangsung lokal tanpa memanggil Whisper atau layanan generatif.

- **Judul pembuka** masuk dengan gerakan pendek dan memudar di akhir. Ubah judul hingga 64 karakter, atur durasi 1–5 detik, atau kosongkan untuk melewatinya. Warna limau, emas atau biru berlaku untuk semua grafis.
- **Label pembicara** masuk dari kiri. Geser waktu pratinjau, klik **+ Label**, lalu isi nama hingga 32 karakter dan rentang dalam detik sejak awal klip. Maksimal delapan label, masing-masing minimal 0,5 detik. Nama dan waktunya ditentukan pengguna. Deteksi wajah hanya membantu memilih posisi.
- **Kata penting** membesar saat diucapkan. Klik saran atau ketik hingga delapan kata atau frasa, maksimal 28 karakter per frasa dan 180 karakter total. Pemisahnya koma. Pencocokan memakai kata utuh tanpa membedakan kapital, dalam satu segmen. Waktu mengikuti data kata bila tersedia. Tanpa data itu, panjang kata menentukan perkiraan waktunya dalam segmen. Sorotan yang terlalu berdekatan disaring agar teks sempat terbaca.
- **Animasikan subtitle mengikuti dialog** memberi gerak masuk dan pudar pada takarir tertanam berdurasi minimal 0,3 detik. Gaya Pop tetap punya efek sendiri. Grafis bisa tampil meski subtitle dimatikan. Teks SRT dan WebVTT tetap bersih.

**Cek bingkai** membuat satu JPEG dan daftar waktu. Klik waktu untuk meninjau pertengahan grafis. **Pembuka 4 dtk** membuat MP4 720p dari awal hingga empat detik atau sepanjang sisa klip. Untuk adegan lain gunakan pratinjau dari waktu yang dipilih. Setelah mengubah pengaturan, perbarui pratinjau. **Matikan grafis** menghapus pilihan grafis di editor.

Backend memakai satu filter ASS untuk grafis dan subtitle. Posisi tetap sepanjang satu kemunculan. Mode manual menempatkan judul, label, lalu sorotan. Mode otomatis mengurutkan kejadian berdasarkan waktu. Area subtitle aktif, wajah yang terdeteksi, panel kamera gaming dan grafis sebelumnya disisihkan. Jika ruang habis, grafis dilewati. Coba geser waktu label, pendekkan judul, atau ubah posisi subtitle. Pelacakan memakai sampel kecil satu kali per detik yang digunakan kembali dari cache kamera. Pada mode manual, Podcast dan Layar utuh, pemeriksaan pertama dapat menambah waktu tunggu. Wajah kecil, gerakan cepat, pergantian adegan dan elemen antarmuka game tetap perlu diperiksa manual.

Contoh nilai `graphics` di badan permintaan `vertical/preview`, `sample`, `queue` atau `render` berikut memakai waktu relatif klip. Untuk menonaktifkan fitur, hilangkan properti ini atau kirim `null`.

```json
{
  "graphics": {
    "title": "Kopi sebelum lari?",
    "title_seconds": 2.5,
    "labels": [{"name": "Nara", "start": 0.2, "end": 2.9}],
    "keywords": "kopi hitam, berlari",
    "accent": "lime",
    "animate": true
  }
}
```

Respons JPEG saat aktif menyertakan `graphics.events` dengan jenis dan rentang waktu, `graphics.hidden` untuk jumlah yang kehabisan ruang, serta `graphics.faces` untuk menunjukkan apakah ada wajah yang terdeteksi dalam sampel klip.

## Perintah teks

Panel **AI Editor** bekerja pada satu highlight tersimpan. Pembaca pola di `frontend/src/editorCommands.js` mengubah perintah bahasa Indonesia menjadi pengaturan yang sama dengan kontrol manual. Gunakan maksimal 400 karakter. Gabungkan satu instruksi per jenis dengan koma, baris baru, “dan” atau “lalu”. Semua bagian harus dikenali sebelum ada perubahan. Klik **Batal** jika ingin melanjutkan dengan pengaturan semula.

| Perintah | Hasil dan batas |
|---|---|
| `Pakai subtitle kuning dan zoom perlahan pada detik 3–5` | Subtitle kuning dan zoom dinamis 6% yang mendekat lalu kembali. Waktu relatif terhadap klip. |
| `Zoom 12% dari detik 2,5 sampai 5` | Rentang minimal 0,3 detik dengan langkah 0,1 detik. Kekuatan 3–25%. Bisa juga `zoom otomatis 10%`. Pada Gaming hanya panel kamera yang bergerak. Layar utuh dan Podcast tidak mendukung zoom dinamis. |
| `Subtitle podcast font Georgia ukuran 46 di bawah` | Template Podcast, Gaming atau Edukasi. Ukuran 32–64. Posisi atas, tengah atau bawah. Template subtitle tidak mengubah tata letak kamera. |
| `Subtitle karaoke warna #FFE83C di tengah` | Gaya karaoke, bersih atau pop. Warna teks utama bisa memakai nama atau kode heksadesimal enam digit. |
| `Transisi pudar putih 0,35 detik` | Pudar hitam atau putih di kedua ujung klip, masing-masing 0,1–1 detik dengan langkah 0,05 detik. |
| `Musik energik 20% redam saat dialog` | Trek bawaan Santai atau Energik menggantikan musik sebelumnya. Gunakan `volume musik 12%` untuk mempertahankan trek lokal. Batas volume 0–60%. |
| `Matikan musik dan tanpa subtitle` | Mematikan musik dan teks yang ditanam pada video. Berkas SRT tetap terpisah. |

Periksa **Usulan perubahan**, lalu gunakan **Lihat bingkai** untuk melihat satu gambar di posisi penggeser atau tombol putar untuk mendengar hingga empat detik. Editor menawarkan bagian sekitar zoom manual, awal, akhir dan posisi saat ini jika waktu mulainya berbeda. Cuplikan memakai 720p dan mengikuti batas RAM serta antrean. Permintaan ke backend hanya terjadi saat meminta pratinjau atau memakai kontrol editor. Mengetik tidak memulai inferensi atau render.

**Terapkan perubahan** memindahkan usulan ke kontrol manual. **Urungkan perintah** memulihkan satu langkah termasuk waktu pratinjau. Mengubah pengaturan secara manual menutup kesempatan mengurungkan langkah sebelumnya. Gunakan **Antrekan render MP4** secara terpisah setelah meninjau hasil. Editor teks tidak memulai publikasi.

## Pemrosesan dan batasan

- OpenCV membaca sampel abu-abu satu kali per detik dengan sisi terpanjang 480 piksel. Detektor wajah frontal Haar mengutamakan wajah besar dan dekat posisi sebelumnya. Agar dipakai, wajah harus ditemukan pada sedikitnya dua sampel dan 15% dari keseluruhan sampel. Saat deteksi hilang, posisi terakhir dipertahankan. Filter median, peredaman gerak kecil, dan interpolasi menghaluskan perpindahan antarsampel.
- Saat lebih dari 55% piksel sampel kecil berubah lebih dari 32 tingkat keabuan, pelacak memulai adegan baru. Fokus berpindah langsung pada batas detik perkiraan. Penghalusan posisi dilakukan terpisah per adegan. Pelacak juga menyaring lonjakan horizontal sesaat yang diikuti hilangnya deteksi dan kembalinya subjek ke posisi semula.
- Pelacakan wajah tidak mengetahui siapa yang sedang berbicara. Perubahan lampu dapat dianggap sebagai pergantian adegan dan potongan cepat bisa terlewat oleh sampel satu detik. Wajah kecil, menyamping, tertutup, atau karakter di dalam game dapat mengganggu pemilihan. Dalam mode gaming tanpa deteksi wajah yang cukup, titik awal kamera berada di kiri atas. Sesuaikan manual jika letak kamera berbeda.
- Dalam mode vertikal tanpa wajah yang cukup konsisten, posisi mengikuti pusat area kontras dan gerakan. Ini bisa membantu mengikuti objek yang menonjol. Pada latar ramai atau perpindahan cepat, fokus dapat meleset. Bila tidak ada sinyal yang cukup, crop berada di tengah. Posisi manual tetap sepanjang cuplikan.
- Pelacak melewati frame nonreferensi saat pengambilan sampel. Analisis gerak hanya dijalankan jika deteksi wajah tidak cukup. Mode gaming memberikan sedikit ruang di atas wajah dan memproses latar buram pada 180 × 220 sebelum memperbesarnya. Panel kamera dan tampilan game tetap diproses pada resolusi keluaran masing-masing.
- Backend menyimpan hingga delapan rencana posisi kamera di memori untuk mengurangi pengulangan analisis. Pratinjau dan render menggunakan filter FFmpeg yang sama. FFmpeg memakai waktu relatif klip untuk menanam subtitle. Keluaran H.264 menggunakan format piksel YUV420P dan menyertakan trek audio pertama dalam AAC stereo jika tersedia. Sumber tanpa audio tetap hening kecuali musik atau efek suara ditambahkan.
- FFmpeg menulis MP4 antrean langsung ke berkas sementara di folder `exports` masing-masing proyek. Setelah validasi akhir, backend mengganti nama berkas dan menyediakan unduhan. Render dan inferensi model dijalankan bergantian untuk membatasi beban CPU. Batas waktu proses render FFmpeg adalah tujuh menit.

## Persiapan dan pengujian

Uji lokal 19 Desember 2026 memakai sumber sintetis FFmpeg `testsrc2` vertikal 1080 × 1920 pada 15 fps, suara 400 Hz, subtitle, garis progres dan satu thread per tahap. Potongan 15 detik dimulai pada 0,2 detik, posisi manual di tengah. Sampel memori residen proses uji dan turunannya diambil setiap 100 ms selama render. Waktu mengecualikan pembuatan sumber serta pemeriksaan kualitas.

| Keluaran | Waktu render | Puncak RAM terukur | Ukuran MP4 | PSNR satu bingkai |
|---|---:|---:|---:|---:|
| 720 × 1280 | 9,32 dtk | 189 MiB | 4,93 MiB | 28,73 dB |
| 1080 × 1920 | 18,68 dtk | 295 MiB | 12,63 MiB | 44,65 dB |

PSNR membandingkan 1800 baris teratas bingkai pada detik kelima tanpa teks dengan bingkai sumber pada 5,2 detik. Hasil 720p diperbesar dengan interpolasi bikubik untuk perbandingan. Nilai ini mengukur kesetiaan piksel pada satu pola uji. Uji tambahan dua detik untuk Gaming, Podcast dan Layar utuh lulus pemeriksaan ukuran, audio dan durasi pada 1080p. Biaya dan kestabilan fokus masih perlu dinilai pada rekaman nyata.

Dari folder `backend`, aktifkan lingkungan Python backend, kemudian jalankan perintah berikut. Pengguna versi sebelumnya perlu memperbarui dependensi untuk memasang OpenCV headless.

```powershell
python -m pip install -r requirements.txt
ffmpeg -hide_banner -filters | Select-String 'subtitles|crop|boxblur|overlay|vstack'
ffmpeg -hide_banner -encoders | Select-String 'libx264 | aac '
python -m unittest discover -s tests -p test_vertical.py
```

Pengujian lokal mencakup deteksi pada satu foto contoh, pelacakan objek sintetis bergerak pada empat posisi, keluaran tanpa audio, dan verifikasi MP4 bersuara dengan FFprobe. Tes piksel memeriksa posisi target serta kemunculan subtitle sesuai waktu dialog. Pada Chrome selebar 400 piksel, cuplikan sintetis 27 detik berhasil dirender dan diputar dalam tata letak gaming. Hasil ini belum mengukur akurasi pelacakan pada berbagai rekaman streamer nyata.
