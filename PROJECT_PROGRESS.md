# Serah terima Clipforge — AI YouTube Video Clipper

**22 Desember 2026** · [Repositori](https://github.com/FanFauzi/ai-youtube-clipper) · [Panduan kerja](AGENTS.md) · [Roadmap](ROADMAP.md) · [Panduan fitur](README.md)

## Mulai di sini

Clipforge adalah aplikasi lokal untuk memilih momen dari video berizin, memperbaiki dialog, merender klip vertikal, menyiapkan materi unggahan, dan mengelola publikasi. Pengguna mengutamakan CPU ringan, transkripsi Indonesia dan Inggris, pembuka humor dengan konteks, serta durasi yang dapat dipastikan sebelum render.

| Pemeriksaan | Keadaan saat serah terima |
|---|---|
| Cabang pengembangan | [`feat/automated-motion-ass`](https://github.com/FanFauzi/ai-youtube-clipper/tree/feat/automated-motion-ass) dibuat dari `feat/social-oauth-calendar-insights` di `e15a83b`. Pengembangan dan pengujian grafis terpisah dari `main`. |
| Acuan sebelum uji pembuka | [`cb28b31`](https://github.com/FanFauzi/ai-youtube-clipper/commit/cb28b31) pada cabang fitur. Cabang lokal `main` berada di `6a04e78`. |
| Navigasi proyek | [Panduan ruang kerja](README.md#ruang-kerja-proyek). Daftar proyek, impor, editor per proyek, antrean dan validasi memakai halaman terpisah. [Media sosial](README.md#media-sosial) memakai navigasi yang sama di `#social`. |
| Fitur unggahan dan evaluasi | [Validasi pembuka lintas episode](backend/QUICK_CLIPS.md#validasi-pembuka-lintas-episode), [uji pembuka tanpa skor](backend/QUICK_CLIPS.md#uji-pembuka-tanpa-skor) dan editor teks bersama untuk unggahan proyek dan sosial. [Waktu kalimat pada klip satu menit](backend/QUICK_CLIPS.md#mempertahankan-satu-menit) dan [pencocokan lima font Windows](backend/VERTICAL_RENDER.md#gaya-referensi). Periksa penutup klip dan nama font sebelum render. |
| Deskripsi klip | [Pelatihan deskripsi dari contoh](README.md#deskripsi-dari-contoh-klip) mendukung data v2, takarir per video dan evaluasi lintas video. Saran berlaku pada hasil render dan draf sosial baru. |
| Pemeringkatan lokal | [Hook dan konteks 60–120 detik](backend/QUICK_CLIPS.md#model-lokal-untuk-klip-60120-detik) tersedia sebagai pilihan uji coba. Latih ulang pada instalasi baru. Bobot lokal dikecualikan dari Git. |
| Pekerjaan berikut yang disarankan | Nilai pasangan klip di episode latihan, lalu uji [urutan pribadi](backend/QUICK_CLIPS.md#urutan-pribadi-dari-pilihan-klip) dengan laporan v2 dari episode terpisah. Pertahankan pembanding opsional. [Lihat urutan sembilan tahap](ROADMAP.md#urutan-pengembangan). |
| Kondisi lokal awal | Ada perubahan di `backend/.env.example` dan `frontend/.gitignore`, serta berkas lokal eksperimen dan riwayat percakapan di luar commit. Tinjau terpisah bila diperlukan. Jangan menganggap salinan GitHub mencakup semua berkas lokal. |

### Animasi dialog dan enkode cepat

Pada 22 Desember 2026 cabang `feat/automated-motion-ass` menambahkan tiga pilihan [animasi dialog](backend/VERTICAL_RENDER.md#canvas-eksperimental) dan [enkode cepat](backend/VERTICAL_RENDER.md#enkode-mp4-cepat). ASS standar dan x264 `superfast` tetap bawaan. ASS dinamis menambahkan gerak pada nama dan garis penekanan kata. Canvas selektif membatasi latar khusus ke judul, label dan sorotan pertama yang layak per jenis. Opsi otomatis memilih berdasarkan beban CPU dan RAM tersedia pada awal render. Ambang awal bersifat eksperimen.

**Keterbacaan.** Empat ekspor 10 detik memakai masing-masing satu rekaman podcast dan gameplay dengan ASS dinamis lalu Canvas selektif. Tata letak vertikal dan Gaming, preset Komedi dan Gaming, intensitas Dinamis, label uji generik dari 3,1 sampai 4,7 detik, enkode cepat 1080p. Kedua sumber pernah digunakan dalam pengembangan. Semua ekspor berisi 300 bingkai, tanpa grafis yang dilewati pada empat rentang tersebut.

- Periksa judul, label dan sorotan di 35%, 50% dan 65% waktu tampil pada bingkai yang diperkecil menjadi 360 × 640. Di area teks, persentil ke-25 tingkat abu-abu harus di bawah 70 dan persentil ke-96 di atas 155 pada skala 0–255. Seluruh 36 sampel memenuhi ambang internal, tanpa peringatan waktu baca atau pemampatan. Uji regresi sintetis juga memeriksa latar putih, pratinjau, cuplikan dari tengah klip dan audio campuran.
- Ini pemeriksaan teknis atas kontras dan waktu tampil. Belum ada pengujian pemahaman oleh penonton atau penilaian independen atas identitas pembicara. Nama diberikan oleh editor. Periksa sendiri ketepatan label saat pergantian pembicara, gerak cepat, teks tertanam dan perubahan cahaya.
- Keputusan otomatis diuji dengan simulasi beban rendah, kekurangan RAM, CPU sibuk dan kegagalan pembacaan. Uji lintas perangkat tetap diperlukan. Status pratinjau dan hasil akhir bisa berbeda. Pada uji lokal dengan beban aktual, mode otomatis memilih ASS karena RAM tersedia di bawah ambang. Video sintetis 720p selesai dengan 150 bingkai dan audio AAC.

**Perbandingan encoder.** Gunakan `benchmark_canvas.py --encoding` sesuai panduan. Kedua ekspor memakai ASS, transkrip, kamera, resolusi 1080 × 1920, 30 fps, batas bitrate dan satu thread per tahap FFmpeg yang sama. Pengujian 8 detik memakai dua pasangan bergantian, angka di bawah adalah median. Pengujian 60 detik memakai satu pasangan standar lalu cepat. Semua ekspor lulus pemeriksaan durasi, bingkai, audio AAC, SRT dan jadwal grafis.

| Rekaman | Detik standar → cepat | Detik CPU standar → cepat | Puncak RSS MiB standar → cepat | MP4 MiB standar → cepat | SSIM |
| --- | ---: | ---: | ---: | ---: | ---: |
| Podcast 8 dtk | 7,97 → 4,20 | 11,91 → 8,03 | 322,55 → 262,26 | 3,04 → 5,07 | 0,9942 |
| Gameplay 8 dtk | 11,79 → 5,61 | 16,27 → 9,90 | 349,13 → 277,20 | 4,31 → 5,60 | 0,9951 |
| Podcast 60 dtk | 64,78 → 32,76 | 91,62 → 59,02 | 349,62 → 281,80 | 24,75 → 41,78 | 0,9942 |

Pengukuran ini mengecualikan analisis kamera awal, antrean, unduhan, transkripsi dan penghitungan SSIM. CPU dan RSS merupakan estimasi sampel setiap 40 ms. SSIM dibandingkan dengan ekspor standar. Mode cepat menghasilkan MP4 sekitar 30–69% lebih besar pada perangkat uji. Tetap periksa detail wajah, teks kecil dan gerak kamera sebelum mengunggah.

Pemeriksaan regresi mencakup 421 tes backend, 67 tes frontend, lint, build dan kontrol kelompok di Chrome pada lebar 390 dan 1366 piksel.

### Optimasi Canvas dan 10 ekspor berurutan

Pada 22 Desember 2026, pengujian di cabang `feat/automated-motion-ass` membandingkan persiapan latar dengan implementasi awal `d445bea`. Canvas memakai animasi kecil tanpa teks. FFmpeg memperbesarnya tepat ke area judul. Cache menyimpan hingga empat animasi, maksimal 6 MiB piksel per proses backend. [Panduan pemakaian dan pengukuran](backend/VERTICAL_RENDER.md#canvas-eksperimental).

**Uji persiapan latar.** Dua putaran berurutan dengan sepuluh ukuran judul yang sama di setiap versi pada 1080p, intensitas Seimbang. Uji terpisah memanggil `canvas_plate.prepare` sebelum pemeriksaan tabrakan dengan wajah dan takarir, tanpa menjalankan FFmpeg. Pada versi baru putaran pertama dimulai dengan cache kosong dan putaran kedua memakai kembali cache. Ukuran berkas RGBA dihitung sebagai jumlah byte dari sepuluh berkas sementara per putaran.

| Ukuran per putaran | Awal | Dengan optimasi |
| --- | ---: | ---: |
| Data RGBA | 90,05 MB | 7,03 MB |
| Waktu persiapan | 13,06 dan 10,61 dtk | 8,13 dan 6,38 dtk |
| Detik CPU gabungan | 7,19 dan 6,17 | 3,88 dan 3,55 |
| Pemanggilan Node | 10 dan 10 | 7 dan 6 |

Pengurangan 92,2% berlaku untuk data latar sementara. Waktu ekspor penuh masih didominasi pengolahan video.

**Uji kelompok 1080p.** Sepuluh rentang dari dua rekaman podcast dan dua gameplay, 30 fps, satu thread per tahap FFmpeg. Lima tata letak vertikal dan lima Gaming. Pengujian melalui `evaluate_motion.py --render --progress` memakai pengaturan batch dengan subtitle aktif, analisis kamera tiap klip, MP4 dan SRT sementara. Ini pengujian mesin render lokal, tanpa mengirim pekerjaan ke basis data produksi.

| Durasi | Klip | Canvas aktif | Judul dilewati |
| --- | ---: | ---: | ---: |
| 60 detik | 8 | 6 | 2 |
| 90 detik | 1 | 1 | 0 |
| 120 detik | 1 | 1 | 0 |

- Seluruh ekspor lulus pemeriksaan durasi, resolusi, jumlah bingkai, laju gambar, audio AAC dan isi SRT. Total 690 detik video atau 20.700 bingkai. Dua judul tidak memperoleh posisi aman. Dari delapan judul yang tampil, dua memakai latar tersimpan dan enam menjalankan Node. Tidak ada pengalihan karena kegagalan modul.
- Total waktu pemrosesan 1.192,33 detik atau sekitar 1,73 kali durasi video. Median 107,66 detik per klip. Estimasi CPU gabungan 1.618,42 detik dan puncak RSS 344,05 MiB, dengan sampel setiap 100 ms. Waktu tunggu RAM, unduh dan transkripsi dikecualikan.
- Tidak ada penilaian manual atas kata kunci dalam kelompok ini. Keberhasilan ekspor tidak membuktikan peningkatan retensi atau keterbacaan. Biaya tambahan Canvas juga tidak dapat dihitung dari kelompok ini saja.

**Perbandingan langsung setelah optimasi.** Rekaman podcast 60 detik yang sama dengan uji awal, preset Komedi 1080p, satu thread per tahap FFmpeg. Perintah `benchmark_canvas.py` memakai `--seconds 60 --resolution 1080 --preset comedy --repeats 2 --canvas-first`. Analisis kamera dipakai bersama dan waktu persiapan Node dihitung. Empat ekspor memiliki 1.800 bingkai, AAC, SRT dan jadwal grafis yang konsisten.

| Pasangan | ASS (dtk) | Canvas (dtk) | Selisih Canvas | Pemanggilan Node |
| --- | ---: | ---: | ---: | ---: |
| Canvas lebih dahulu | 82,81 | 77,38 | −5,43 dtk | 1 |
| ASS lebih dahulu | 74,31 | 75,09 | +0,77 dtk | 0 |

Median waktu ASS 78,56 detik dan Canvas 76,24 detik. Median estimasi CPU 112,44 dan 108,94 detik, median puncak RSS 321,04 dan 301,21 MiB dengan interval sampel 40 ms. Selisih dihitung sebelum pembulatan. Variasi beban mesin termasuk penurunan RSS antarputaran membuat hasil ini belum cukup untuk menyimpulkan percepatan atau penghematan RAM pada ekspor penuh. Urutan dan penggunaan cache juga berubah bersama. Ulangi dengan `--cold` untuk memaksa pembuatan ulang latar pada setiap percobaan.

Verifikasi tambahan mencakup 416 tes backend, 66 tes frontend, lint dan build. Dua ekspor sintetis dengan judul yang sama melaporkan Canvas aktif dua kali dan satu pemanggilan Node.

**Keputusan.** Canvas tetap opsional dan ASS menjadi bawaan. Sebelum menggunakannya untuk label dan sorotan, bandingkan keterbacaan saat animasi berjalan, khususnya di wajah kecil, area terang, dan sumber dengan teks tertanam.

### Uji Canvas selektif

Pada versi awal sebelum optimasi, 22 Desember 2026, [eksperimen latar judul](backend/VERTICAL_RENDER.md#canvas-eksperimental) membandingkan FFmpeg + ASS dengan jalur yang sama ditambah Canvas 2D lokal. Latar judul menggunakan 13 bingkai RGBA untuk intensitas Seimbang. Seluruh teks tetap memakai ASS. Pilihan harus diaktifkan secara eksplisit.

Pengujian memakai dua rekaman nyata, satu cuplikan 8 detik per sumber, keluaran 1080×1920 pada 30 fps dan satu thread per tahap FFmpeg. Setiap cuplikan dirender empat kali dengan urutan ASS, Canvas, Canvas, ASS. Analisis kamera sudah tersedia untuk keduanya. Semua delapan ekspor lolos pemeriksaan 240 bingkai, durasi, resolusi, AAC, kesamaan SRT serta teks dan waktu grafis. Pengukuran mencakup mulai proses Node dan penulisan SRT. Waktu menunggu RAM dikeluarkan.

| Rekaman dan preset | Waktu ASS → Canvas (dtk) | CPU ASS → Canvas (dtk) | Puncak RSS ASS → Canvas (MiB) |
| --- | --- | --- | --- |
| Podcast · Komedi | 10,44 → 13,91 (+3,47) | 15,14 → 17,95 (+2,80) | 331,74 → 339,38 (+7,64) |
| Gameplay · Gaming | 14,63 → 17,46 (+2,84) | 19,45 → 21,58 (+2,13) | 341,76 → 343,38 (+1,62) |

Tabel menunjukkan median tiap jalur dan median selisih pasangan, dibulatkan terpisah. CPU dan RSS adalah estimasi dengan interval sampel 40 ms. Node sendiri tercatat memakai 0,50–0,81 detik CPU dan puncak 44–48 MiB sebelum FFmpeg bekerja. Prototipe dengan kompresi PNG mencatat 2,41–3,55 detik CPU Node, sehingga versi saat ini memakai berkas RGBA sementara. Beban mesin berfluktuasi. Pada gameplay, selisih waktu tiap pasangan berkisar +0,32 sampai +5,36 detik dan selisih puncak RSS berkisar −7,32 sampai +10,56 MiB.

Uji tambahan menggunakan awal podcast yang sama dengan durasi 60 detik pada 1080p, satu pasangan ASS lalu Canvas. Percobaan ASS yang terputus karena batas waktu dikeluarkan dan pasangan diulang dari awal. Kedua ekspor ulang menghasilkan 1.800 bingkai dengan AAC, SRT dan jadwal grafis yang konsisten.

| Ukuran | FFmpeg + ASS | Dengan Canvas | Selisih |
| --- | ---: | ---: | ---: |
| Waktu render | 73,99 dtk | 81,61 dtk | +7,62 dtk (+10,3%) |
| Detik CPU | 101,61 | 110,52 | +8,91 (+8,8%) |
| Puncak RSS | 350,08 MiB | 350,64 MiB | +0,55 MiB |

Node sendiri memakai sekitar 1,72 detik CPU dan mencapai 49,73 MiB. Selisih puncak gabungan yang kecil tidak menunjukkan biaya RAM Node saat persiapan. Waktu render kedua jalur melebihi durasi klip.

Keputusan sementara adalah mempertahankan ASS sebagai bawaan. Sebelum memperluas pemakaian, ulangi perbandingan dengan urutan terbalik pada klip 60–120 detik dari beberapa sumber dan antrean 10 klip. Nilai keterbacaan pada latar terang dan gelap. Verifikasi cabang ini meliputi 414 tes backend, 66 tes frontend, lint, build dan pemeriksaan UI pada lebar 1366 dan 390 piksel.

### Deteksi teks sumber, kamera Gaming dan konteks · 22 Desember 2026

[Pengaturan render](backend/VERTICAL_RENDER.md#deteksi-teks-sumber-dan-wajah-streamer) mencakup deteksi teks, penanaman paksa dan ekspor tanpa teks tambahan. Antarmuka memilih deteksi secara bawaan. Kamera Vertikal otomatis tanpa efek zoom dapat beralih ke Layar utuh agar kalimat tidak terpotong. Periksa ukuran teks dengan pratinjau. Perintah subtitle eksplisit dan penerapan gaya teks referensi mengutamakan pilihan pengguna.

Perbandingan lokal terhadap `8de9448` memakai empat rekaman, dua podcast dan dua gameplay. Sampel visual diambil pada 1 Hz, 20 rentang masing-masing 15 detik.

- Detektor menandai empat rentang podcast dengan teks dinamis dan melewati label statis. Pemilihan sisi panel atas dinilai di satu waktu per rentang Gaming (6,5 detik). Fokus berada di sudut wajah yang diharapkan pada 2 dari 10 titik sebelumnya dan 10 dari 10 sesudah perubahan. Ini tidak mengukur ketepatan setiap bingkai atau identitas pembicara.
- Median analisis 15 sampel yang sudah didekode naik dari sekitar 1,89 menjadi 2,36 detik per rentang pada pengukuran tunggal. Analisis memakai kembali bingkai kecil. Pengaturan manual dan layar utuh dapat memerlukan analisis tambahan jika deteksi dipilih.
- Empat ekspor nyata masing-masing 9 detik pada 1080 × 1920 memuat 270 bingkai, audio AAC dan SRT terpisah. Pemeriksaan visual mencakup podcast dengan dan tanpa teks sumber serta dua posisi kamera Gaming. Waktu ekspor sekitar 19–32 detik, estimasi puncak RSS tertinggi 375 MiB pada satu thread per tahap.
- Pada 30 rentang yang pernah digunakan, kecocokan sorotan sebelum penempatan visual bergerak dari 27/32 ke 29/32. Pada 10 rentang tambahan dari sumber yang sama tetap 8/10. Acuan berupa daftar kata editorial dari takarir, belum dinilai pengguna. Periksa kreator dan episode baru sebelum mengklaim peningkatan umum.
- Uji lanjutan perlu mencakup subtitle yang muncul sesekali, teks tipis, antarmuka game berubah dan perpindahan webcam selama satu klip.

### Validasi grafis pada rekaman nyata · 22 Desember 2026

- Pada cabang `feat/automated-motion-ass`, acuan `7cdef27`, dua putaran masing-masing 10 render berurutan menggunakan rentang yang sama. Lima klip podcast dan lima gameplay dari empat sumber lokal berdurasi 15 detik per klip. Uji memanggil mesin render langsung melalui pengaturan batch, satu thread per tahap. Sumber berlebar 854–1920 piksel. Kedua putaran memakai grafis aktif.
- Semua 20 MP4 lolos pemeriksaan 1080 × 1920, 30 fps, 450 bingkai, durasi 15 detik dan audio AAC. SRT identik untuk setiap pasangan. Pengukuran hanya mencakup render dan pembuatan SRT. Beban mesin dan cache dapat berbeda antarputaran.

| Ukuran | Sebelum | Sesudah |
| --- | ---: | ---: |
| Total waktu 10 ekspor | 264,30 dtk | 257,91 dtk |
| Median waktu per klip | 27,34 dtk | 24,44 dtk |
| Median estimasi CPU per klip | 35,68 dtk | 35,76 dtk |
| Estimasi puncak RSS tertinggi | 347,11 MiB | 349,20 MiB |
| Kecocokan kata yang tampil dengan acuan pengembangan | 7/10 | 10/10 |
| Grafis di bawah patokan waktu baca | 2/27 | 0/27 |
| Grafis dilewati untuk menjaga ruang | 4 | 3 |

Perencana mengurangi pemilihan kata percakapan umum dan menyesuaikan waktu baca. Di putaran akhir, 10 sorotan tampil pada sembilan klip. Penilaian menggunakan kata acuan yang disusun asisten dari takarir. Dua kelompok pengembangan berisi 20 rentang. Pada 10 rentang tambahan yang disisihkan dari empat video sama, kecocokan sebelum penempatan visual naik dari 4/11 menjadi 6/10, dengan setidaknya satu kecocokan pada 6 dari 10 cuplikan. Validasi kreator baru dan penilaian penonton tetap terbuka.

Tinjauan sampel bingkai menemukan subtitle ganda pada sumber dengan teks tertanam, serta panel atas Gaming yang bisa menampilkan permainan saat wajah streamer kecil. Periksa keduanya di pratinjau. Waktu baca adalah ukuran internal. Pengujian ini belum membuktikan peningkatan kecepatan atau retensi. Saat pengukuran ini, waktu render melebihi durasi klip dan biaya Canvas belum diukur. [Panduan evaluasi lokal](backend/VERTICAL_RENDER.md#evaluasi-rekaman-lokal).

### Grafis otomatis FFmpeg dan ASS · 22 Desember 2026

[Pengaturan dan alur penggunaan](backend/VERTICAL_RENDER.md#grafis-otomatis) mencakup preset lokal, pengaturan per kelompok atau per klip, perencana berbasis transkrip, empat gaya dan animasi teks serta label. Fitur mati secara bawaan. Tidak diperlukan migrasi data, panggilan AI tambahan atau layanan baru.

- Sebanyak 400 tes backend dan 64 tes frontend lulus. Pemeriksaan lain mencakup lint, build dan simulasi Chrome pada lebar 390 dan 1366 piksel. Uji unggah dan pemilihan cepat menggunakan antrean simulasi hingga 10 slot. Uji render nyata mencakup JPEG, sampel MP4, MP4 720p dan 1080p berdurasi 60 detik dengan 1.800 bingkai dan audio AAC, serta pemeriksaan isi SRT.
- [Pembandingan terpisah](backend/VERTICAL_RENDER.md#pengukuran-grafis) pada sumber sintetis 12 detik, satu thread per tahap, tiga pasangan 720p. Median waktu tunggu 9,73 detik untuk kedua mode. Estimasi median CPU naik dari 12,58 ke 13,44 detik dan estimasi median puncak RSS dari 229,73 ke 235,25 MiB untuk Komedi dengan tiga grafis. Angka ini hanya berlaku untuk mesin dan contoh tersebut.
- Pada tahap awal, Canvas ditunda. Sebelum mempertimbangkan lapisan tambahan, ukur pada rekaman podcast dan gameplay nyata dengan gerak kamera, resolusi 1080p serta beberapa klip berurutan. Nilai apakah tambahan visual sepadan dengan waktu tunggu dan memori. Periksa keterbacaan judul, ketepatan sorotan dan wajah kecil. Tidak ada klaim peningkatan retensi.

Nama cabang dan angka di atas adalah catatan pada tanggal tersebut. Periksa Git untuk perubahan sesudahnya. Dokumen ini merangkum kode dan keputusan yang dapat ditelusuri. Riwayat percakapan akun lama, media dan kredensial pribadi tidak diperlukan untuk membaca panduan.

### Jika hanya berganti akun Codex di komputer yang sama

Buka kembali folder `ai-youtube-clipper` di VS Code. Di Git Bash dari akar proyek, periksa keadaan lokal sebelum mengubah apa pun.

```bash
git status -sb
git branch --show-current
git log -5 --oneline
git log --reverse --oneline
```

Gunakan folder yang sama agar basis data dan jalur media tetap tersedia. Akses baca folder lokal dan izin tulis GitHub terpisah. Verifikasi koneksi GitHub bila perlu mengirim perubahan. Jangan menimpa file lokal dengan clone baru di atas folder lama. Jika ada perubahan pengguna di cabang lain, tinjau dulu sebelum berpindah cabang.

### Jika membuat salinan baru

Jalankan dari direktori induk yang belum memiliki folder tujuan. Pastikan akun GitHub dapat mengakses repositori.

```bash
git clone --branch feat/social-oauth-calendar-insights https://github.com/FanFauzi/ai-youtube-clipper.git
cd ai-youtube-clipper
git log -5 --oneline
git merge-base --is-ancestor 92aa743 HEAD && echo "Perbaikan durasi tersedia"
```

Clone berisi kode dan dokumentasi. Untuk memindahkan proyek video yang sudah ada, baca [data dan pemulihan](#data-dan-pemulihan) sebelum menyalakan layanan.

### Pesan awal yang bisa ditempel di sesi baru

> Lanjutkan Clipforge dalam bahasa Indonesia. Baca AGENTS.md, PROJECT_PROGRESS.md dan ROADMAP.md. Periksa git status, cabang serta commit terbaru dan cocokkan dengan kode aktual. Pertahankan data lokal dan perubahan pengguna. Prioritaskan pemrosesan ringan, konteks humor dan durasi tepat. Ringkas progres serta risiko sebelum mengerjakan tugas yang saya berikan. Jangan mengunggah konten atau membagikan rahasia.

## Menjalankan dari Git Bash di Windows

Perintah berikut memakai Python 3.12 dan Node.js pada Windows. Versi yang terdeteksi saat serah terima adalah Python 3.12.10, Node 24.12.0, npm 11.10.1, FFmpeg dan FFprobe 9.0.2, Faster-Whisper 1.2.1, PyAV 18.1.1 serta yt-dlp 2026.12.12. Ini catatan lingkungan uji. Batas paket ada di [requirements.txt](backend/requirements.txt) dan [package.json](frontend/package.json).

**Persiapan sekali pada instalasi baru.** Lewati tahap instalasi bila lingkungan lama sudah berfungsi. Pastikan Node tersedia juga dari terminal backend untuk impor YouTube. FFmpeg memerlukan encoder H.264, AAC dan filter subtitle. Gunakan [panduan instalasi Windows](README.md#instal-ffmpeg-di-windows) bila belum ada.

```bash
py -3.12 --version
node --version
npm --version
ffmpeg -version
ffprobe -version

cd backend
py -3.12 -m venv .venv312
source .venv312/Scripts/activate
python -m pip install -r requirements.txt
python -m pip check
if [ ! -e .env ]; then cp .env.example .env; fi
cd ../frontend
npm ci
cd ..
```

Jika peluncur `py` tidak ada, gunakan `python` yang sudah diperiksa versinya. `npm ci` memasang ulang dependensi sesuai lockfile. Perintah aktivasi di bawah memakai nama lingkungan pada komputer pengembangan. Jika instalasi PowerShell Anda memakai `.venv`, sesuaikan nama tersebut.

**Terminal 1** dari akar proyek, untuk satu proses backend. Periksa jadwal kiriman sebelum memulai layanan dari basis data lama. Proses ini juga menjalankan pekerja pengiriman sosial.

```bash
cd backend
source .venv312/Scripts/activate
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

**Terminal 2** dari akar proyek, untuk React dan Vite.

```bash
cd frontend
VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev -- --host localhost --port 5173 --strictPort
```

Gunakan [dashboard](http://localhost:5173/), [media sosial](http://localhost:5173/#social) dan [dokumentasi API](http://127.0.0.1:8000/docs). Jika port sudah terpakai, periksa proses lama. Satu basis data memakai satu proses Uvicorn. Jangan membuka server lokal ke internet.

**Terminal 3** untuk mengecek layanan tanpa membuat proyek.

```bash
curl -fsS http://127.0.0.1:8000/health
curl -fsS -o /dev/null -w '%{http_code}\n' http://localhost:5173/
```

Hasil yang diharapkan adalah `{"status":"ok"}` dan HTTP 200. Gunakan Ctrl+C setelah pekerjaan aktif selesai atau dijeda. Antrean dan jadwal membutuhkan backend aktif. Model Whisper dapat diunduh ketika pertama kali diperlukan.

## Peta sistem

| Area | Berkas utama | Perilaku dan batas |
|---|---|---|
| Dashboard | `frontend/src/App.jsx`, `ProjectLibrary.jsx`, `projectWorkspace.js`, `VideoLink.jsx`, `AutoClips.jsx` | Proyek, unggahan, tautan, transkripsi dan navigasi berbasis hash. Vite membaca `VITE_API_BASE_URL` tanpa akhiran `/api/v1`. |
| API dan data | `backend/main.py`, `database_models.py`, `video_service.py` | FastAPI, SQLAlchemy, SQLite, pembuatan tabel dan penambahan kolom saat mulai. Validasi FFprobe, 500 MiB dan 7.200 detik per sumber. |
| Impor | `video_links.py`, `link_import.py` | YouTube publik dan tautan HTTPS langsung. Periksa asal dan batas berkas. Impor cepat dapat menyalin sumber lokal yang cocok atau mengunduh hingga 480p, 720p atau 1080p. [Panduan](backend/VIDEO_LINKS.md). |
| Pencarian cepat | `QuickMoments.jsx`, `quick_clips.py`, `humor_hooks.py` | Takarir atau SRT → kandidat → pilihan → impor → render. Tidak menjalankan Whisper, Ollama, analisis multimodal penuh atau perbaikan render otomatis. [Panduan](backend/QUICK_CLIPS.md). |
| Antrean | `job_queue.py`, `worker_limits.py`, `JobQueue.jsx` | Satu pekerjaan media aktif, pengaturan 1–4 thread dan cadangan RAM. [Antrean](backend/JOB_QUEUE.md) dan [pemulihan transkripsi](backend/TRANSCRIPTION_RESUME.md). |
| Transkripsi | `transcription_service.py`, `language_routing.py`, `transcription_checkpoint.py` | Faster-Whisper CPU INT8, model `small` bawaan. Jalur adaptif ID/EN, pilihan pemeriksaan dua bahasa, jeda dan lanjut. [Hasil uji](backend/ADAPTIVE_LANGUAGE.md). |
| Koreksi | `dialogue_review.py`, `dialogue_asr.py`, `adaptive_vocabulary.py` | [Pratinjau dan koreksi dialog](backend/DIALOGUE_REVIEW.md) termasuk bahasa percakapan, Jawa dan Sunda. [Kamus](backend/ADAPTIVE_VOCABULARY.md) belajar dari suntingan yang dipilih. |
| Seleksi standar | `auto_clips.py`, `batch_render.py`, `highlights.py`, `moments.py`, `story.py` | [Otomatis](backend/AUTO_CLIPS.md) hingga 10 klip atau [manual](backend/HIGHLIGHTS.md) hingga 5 kandidat, durasi 20–60 detik. [Sinyal audiovisual](backend/MULTIMODAL.md) dan [alur cerita](backend/STORY.md), dengan bantuan Qwen opsional. |
| Ekspor | `vertical.py`, `subtitles.py`, `VerticalEditor.jsx` | [MP4 vertikal](backend/VERTICAL_RENDER.md) 720 × 1280 atau 1080 × 1920, 30 fps, H.264 dan audio AAC bila tersedia. [Subtitle](backend/SUBTITLES.md) SRT/VTT, gaya bersih, pop atau sorot kata. |
| Peninjauan | `clip_quality.py`, `refinement.py`, `ClipQuality.jsx` | [Kualitas render](backend/CLIP_QUALITY.md) dinilai terpisah dari skor kandidat. [Perbaikan selektif](backend/REFINEMENT.md) untuk jalur otomatis bila dipilih. |
| Unggahan | `upload_prep.py`, `PrepareUpload.jsx`, `UploadDetails.jsx`, `uploadCopy.js` | Draf per hasil render, judul, deskripsi, tag, kredit, sampul JPG 1080 × 1920 dan ZIP yang disusun di browser. [Panduan](README.md#siapkan-unggahan). |
| Media sosial | `social.py`, `social_platforms.py`, `social_oauth.py`, `social_insights.py`, `SocialPage.jsx`, `SocialLogin.jsx`, `SocialReports.jsx` | Draf, pengiriman per tujuan, OAuth, pemeliharaan token, kalender dan statistik. [Panduan](README.md#media-sosial). |

Berkas Python pada tabel berada di `backend/` dan komponen JSX di `frontend/src/`. Rute aktual ada di `main.py` dan `social.py`. Untuk kontrak lengkap lihat `/openapi.json` saat backend berjalan.

### Alur cepat dan bug durasi yang sudah ditangani

1. `POST /api/v1/moments/preview` menerima `source_url`, `seconds`, `start`, `end`, `topic`, `hook`, `duration_mode` dan `srt` opsional. Waktu API dalam detik. SRT UTF-8 hingga 1 MB memakai garis waktu sumber dan bisa dicari tanpa jaringan. Catatan dalam kurung berdurasi nol dilewati. Rentang pencarian berhenti pada akhir takarir terakhir.
2. Antarmuka memakai `hook=auto`. Kata seperti “lucu” mengaktifkan fokus humor. API tanpa `hook` memakai `general`. Humor mencari reaksi lalu menelusuri pengantar. Kata kunci khusus dapat membatasi topik. Target tepat mempertahankan durasi walau dialog berlanjut. Fleksibel mempertahankan batas percakapan bila memungkinkan.
3. Hasil berisi tiket sementara dan hingga 30 kandidat. Cache berada di memori, maksimum 12 sesi selama 15 menit. Bila server dimulai ulang atau tiket kedaluwarsa, cari kembali. Pratinjau belum membuat proyek. ID klip berasal dari batas awal dan akhir dalam milidetik.
4. `POST /api/v1/projects` dengan `import_video=true` atau `POST /api/v1/projects/{id}/import` untuk proyek kosong mengirim pilihan `quick` berisi tiket, ID dan opsi. Jangan gabungkan `quick` dengan `automatic`. Server memeriksa sumber dan pilihan, menyimpan rencana dalam antrean lalu menjadwalkan hingga 10 render. Pencarian rentang belum membatasi byte unduhan baru.
5. `GET /api/v1/queue` menampilkan status. Tinjau MP4, audio, SRT dan laporan kualitas. Pada klip cepat, waktu tersimpan di `moment_analysis` dan pilihan mengacu pada revisi media. Mengulang render pilihan lama tetap mempertahankan rentangnya. Untuk mengubah durasi, ulangi pencarian.

## Riwayat pengembangan

Commit di bawah adalah penanda perubahan terpilih. Gunakan `git show --stat <hash>` untuk melihat berkas terkait atau `git log --oneline -- backend/quick_clips.py` untuk menelusuri satu modul.

| Desember 2026 | Commit acuan | Hasil dan keputusan |
|---|---|---|
| 9 | `e316638`, `1cad8c3`, `82ea213`, `9556382`, `dd32087` | Inisialisasi, dashboard, API proyek, konfigurasi lokal, unggah dan validasi media, transkripsi latar serta pembersihan transkrip lama saat sumber berganti. |
| 10 | `3b7f76e`, `8516717`, `b6f30dc` | Batas PyAV di bawah 19, pengaturan Indonesia, transkripsi ulang dan pembandingan kandidat ID/EN. |
| 13 | `029ae32`, `bdb4219`, `768ac05`, `1b5e764` | Evaluasi FLEURS, pemilihan per segmen, Fokus Streamer opsional dan pengujian tumpang tindih. |
| 14 | `3a33fd1`, `5f5df80`, `ef2849f`, `cffbcbb` | Ekstraksi berbasis contoh suara, contoh utuh lintas kreator, pemilih adaptif dan observasi biaya tanpa mengganti transkrip pengguna. |
| 15 | `29f52e9`, `1a667bc`, `9e9f6e7`, `8a03fc0` | Perlindungan kata di batas, konteks gaming, deteksi risiko dan pengulangan abnormal. |
| 15 | `983beda`, `ff8e72e`, `e10b156`, `ddfe1f5` | Koreksi lokal terbatas, pergantian pembicara dan validasi alami. Perluasan konteks dapat memasukkan suara orang lain. Aktivasi umum ditunda. |
| 16 | `e7f59d8`, `f69576c`, `a5541b3`, `1049e11` | Audit artefak, celah dialog, tinjauan regional dan kamus adaptif. |
| 16 | `7754a61`, `14cf738`, `349223f`, `e7a0cc3` | Highlight tersimpan, subtitle tersinkron, render vertikal, [pengukuran CPU dan RAM](backend/STREAMER_E2E.md). |
| 16 | `fd8a623`, `ccfcc6e`, `4d3ecc1`, `f592b93`, `b4f7d0f` | Rute bahasa adaptif, checkpoint, antrean lokal, otomatisasi dan analisis multimodal. |
| 17 | `4d84123`, `f7e4e13`, `a493f41`, `e83e088` | Alur cerita, penilaian hasil, perbaikan selektif dan impor tautan. |
| 17 | `353144a`, `65ac2cb`, `344b1fe` | Draf unggahan, thumbnail, ZIP, media sosial, penjadwalan, OAuth, kalender dan statistik. |
| 17 | `af50e2f`, `0b06deb`, `61e25cf`, `6d8a5ef` | Izin Facebook bertahap, penautan Halaman serta penampilan status akses setelah memuat ulang. |
| 18 | `f51482c`, `9038feb`, `df9b03c` | Pencarian takarir, penggunaan ulang video, penanganan catatan SRT nol detik dan pemeringkatan humor. |
| 19 | `92aa743` | Perbaikan durasi tepat pada jalur cepat. Pilihan fleksibel tetap tersedia. |
| 19 | `4d7c995` | [AI Highlight Discovery](backend/QUICK_CLIPS.md#meninjau-lima-kandidat-teratas) menambah opsi `refine_hooks`, kutipan dan pemutar lokal lima detik serta penilaian di peramban. Penilaian hanya berpengaruh bila diminta pada pencarian berikutnya untuk video dan batas klip yang sama. |
| 19 | `45cdb00` | Tiga preset subtitle, lima font, warna teks dan sorotan, posisi vertikal dan batas baris. Hingga 12 template tersimpan di peramban melalui `clipforge.subtitleTemplates.v1`. Pekerjaan antrean memakai salinan setelan. Pilih **Bawaan** untuk memulihkan gaya lama. |
| 19 | `574c9b6` | [Antrean render](backend/JOB_QUEUE.md) untuk 1–10 klip. Pilihan cepat menyimpan gaya berdasarkan ID rentang dan seleksi otomatis menggunakan nomor awal. Mode hemat membatasi satu thread per tahap render. Pengulangan mempertahankan ID dan memeriksa revisi sumber. |
| 19 | `9b31b2a` | Pilihan 1080p pada empat tata letak. Batas unduhan cepat terpisah. Pelacakan memisahkan adegan dan menyaring lonjakan deteksi. Titik fokus manual tersimpan pada pekerjaan render. |
| 19 | `c9d30c5` | `clip_effects.py` dan `ClipEffects.jsx` menyediakan efek pilihan dengan waktu relatif klip. Semua efek awalnya mati. Jalur kelompok memakai `render_plan.effects`. Editor menyimpan `effects` pada pengaturan render. |
| 19 | `5188c79` | `upload_copy.py` memproses takarir hasil render secara lokal. `PrepareUpload.jsx` menyediakan pratinjau saran, penerapan judul atau empat isian, urungkan, dan pemeriksaan duplikasi. Saran menggunakan aturan teks tanpa menjalankan ulang Whisper. |
| 19 | `22a179c` | `editorCommands.js` membaca perintah di peramban. `CommandEditor.jsx` menampilkan usulan dan `VerticalEditor.jsx` memakai rute pratinjau yang sama dengan kontrol manual. Perubahan berlaku per klip dengan satu langkah urungkan. |
| 19 | `57e5d01` | `QuickMoments.jsx` membedakan durasi tetap dari fleksibel. `quick_clips.py` dan `job_queue.py` memeriksa rentang, sedangkan `vertical.py` memeriksa durasi dan jumlah bingkai keluaran tetap. |
| 19 | `382756c` | `MotionGraphics.jsx` mengatur grafis per klip. `motion_graphics.py` menyusun posisi dan waktu dari transkrip serta sampel wajah. `vertical.py` memakai satu lapisan ASS bersama subtitle untuk pratinjau dan ekspor. |
| 20 | `a159e65` | `reference_style.py` mengukur sampel pendek. `ReferenceStyle.jsx` dan `stylePresets.js` mengelola usulan, pratinjau dan penyimpanan lokal. Tempo diterapkan pada subtitle tertanam dan zoom otomatis. |
| 20 | `d98ab69` | `social.py` mengaitkan pengukuran dengan versi ekspor. `hook_performance.py` menghitung selisih per sinyal. `PerformanceRanking.jsx` dan `performanceOrder.js` menampilkan usulan terbatas dan mempertahankan pilihan klip. |
| 21 | `42474f7` | Validasi lintas episode di Statistik, profil pembuka versi 2, penggunaan ulang token dan hasil pencarian cepat, pemuatan halaman sosial sesuai kebutuhan dan pengurangan permintaan saat render. |
| 22 | `17aeed6` | [Pratinjau akhir klip](backend/QUICK_CLIPS.md) memakai pemutar lokal yang sama dengan pembuka. Penilaian memperhatikan jarak potongan ke batas takarir dan mengabaikan kata kunci yang tampil terlalu singkat pada kelompok terakhir. |
| 23 | `3c08d62` | Audio lima kandidat teratas dan saran jeda lokal, penyuntingan waktu, pergeseran subtitle dan impor rentang opsional. Gaya referensi mengenali ekspor lokal yang identik. Statistik merinci jumlah sumber per metrik dan kapan memeriksa lagi. |
| 24 | `e3680ca` | [Uji lanjutan Humor](backend/QUICK_CLIPS.md#uji-kontras-dialog-dan-durasi-tepat) membandingkan versi penyempurnaan sebelumnya dengan konteks 60 detik yang lebih panjang dan usulan kontras tanpa tawa. Tetap periksa batas takarir dan kelucuan secara manual. |
| 25 | `52009b7` | Waktu kata dari takarir otomatis untuk batas kalimat, cache terpisah menurut pengaturan dan perbandingan visual lima font. [Hasil pengujian](backend/VALIDATION_2026_12_20.md#uji-lanjutan-kalimat-dan-font) mencakup klip satu menit serta sampel di luar ekspor Clipforge. |

## Transkripsi dan eksperimen

| Area | Status dan bukti |
|---|---|
| Bilingual | [Seleksi ID/EN](backend/BILINGUAL_COMPARISON.md) per segmen dan [rute adaptif](backend/ADAPTIVE_LANGUAGE.md) aktif pada jalur standar. Dalam enam kasus beracuan lengkap, WER kedua mode 13/95 atau 13,68%. Pada delapan kasus pengukuran CPU turun dari 464,19 ke 231,39 detik. Dua kasus dengan acuan hanya satu penutur dikeluarkan dari total WER. Sampel kecil. |
| Fokus Streamer | [Mode uji](backend/STREAMER_FOCUS.md) menggunakan `backend/.venv-diarization` terpisah dan model lokal. [Evaluasi awal](backend/DIARIZATION_WER.md) membahas atribusi penutur. Pilihan terakhir yang berhasil menjadi transkrip aktif. Gunakan mode standar untuk mempertahankan dialog banyak pembicara. |
| Pemisahan suara | [Pemisahan](backend/OVERLAP_SEPARATION.md), [ekstraksi target](backend/TARGET_SPEAKER_EXTRACTION.md), [contoh suara 3–10 detik](backend/CONTINUOUS_SPEAKER_SAMPLES.md) dan [satu dekode](backend/SINGLE_PASS_FOCUS.md) adalah eksperimen. Hasil campuran terkontrol tidak menjamin hasil serupa pada gameplay asli. |
| Pemilihan transkrip | [Pemilih adaptif](backend/ADAPTIVE_TRANSCRIPT_SELECTION.md) dan [evaluasi tambahan](backend/FOCUS_ADAPTIVE_VALIDATION.md) menguji akurasi dan biaya. Observasi opsional `FOCUS_ADAPTIVE_SHADOW` tidak mengganti teks. [Kosakata gaming](backend/GAMING_CONTEXT.md), [dekode ulang](backend/SMART_RETRY.md) dan [pemulihan celah](backend/GAP_RECOVERY.md) juga opsional. |
| Halusinasi | [Detektor](backend/WHISPER_HALLUCINATIONS.md), [koreksi lokal](backend/LOCAL_REPAIR.md), [konteks penutur](backend/CROSS_TURN.md), [dialog alami](backend/NATURAL_DIALOGUE.md) dan [artefak](backend/DIALOGUE_ARTIFACTS.md). Pada pengujian alami yang dilaporkan tidak ada koreksi diterima oleh pemilih konteks. Prioritaskan perlindungan kata asli. |

Skrip riset berada di `backend/storage/experiments/`. Sebagian skrip dilacak Git, sedangkan data, model, keluaran dan skrip lokal lain dapat berbeda antar mesin. Jangan menghapus seluruh direktori saat membersihkan hasil. Berkas acuan harus memisahkan teks manusia, takarir otomatis, bahasa trek audio, label penutur dan waktu.

## Konfigurasi dan layanan sosial

Gunakan [nama variabel contoh](backend/.env.example). Nilai efektif dapat berasal dari variabel proses. Periksa status melalui antarmuka tanpa menampilkan nilai rahasia. Perubahan konfigurasi umum membutuhkan restart. ID dan rahasia klien OAuth dibaca kembali saat memulai login.

| Kelompok | Pengaturan dan keputusan |
|---|---|
| Server | `DATABASE_URL` bawaan `sqlite:///./database/app.db` relatif terhadap direktori kerja, `FRONTEND_ORIGIN` bawaan `http://localhost:5173`. Tentukan host dan port melalui perintah Uvicorn. |
| Beban CPU | Pengaturan antrean di UI, `WHISPER_MODEL_SIZE` untuk model transkripsi standar. `CLIP_CONTEXT_AI=0` mematikan permintaan konteks otomatis. Qwen melalui Ollama dan model tambahan dari `media_models.py` bersifat opsional. |
| Fokus | Periksa `FOCUS_LONG_CONTEXT`, `FOCUS_GAMING_HINTS`, `FOCUS_SMART_RETRY`, `FOCUS_GAP_RECOVERY`, `FOCUS_LOCAL_REPAIR` dan `FOCUS_ADAPTIVE_SHADOW` bila hasil antar mesin berbeda. `FOCUS_CROSS_TURN` bawaan `off`. Mode `pilot` memakai daftar `FOCUS_CROSS_TURN_PROJECTS`. |
| OAuth | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET`, `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET`. Pasang hanya untuk tujuan yang dipakai. `SOCIAL_TOKEN_KEY` diperlukan untuk memulihkan token OAuth tersimpan. |

Buka [Media sosial](http://localhost:5173/#social) melalui `localhost`, pilih **Akun** lalu kartu platform dan gunakan **Hubungkan Akun**. Callback proyek adalah `http://localhost:5173/oauth.html`. Membuka alamat itu secara langsung hanya menunjukkan kesiapan konfigurasi. Aktifkan pop-up dan selesaikan pemilihan akun di tab aplikasi. Detail izin yang diminta kode ada di [README](README.md#konfigurasi-oauth) dan `social_platforms.py`.

- **Facebook.** Tautkan Halaman saja untuk draf. Terbitkan Reels menambahkan akses baca keterlibatan dan kelola postingan. Reels dan statistik meminta izin tambahan. Jika muncul Invalid Scopes, periksa izin pada aplikasi Meta, pilih tingkat yang tersedia dan hubungkan ulang. Setelah memilih Halaman, daftar pilihan memang ditutup. Periksa nama Halaman dan hak akses aktual. Status tertaut saja tidak menjamin pengiriman atau statistik.
- **YouTube.** Periksa channel, penonton, visibilitas dan status pemrosesan. **TikTok.** Alur saat ini mengirim ke kotak masuk kreator. Pengguna menyelesaikan penerbitan di TikTok.
- **Penjadwalan.** Draf, jadwal dan pengiriman mempunyai konsekuensi berbeda. Kalender mengikuti waktu lokal browser. Saat restart, hanya jadwal mendatang dengan identitas OAuth yang dipulihkan dan cocok yang dapat dilanjutkan. Bila pengiriman berstatus `uncertain`, periksa tujuan sebelum mencoba lagi. Hapus lokal tidak menghapus kiriman platform.
- **Batas validasi.** Implementasi kode dan pengujian simulasi belum memastikan status aplikasi developer, izin akun saat ini atau keberhasilan unggah nyata. Tidak diperlukan pengiriman publik untuk memverifikasi serah terima ini.

## Data dan pemulihan

| Lokasi | Isi dan perlakuan |
|---|---|
| `backend/database/` | SQLite bawaan `app.db` dengan metadata proyek, antrean, pengaturan, checkpoint, pilihan, kamus, draf, jadwal dan kredensial OAuth bila disimpan. Bila `DATABASE_URL` diubah, gunakan lokasi aktual. |
| `backend/storage/projects/<id>/` | Video, `transcript.json`, `transcript_streamer.json` bila ada, serta `exports/` berisi MP4 dan SRT. Berkas proyek dapat hilang saat sumber diganti atau proyek dihapus. |
| `backend/storage/projects/social-<id>/` | Salinan video yang dipilih langsung untuk postingan. Postingan dari render mengacu ke hasil proyek. |
| `backend/.env` dan kunci | Simpan terpisah dari basis data di tempat privat. Jangan mengganti `SOCIAL_TOKEN_KEY` bila ingin memulihkan koneksi lama. Token manual bersifat sementara. |
| Model, cache dan lingkungan | Instal ulang lingkungan virtual dan dependensi pada mesin baru. Siapkan kembali model yang dibutuhkan. Cadangkan SRT pribadi di luar repo bila diperlukan. |

**Urutan pindah komputer**

1. Periksa pekerjaan aktif dan jadwal. Selesaikan atau jeda pekerjaan yang mendukung jeda. Ekspor paket penting. Hentikan backend sebelum menyalin SQLite dan folder media secara konsisten.
2. Salin basis data aktual beserta folder media ke lokasi privat. Simpan konfigurasi dan kunci secara terpisah. Pertahankan cadangan asli tanpa perubahan. Jangan lampirkan rahasia ke percakapan atau repositori.
3. Pada mesin baru, pulihkan ke salinan kerja. Periksa jalur absolut yang tersimpan, khususnya `projects.video_path` dan `projects.transcript_path`. Gunakan struktur lokasi yang sama bila memungkinkan. Jika berbeda, uji pemetaan jalur pada salinan sebelum mengubah basis data utama.
4. Uji pemulihan di lingkungan terisolasi tanpa pengiriman eksternal. Hindari menyalakan dua backend dengan akun dan jadwal yang sama. Periksa proyek, transkrip aktif, hasil render dan draf. Tinjau ulang jadwal dan akun sebelum melanjutkan pengiriman. Jangan menimpa cadangan awal dengan basis data hasil uji.

## Verifikasi

### Perombakan navigasi proyek pada 21 Desember 2026

Halaman utama hanya memuat daftar dan filter proyek. `#new` serta tab Sumber memakai satu formulir untuk tautan dan unggahan lokal. Pembuatan dari file memanggil API pembuatan draf lalu API unggah. Jika unggahan gagal, buka kembali draf yang sudah dibuat. **Buat klip** dan **Transkrip** mengelompokkan pengaturan yang sebelumnya muncul di setiap kartu. **Hasil** menyatukan batch dan render manual. `#queue` menyediakan kontrol antrean dan tautan langsung `#project/{id}/render/{id_render}`. **Uji pembuka** ada di `#review`. API, penyimpanan proyek, pemeringkatan dan fitur Media sosial tetap sama.

Sebanyak 376 tes backend dengan SQLite terisolasi, 44 tes frontend, ESLint dan build Vite lulus. Chrome pada lebar 1366 dan 390 piksel memeriksa pencarian, impor cepat tepat 60 detik, draf, unggahan, perpindahan tab, pilihan batch, tautan riwayat, evaluasi dan kesamaan empat kolom unggahan dengan Media sosial. Simulasi mencakup pemulihan setelah gagal unggah dan impor Whisper dari draf lama. Pemeriksaan baca saja pada aplikasi lokal menemukan 3 proyek dan tautan ke 18 dari 18 hasil render di kedua ukuran layar. Pengujian ini tidak mengirim postingan atau merender ulang video pengguna.

### Validasi lintas episode pada 21 Desember 2026

**Status bukti pengguna.** Belum tersedia laporan pengguna dengan episode independen yang dapat dikonfirmasi pada sesi ini. Jangan menganggap hasil uji simulasi sebagai peningkatan akurasi. Algoritma dan pilihan render tidak berubah.

[Prosedur](backend/QUICK_CLIPS.md#validasi-pembuka-lintas-episode) memakai penandaan sebelum pencarian, pemeriksaan jawaban, pengelompokan setelan dan satu laporan per episode dalam tiap kelompok. Laporan lama memerlukan ID video dan konfirmasi manual. Lihat `frontend/src/EpisodeValidation.jsx` dan `episodeEvaluation.js`. Jalankan `(cd frontend && node --test tests/episodeEvaluation.test.mjs)` di Git Bash untuk mengulang uji logika. Tidak perlu memulai layanan tambahan.

Sebanyak 41 tes frontend, ESLint dan build Vite lulus. Chrome dengan data sintetis di lebar 1366 dan 390 piksel memeriksa penandaan, ekspor, pembacaan laporan lama, duplikat, berkas rusak, pembersihan panel dan pengiriman simulasi dengan tiket awal. Dua episode sintetis dengan tiga rentang unik masing-masing tetap menghasilkan enam rentang setelah duplikat dibuang. Rekap yang diunduh tidak menyertakan ID atau kode episode.

### Uji pembuka pada 21 Desember 2026

Pencarian cepat menyediakan perbandingan Umum dan Humor tanpa menampilkan asal atau skor sampel. `frontend/src/reviewSamples.js` mengacak rentang unik dari lima teratas per fokus. `HookReview.jsx` menampilkan dialog, pemutar lokal, empat kriteria, rekap dan unduhan JSON. Peringkat awal dibekukan sebelum penyesuaian pribadi. Hanya hasil utama yang dapat dipilih untuk render. Lihat [prosedur uji](backend/QUICK_CLIPS.md#uji-pembuka-tanpa-skor).

Sebanyak 376 tes backend dan 36 tes frontend lulus, termasuk `reviewSamples.test.mjs`. ESLint dan build Vite lulus. Di Chrome dengan API simulasi pada lebar 1366 dan 390 piksel, dua daftar masing-masing berisi dua interval dengan satu interval bersama menghasilkan tiga sampel. Uji memeriksa navigasi kembali, penyembunyian peringkat, rekap, berkas JSON, tiket utama dan ID milidetik saat impor simulasi.

Pengukuran lokal memakai SRT sintetis 30 menit dengan 480 blok dialog, 16 blok per menit termasuk pertanyaan, jawaban, tanda tawa, pergantian topik dan 12 blok teks pembeda. Jalankan `quick_clips.preview` dengan target 60 detik tanpa penyempurnaan, pertama Umum lalu Humor. Variasikan teks setiap pasangan agar hanya takarir yang tersimpan. Setelah satu pemanasan, median lima panggilan kedua pada mode Tepat mencapai 156,25 ms CPU dan 193,10 ms waktu berlalu. Mode Fleksibel mencapai 109,38 ms CPU dan 127,77 ms waktu berlalu. Pengukuran memakai `time.process_time` dan `time.perf_counter` selama pengujian lain berjalan. Angka tidak mencakup HTTP, putar media, unduh atau render. Belum ada penilaian manusia pada episode independen untuk fitur ini. Pertahankan perbandingan opsional.

### Uji prioritas utama pada 20 Desember 2026

Lihat [laporan lanjutan tentang humor, font dan publikasi](backend/VALIDATION_2026_12_20.md). Penilaian takarir dipisahkan dari respons penonton, dan pengenalan font visual dipisahkan dari pemulihan konfigurasi ekspor yang identik.

Sebanyak 362 tes backend lulus dalam 111,181 detik dengan SQLite terisolasi. Sebanyak 28 tes frontend, ESLint dan build Vite lulus. Untuk pengujian khusus gunakan `test_timing_import.py` dan `momentRatings.test.mjs`. Chrome dengan API simulasi memeriksa lebar 1366 dan 390 piksel, urutan audio, durasi terkunci, ID setelah suntingan serta pengiriman pilihan rentang. Pemutar membaca waktu WebVTT 5,210 detik untuk awal 5,200 detik dan penundaan 10 ms.

| Pengukuran | Hasil dan batas kesimpulan |
|---|---|
| Empat sumber lokal, Umum dan Humor dengan penyempurnaan, maksimal lima kandidat per pencarian | Dari 39 kandidat, 18 mendapat usulan pergeseran. Semua tetap 60 detik. Median waktu 0,231 detik dan CPU proses 0,156 detik per kandidat. Median energi RMS ternormalisasi sekitar 78 batas sepanjang 120 ms turun dari 0,070 menjadi 0,016. Ukuran ini juga dipakai untuk memilih batas. Perlu penilaian terpisah atas kata yang terpotong, humor dan retensi. |
| Satu video YouTube 1.074 detik, batas 480p, pilihan 45–60, 60–75 dan 190–205 detik | Dua bagian tersimpan. Pengambilan parsial 17,25 detik, muatan media 13.631.488 byte dibanding ukuran trek penuh 109.467.384 byte dari metadata. Pengurangan sekitar 87,5% berlaku untuk muatan media contoh ini. Waktu unduh penuh dan lalu lintas metadata tidak dibandingkan. |
| Dua interval dari masing-masing empat video lokal | Bingkai abu-abu dua detik setelah awal cocok pada 8 dari 8 perbandingan. Sampel audio memiliki selisih kecil. Ekspor terpisah 1080 × 1920 menghasilkan 1.800 bingkai dan audio 60 detik. SRT berisi 20 takarir uji dengan awal pertama 00:00:00,240 setelah pergeseran +240 ms. |
| Antrean 10 klip × 15 detik per mode, satu sumber nyata, takarir sintetis dan pembaca lokal pengganti jaringan | Hemat satu utas 208,17 detik dan puncak 347 MiB. Normal dua utas 139,81 detik dan 268 MiB. Seluruh 20 ekspor memiliki 450 bingkai, audio dan SRT dalam durasi. RSS gabungan proses dan anak diambil tiap 350 ms. Satu putaran per mode, hemat lebih dulu. Belum ada bukti penghematan RAM. Ulangi dengan urutan bergantian. |
| Gaya referensi 22 ekspor lokal 1080p bergaya karaoke | Estimasi gambar mengenali gaya pada 20 video, posisi dalam satu poin persentase pada 22 video dan font pada 2 video. Dengan berkas identik dan pengaturan asli, 22 dari 22 cocok untuk gaya, font dan posisi. Ini mengukur pemulihan pengaturan lokal. Akurasi video luar masih perlu diuji. |

Data publikasi yang diperiksa belum memenuhi syarat usia, tayangan dan jumlah sumber. Pertahankan pembanding sebagai opsi. Gunakan beberapa episode baru, sisihkan episode uji dan periksa metrik penonton sesuai [prosedur validasi](backend/HOOK_PERFORMANCE.md#uji-skor-hook).

**Dijalankan ulang saat serah terima, 19 Desember 2026.** Git Bash mengenali lingkungan Python 3.12.10. `pip check` lulus, 302 tes backend lulus dalam 61,956 detik dengan basis data pengujian di memori, ESLint lulus dan Vite berhasil membangun frontend. Layanan lokal merespons `/health` dengan status `ok` dan halaman Vite mengembalikan HTTP 200. Hasil ini memakai lingkungan yang sudah terpasang. Instalasi ulang dari nol, pemulihan ke komputer baru, dan publikasi nyata belum diuji dalam tahap dokumentasi ini.

**Uji Discovery pada 19 Desember 2026.** Sebanyak 305 tes backend dan 2 tes penilaian frontend lulus. ESLint dan build Vite lulus. Chrome memeriksa SRT podcast, urutan berdasarkan penilaian, penghapusan, tampilan 390 piksel, 30 kandidat, batas 10 pilihan dan pemutaran lokal. Sumber sintetis 25 fps dengan awal klip 123 ms menghasilkan MP4 720 × 1280 dengan video, audio dan batas SRT sesuai 15, 30 dan 60 detik. [Pengukuran terpisah](backend/QUICK_CLIPS.md#uji-pemeringkatan-19-desember-2026) menunjukkan manfaat yang bervariasi.

**Uji template pada 19 Desember 2026.** Sebanyak 310 tes backend dan 4 tes frontend lulus, termasuk pemeriksaan warna serta posisi pratinjau terhadap MP4. ESLint dan Vite lulus. Chrome menguji simpan, muat ulang, hapus, pratinjau proyek lokal serta layar 390 piksel. Permintaan pembuatan proyek cepat dicegat di browser. Pengujian antrean menggunakan simulasi. Ekspor FFmpeg terpisah pada sumber sintetis dengan awal 123 ms menghasilkan MP4 720 × 1280, audio dan SRT yang sesuai untuk Podcast 15 detik, Gaming 30 detik dan Edukasi 60 detik. Tidak ada model baru. Lebar teks dan waktu sorotan kata masih memakai perkiraan.

**Uji batch pada 19 Desember 2026.** Sebanyak 313 tes backend dan 6 tes frontend lulus, termasuk batas 1, 5 dan 10 klip, kandidat terbatas, simulasi RAM rendah serta pemulihan satu render gagal. ESLint dan build Vite lulus. Chrome memeriksa alur otomatis pada desktop dan perubahan urutan pilihan cepat di layar 390 piksel dengan pembuatan proyek dicegat.

Satu pengukuran lokal memakai video sintetis 250 detik, 320 × 180 pada 15 fps dan nada 330 Hz. Transkrip siap pakai berisi 10 ujaran berbeda sepanjang 20 detik dengan jeda 5 detik. SQLite terpisah, mode hemat aktif, preset Podcast, Gaming dan Edukasi bergantian, perbaikan otomatis serta model konteks nonaktif. Seleksi sampai akhir render memerlukan 154,17 detik. Sampel tiap 200 ms mencatat paling banyak satu proses FFmpeg dan puncak total memori residen proses pengujian beserta anaknya 262 MiB. FFprobe memeriksa 10 MP4 720 × 1280 dengan video dan audio 20 detik (toleransi 40 ms). Semua SRT mulai di 0 dan berakhir di 20 detik. Angka ini belum mencakup Whisper, pengunduhan, atau perbandingan dengan mode biasa pada video nyata.

**Uji Full HD pada 19 Desember 2026.** Sebanyak 317 tes backend, 9 tes frontend, ESLint dan build Vite lulus. Chrome memeriksa pilihan kelompok pada desktop, unduhan cepat, editor dan dua titik fokus pada layar 390 piksel. Permintaan pembuatan proyek dan render dicegat. [Uji FFmpeg terpisah](backend/VERTICAL_RENDER.md#persiapan-dan-pengujian) membandingkan keluaran 15 detik dari sumber sintetis vertikal 1080p. Pada pola sintetis mendatar dengan pergantian adegan di detik 15, video dan audio keluaran Full HD berdurasi tepat 30 dan 60 detik. Objek berada di tengah pada bingkai 449 dan 450, dengan indeks mulai dari nol. Pemilihan trek unduhan diuji memakai data simulasi. Pelacakan belum diuji lintas pembicara nyata pada tahap ini.

**Uji Gerak dan audio pada 19 Desember 2026.** Sebanyak 323 tes backend lulus dalam 89,235 detik menggunakan SQLite terisolasi. Sepuluh tes frontend, ESLint dan build Vite lulus. Komponen kontrol dirender di Node untuk empat tata letak. Chrome memeriksa opsi zoom dan musik pada desktop, pilihan efek suara pada layar 390 piksel serta pengaturan waktu di editor. Permintaan pembuatan proyek dan render dicegat untuk memeriksa data yang dikirim. Penilaian pendengaran pada dialog nyata masih terbuka.

Pada satu putaran sintetis `testsrc2` 640 × 360, 30 fps, awal 0,5 detik dengan audio 440 Hz, satu thread per tahap dan potongan 15 detik, 720p memerlukan 11,52 detik tanpa efek dan 11,53 detik dengan zoom otomatis, transisi hitam, musik Santai dan Pop. Full HD dengan zoom otomatis, pudar putih, musik Santai dan Lonceng memerlukan 22,39 detik. Semua keluaran memiliki 450 bingkai. Angka tunggal ini belum membuktikan biaya efek secara umum. Pratinjau Gaming empat detik menghasilkan 120 bingkai. Pada uji Gaming 720p terpisah dengan awal 123 ms, FFprobe mencatat durasi audio dan gambar tepat 30 dan 60 detik. Nada sumber 425 Hz tetap terdeteksi saat musik aktif. Uji terpisah memeriksa penurunan amplitudo musik ke 25%, posisi efek suara, ukuran objek saat zoom dan sinkronisasi cuplikan dengan hasil akhir.

**Penyelarasan detail unggahan pada 20 Desember 2026.** Siapkan unggahan dan Postingan baru memakai editor yang sama. Draf sosial menyimpan teks terpisah dari proyek. Untuk mengambil perubahan berikutnya, pakai tombol **Pakai 4 isian dari proyek**. Editor memisahkan paragraf hashtag terakhir hanya jika teks dapat digabung kembali persis. API menyertakan `render_id`. Untuk server lama, editor mencari kecocokan persis judul dan nomor render. Jika sumber tidak cocok, teks tetap dapat diedit secara manual. Lihat [panduan](README.md#media-sosial).

Sebanyak 376 tes backend dengan SQLite terisolasi, 32 tes frontend, ESLint dan build Vite lulus. Chrome dengan API simulasi pada lebar 1366 dan 390 piksel memeriksa keempat kolom, salin, simpan, buka ulang, urungkan dan MP4 lokal. Pemeriksaan baca saja pada 13 hasil render mempertahankan keempat isian saat teks digabung dan dipisahkan kembali. Semua 15 teks postingan lama tetap sama dalam pengujian ini. Tidak ada pengiriman nyata.

**Uji detail unggahan pada 19 Desember 2026.** Sebanyak 328 tes backend lulus dalam 98,08 detik dengan SQLite terisolasi. Sebanyak 13 tes frontend, ESLint dan build Vite lulus. Chrome pada lebar 1366 dan 390 piksel memeriksa penerapan saran, urungkan, pilihan kata kunci dan penyimpanan simulasi. Tiga hasil render lokal menyediakan 3, 3 dan 2 saran. Satu hasil dibuka di kedua ukuran tanpa perubahan draf. Pengujian mencakup penerusan isian ke draf sosial baru. Belum ada pengukuran dampak pada komentar atau retensi penonton.

Untuk mengukur biaya penyusunan teks, panggil `upload_prep.prepare` tanpa draf tersimpan pada SRT sintetis dengan enam kalimat berulang dalam 30 takarir berdurasi dua detik. Setelah lima pemanasan, 100 panggilan menghasilkan median 12,08 ms, persentil ke-95 sebesar 23,42 ms dan rata-rata 13,44 ms waktu CPU per panggilan. Pengukuran terpisah dengan `tracemalloc` mencatat puncak alokasi Python tambahan 26,92 KiB. Pengukuran ini hanya mencakup fungsi penyusunan draf. Waktu pemuatan video dan memori keseluruhan proses perlu diukur terpisah.

**Uji AI Editor pada 19 Desember 2026.** Sebanyak 328 tes backend, 19 tes frontend, ESLint dan build Vite lulus. Chrome pada lebar 1366 dan 390 piksel memeriksa perintah gabungan, gambar JPEG, cuplikan 720 × 1280 selama empat detik pada klip lokal, penerapan dan urungkan. Data untuk antrean yang dicegat sama dengan pengaturan cuplikan. Uji simulasi antrean aktif memastikan perintah tetap bisa disusun tanpa meminta pratinjau. Jika RAM di bawah batas cadangan, pilih satu bingkai atau tunggu hingga RAM tersedia.

Uji FFmpeg terpisah memakai sumber sintetis abu-abu dengan kotak putih, 360 × 640 pada 30 fps selama enam detik. Perintah zoom 20% detik 2–4, subtitle Edukasi kuning di bawah, transisi hitam 0,5 detik dan musik Santai 20% menghasilkan MP4 penuh 180 bingkai serta cuplikan 120 bingkai dari detik pertama. Pemeriksaan mencakup lebar kotak, warna teks, pudar di kedua ujung hasil penuh, keberadaan audio dan isi SRT. Penilaian kualitas campuran pada percakapan nyata masih terbuka.

**Uji durasi tetap pada 19 Desember 2026.** Sebanyak 330 tes backend, 19 tes frontend, ESLint dan build lulus. Chrome memeriksa pergantian dari lelucon fleksibel 14 detik ke klip tepat 60 detik menggunakan takarir yang sama, termasuk opsi perbaikan batas dialog. Uji MP4 membedakan 1.800 dari 1.799 bingkai walaupun audio keduanya satu menit. Pencarian ulang satu transkrip lokal tanpa batas bab menghasilkan 23 kandidat tepat satu menit pada kedua pengaturan batas dialog. Satu ekspor sementara dengan subtitle, zoom, musik dan transisi menghasilkan gambar dan audio 60,000 detik, 1.800 bingkai serta 36 takarir dalam rentang. Hasil lama tetap utuh.

**Uji grafis bergerak pada 19 Desember 2026.** Lulus 335 tes backend, 22 tes frontend, ESLint dan build. Chrome memeriksa tata letak 1366 dan 390 piksel, validasi label, tombol waktu dan pratinjau. Data grafis untuk antrean yang dicegat identik dengan pengaturan cuplikan empat detik. Saat RAM di bawah batas cadangan, JPEG tetap berhasil dan cuplikan video ditolak. Video berhasil setelah tes lain selesai. Ekspor sintetis 720p dengan karaoke, progres dan 22 kemunculan grafis menghasilkan tepat 1.800 bingkai pada 30 fps, gambar dan audio 60 detik serta 20 takarir SRT tanpa label grafis.

**Biaya lokal.** Uji klip sintetis enam detik dengan satu utas FFmpeg, sumber 360 × 640 pada 30 fps, audio, kamera manual dan subtitle. Bandingkan dengan judul, satu nama dan dua sorotan aktif. Setelah satu pemanasan per konfigurasi, median tiga percobaan bergantian untuk JPEG pada detik 0,95 adalah 0,341 detik tanpa grafis dan 0,344 detik dengan grafis. Pemeriksaan pertama dengan grafis dan deteksi wajah memerlukan 2,084 detik. Median render MP4 720p bertambah dari 1,959 menjadi 2,261 detik. Angka ini mengukur waktu berlalu pada contoh sederhana. Biaya CPU, puncak RAM dan kinerja pada rekaman panjang dengan wajah bergerak masih perlu diukur.

**Pengukuran gaya referensi pada 20 Desember 2026.** Sumber sintetis MP4 360 × 640, 24 fps, delapan detik, empat latar dengan pergantian setiap dua detik, titik bergerak menjauh dari pusat, huruf kuning dan pudar hitam. Analisis 48 bingkai menghasilkan tiga dugaan potongan, tempo 2 detik, zoom 10%, warna teks `#FFF426` dan pudar hitam 0,67 detik. Tiga ulangan pada proses Python tersendiri mencatat median 2,75 detik waktu berlalu, perkiraan 2,94 detik CPU dan puncak memori residen sekitar 90 MiB. Pemantauan proses serta anak FFmpeg setiap 25 ms dapat melewatkan puncak singkat. Angka ini tidak mencakup server, peramban, transfer, atau video resolusi tinggi.

**Verifikasi gaya referensi.** Sebanyak 341 tes backend, 25 tes frontend, ESLint dan build lulus. Chrome pada lebar 1366 dan 390 piksel memeriksa tampilan editor. Uji memuat ulang preset setelah melepas berkas hanya mencatat satu permintaan analisis. Pengaturan pratinjau empat detik dan permintaan antrean yang dicegat identik. Uji juga mencakup satu bingkai dan urungkan. Saat build berlangsung, cadangan RAM sempat memblokir analisis. Uji ulang berhasil setelah build selesai. Ekspor sintetis terpisah memakai tempo dua detik, saturasi 107%, zoom 10%, pudar hitam, grafis dan karaoke. Video 1.800 bingkai dan audio masing-masing tepat 60 detik. SRT berisi 20 takarir.

**Uji performa hook pada 20 Desember 2026.** Lulus 347 tes backend, 27 tes frontend, ESLint dan build. Chrome memakai respons simulasi pada lebar 1366 dan 390 piksel. Pemeriksaan mencakup perubahan urutan, pilihan yang tetap, pemulihan urutan awal, dan input retensi untuk kelompok umur sebelumnya. Uji backend menggunakan sumber terpisah, akun lain, tayangan rendah, metrik kosong, nol, revisi usang dan versi ekspor perbaikan. Pada backend lokal, tiga platform belum punya pembanding yang memenuhi syarat. Tidak dilakukan pengiriman atau perubahan statistik akun nyata.

**Biaya pembanding.** Satu pemanasan lalu lima pengukuran SQLite dalam memori, 600 kiriman sintetis dari 200 sumber, 30 kandidat berdurasi 30 detik dengan dua jenis pembuka dan empat sinyal. Median 0,196 detik waktu berlalu dan 0,172 detik CPU proses Python. Dalam simulasi yang sengaja menguntungkan pembuka tips, skor pertanyaan 77 menjadi 69,2 dan tips 76 menjadi 83,8. Hasil ini memeriksa arah penyesuaian. Pengaruh nyata terhadap engagement atau retensi belum diketahui.

**Validasi lanjutan pada 20 Desember 2026.** Statistik Facebook dikonfirmasi melalui sinkronisasi kiriman yang sudah ada. Seluruh sampel berasal dari satu video, masih di bawah 24 jam dan kurang dari 100 tayangan per klip. Metrik interaksi dan retensi belum tersedia. Klasifikasi ulang dari ekspor menemukan beberapa jenis pembuka. Belum ada pasangan yang memenuhi syarat untuk menghitung ketepatan historis atau menyimpulkan kenaikan interaksi. Tidak ada unggahan baru. Gunakan **Statistik → pilih platform → Uji skor hook** setelah pembaruan statistik.

**Pencarian lokal.** Bandingkan kode sebelum perubahan (`e98602f`) dengan versi baru pada tiga transkrip berbeda, 2.505, 1.727 dan 2.526 takarir. Panggil `quick_clips.candidates` dengan data yang sama tanpa bab atau kata kunci, durasi tetap 60 detik dan `refine_hooks=True`. Urutan kedua versi diselang-seling, satu pemanasan dan median lima pengukuran per versi. Waktu dalam milidetik. Kolom terakhir menghitung akhir klip yang berada di tengah takarir pada maksimal lima kandidat pertama.

| Mode dan sumber | Waktu awal → baru | CPU Python awal → baru | Akhir memotong takarir |
|---|---:|---:|---:|
| Umum 1 | 1.552 → 901 | 1.484 → 859 | 4 → 1 dari 5 |
| Umum 2 | 811 → 535 | 812 → 531 | 5 → 5 dari 5 |
| Umum 3 | 1.126 → 651 | 1.109 → 609 | 3 → 3 dari 5 |
| Humor 1 | 332 → 322 | 328 → 297 | 3 → 2 dari 5 |
| Humor 2 | 122 → 88 | 125 → 78 | 4 → 4 dari 4 |
| Humor 3 | 298 → 292 | 297 → 281 | 5 → 5 dari 5 |

Semua interval yang diusulkan tepat 60 detik. Tanpa penyempurnaan, hasil kedua versi identik pada keenam kombinasi. Perbaikan batas terukur hanya pada sumber pertama. Ukuran ini tidak menunjukkan apakah punchline berhasil menurut penonton. Median panggilan ulang `preview` identik dalam proses adalah 0,25–3,45 ms per kombinasi, lima pengulangan dengan sumber lokal. Pengukuran terpisah menggunakan tiga proses Python per versi untuk ketiga pencarian umum, kedua modul dimuat pada tiap proses. Median puncak memori residen 65,4 → 65,1 MiB, praktis sama. Tidak termasuk jaringan, serialisasi HTTP, Whisper dan render.

**Verifikasi.** Sebanyak 352 tes backend dan 27 tes frontend lulus, termasuk pengujian pemisahan waktu dan sumber. ESLint dan build Vite lulus. JavaScript awal terkompresi turun dari 141,97 menjadi 133,50 kB. Halaman sosial dimuat terpisah. Chrome pada 390 dan 1366 piksel memeriksa tampilan laporan, retensi simulasi, pemulihan urutan dan pengambilan daftar proyek sesudah render selesai.

**Uji penutup pada 20 Desember 2026.** Dibandingkan dengan `42474f7`, gunakan pengaturan di atas untuk tiga sumber yang sama dan satu sumber tambahan berisi 783 takarir. Evaluasi maksimal lima kandidat teratas per sumber dan mode, total 39 posisi. Ukur jarak akhir klip ke tepi terdekat kelompok takarir yang terpotong dan hitung nol bila tepat di batas atau jeda. Median turun dari 101 ke 41 ms. Sebanyak 24 posisi berada dalam 100 ms dari batas, sebelumnya 19. Hanya 14 berakhir tepat di batas atau jeda, sebelumnya 13. Hasil belum menunjukkan akurasi batas kata pada audio. Semua interval tetap 60 detik. Sebanyak 354 tes backend, 27 tes frontend, lint dan build lulus. JavaScript awal terkompresi 133,63 kB. Chrome dengan MP4 sintetis dan simulasi rentang byte memeriksa pemutaran detik 55–60, pergantian ke pembuka, satu pemutar, tautan YouTube dan tata letak 390 serta 1366 piksel.

Dari akar repositori pada Git Bash, jalankan pemeriksaan berikut. Setiap baris memakai subshell independen.

```bash
(cd backend && source .venv312/Scripts/activate && python -m pip check)
(cd backend && source .venv312/Scripts/activate && DATABASE_URL=sqlite:// python -m unittest discover -s tests)
(cd frontend && node --test tests/batchPlan.test.mjs tests/editorCommands.test.mjs tests/focusPoints.test.mjs tests/momentRatings.test.mjs tests/motionGraphics.test.mjs tests/performanceOrder.test.mjs tests/stylePresets.test.mjs tests/subtitleTemplates.test.mjs tests/uploadCopy.test.mjs && npm run lint && npm run build)
git diff --check
```

Jika `TestClient` gagal di instalasi baru, periksa dependensi untuk versi Starlette yang terpasang. Lingkungan uji menggunakan Starlette 1.10.0 dan `httpx2` 2.18.1. Paket klien uji tersebut tidak dicantumkan langsung di `backend/requirements.txt`. Untuk lingkungan yang sama, pasang dengan `python -m pip install httpx2==2.18.1` bila diperlukan. Rangkaian `backend/tests/` terpisah dari eksperimen media dan pengujian browser.

### Uji cepat tanpa unduhan video

Dengan backend aktif, jalankan dari Git Bash. Contoh memakai SRT sintetis dalam permintaan pratinjau saja. Jangan lanjutkan ke impor dengan takarir ilustrasi ini.

```bash
curl -fsS http://127.0.0.1:8000/api/v1/moments/preview \
  -H 'Content-Type: application/json' \
  --data '{"source_url":"https://youtu.be/Y7J3vRb-NRU","seconds":15,"duration_mode":"fixed","hook":"general","topic":"payung","srt":"1\n00:00:00,000 --> 00:00:07,000\nKenapa kamu membawa payung ke kantor hari ini?\n\n2\n00:00:07,000 --> 00:00:15,000\nKatanya akan hujan pekerjaan sepanjang hari."}'
```

Periksa `source=SRT`, ID `0-15000`, `fixed_seconds=15` serta akhir 15. Uji ini mengubah cache pratinjau sementara dan tidak membuat proyek atau memicu pengiriman.

### Pemeriksaan media dan antarmuka

| Skenario | Hasil yang perlu diperiksa |
|---|---|
| Pilih 60 detik dan masukkan rentang 42 detik | Dalam mode tepat, muncul peringatan sebelum antrean render. |
| Masukkan kata “lucu”, SRT yang memuat tawa dan target 60 detik | Otomatis memilih fokus humor. Pastikan pembuka dan reaksi tertulis. Jika ada cukup sumber, setiap rentang mode tepat berdurasi 60 detik. Fleksibel dapat berakhir lebih awal. |
| SRT hanya sampai 30:00 dan pencarian berakhir 51:00 | Peringatan cakupan tampil. Hanya dialog dalam cakupan SRT yang menjadi kandidat. |
| Buka hasil pada layar sempit | Kartu, kutipan dan tombol impor dapat digunakan tanpa gulir horizontal. Ubah pilihan dan cek jumlah pada tombol render. |
| Ekspor dan buka SRT | Periksa sinkronisasi awal dan akhir, batas waktu relatif terhadap klip, suara, keterbacaan subtitle dan pemotongan gambar. |
| Siapkan unggahan | Periksa pilihan pembuka dan kata kunci, urungkan, pemulihan draf, thumbnail, isi ZIP dan penerusan teks ke draf sosial baru. Berhenti pada draf untuk uji lokal. |

Untuk memeriksa berkas hasil yang telah diunduh, ganti nama contoh dengan jalur MP4 milik Anda.

```bash
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height,avg_frame_rate,nb_frames,duration -show_entries format=duration -of json "klip.mp4"
```

**Bukti historis dari tahap pengembangan.** Pada perbaikan `92aa743`, dua MP4 uji dari fokus Umum dan Humor menghasilkan 1.800 frame pada 30 fps dan trek video serta audio 60,000 detik. Sebelumnya salah satu kandidat humor berhenti setelah 22,542 detik. Pada SRT podcast 510 blok valid, mode tepat menghasilkan 7 kandidat humor dan 20 umum pada pengaturan yang diuji. Ini laporan satu sumber. Jumlah kandidat serta kesesuaian humor dapat berubah.

Pada [uji pencarian cepat](backend/QUICK_CLIPS.md) video berdurasi 22:46 menghasilkan 20 kandidat dalam 4,45 detik, pencarian ulang dengan cache 0,16 detik, dan 10 render dari sumber lokal dalam 86,22 detik dengan pilihan durasi fleksibel. Angka pratinjau tidak mencakup transfer video dan render.

## Jika terjadi masalah

| Gejala | Pemeriksaan pertama |
|---|---|
| Daftar proyek kosong setelah berpindah terminal | Periksa folder kerja backend dan `DATABASE_URL`. Server yang dimulai dari folder lain dapat membuat SQLite kosong di tempat lain. Hindari menghapus basis data yang tampak lama. |
| Link lama diproses atau takarir tidak tersedia | Periksa Node, yt-dlp, jaringan, alamat publik dan ukuran. Pakai SRT sendiri, sumber lokal yang cocok, atau jalur Whisper. |
| Antrean menunggu lama | Periksa pekerjaan terdahulu, sisa RAM, pengaturan thread dan model yang belum tersedia. Lihat [panduan antrean](backend/JOB_QUEUE.md). |
| Hasil render lama berbeda dari target baru | Periksa waktu dan ID pilihan. Ulangi **Cari momen** dengan mode Tepat, pilih kandidat baru dan periksa tombol sebelum render. |
| Pratinjau kedaluwarsa atau revisi berubah | Cari ulang setelah restart, perubahan sumber atau penyuntingan transkrip. Jangan mengedit tiket atau ID secara manual. |
| Akun sosial hilang setelah restart | Periksa konfigurasi kunci dan jenis token tanpa mencetak nilainya. Hubungkan ulang bila perlu. Tinjau juga status jadwal lama. |
| Fokus Streamer gagal | Pastikan lingkungan terpisah dan cache model sudah disiapkan sesuai [panduan fokus](backend/STREAMER_FOCUS.md). Gunakan jalur adaptif jika hanya membutuhkan transkripsi umum. |

## Memperbarui serah terima

Setelah milestone berikutnya, catat commit implementasi, perubahan pada alur pengguna, status pengujian dan keterbatasan yang tersisa. Perbarui [roadmap](ROADMAP.md) dan tautan panduan yang berubah. Hindari menyalin seluruh percakapan ke repositori.

## Media sosial dalam ruang kerja yang sama · 21 Desember 2026

[Media sosial](README.md#media-sosial) memakai navigasi utama dan pola daftar Proyek. Di `#social` gunakan tab Postingan, Kalender, Statistik dan Akun. Pencarian judul atau sumber dan filter status berjalan di browser. Filter Perlu diperiksa mencakup kiriman selesai yang setidaknya satu tujuannya gagal, ditolak atau belum pasti. Tombol kirim ulang tetap khusus tujuan yang gagal.

Pilih Postingan baru lalu Klip proyek atau File lokal. Dari kalender, gunakan tombol pada tanggal pilihan. Editor menyediakan Kelola akun di bagian tujuan dan peringatan jika meninggalkan perubahan yang belum disimpan. Tidak ada perubahan API, penyimpanan, izin OAuth atau antrean backend.

Lulus 376 tes backend dengan SQLite terisolasi, 46 tes frontend, ESLint dan build Vite. Di Chrome, uji simulasi pada lebar 1366, 390 dan 320 piksel memeriksa navigasi, filter, kalender, statistik dan kartu akun. Pada lebar 1366 dan 390 piksel, uji juga mencakup draf klip proyek dan MP4 lokal, penyalinan teks, pembatalan perubahan, serta peringatan sebelum meninggalkan editor. Simulasi MP4 sintetis di desktop mencakup penolakan konfirmasi, penyimpanan jadwal dan pembatalan kembali ke draf. Pemeriksaan aplikasi lokal hanya membaca daftar dan membuka keempat tab. Tidak ada login OAuth atau pengiriman nyata.

## Model editorial berpasangan · 21 Desember 2026

Pelatihan lokal menggunakan lima pasangan dari satu episode. Seluruh label masih berupa usulan. Versi awal dan skor dialog lama sama-sama memilih 4/5. Sesudah penyesuaian fitur kalimat pertama dan kesinambungan topik, model memilih 5/5 saat tiap pasangan disisihkan bergantian. Angka ini dapat terlalu optimistis karena desain juga memakai pengamatan pada episode tersebut. Satu episode pembanding tanpa label dipakai untuk memeriksa jalur pencarian dan waktu proses saja.

Untuk mengulang pemeriksaan, jalankan [pelatihan](backend/QUICK_CLIPS.md#model-lokal-untuk-klip-60120-detik). Dari backend panggil `quick_clips.youtube_source` sekali per video, lalu `quick_clips.candidates` tiga kali pada takarir yang sama, tanpa topik. Bandingkan `Search(seconds=60, duration_mode="quality", source_url=...)` dan `fixed` menggunakan median `time.process_time()` dan `time.monotonic()`. Waktu tidak mencakup jaringan, pemuatan aplikasi atau render.

| Episode | Mode | Kandidat | CPU | Waktu berlalu |
| --- | --- | ---: | ---: | ---: |
| Pengembangan | Hook dan konteks | 30 | 0,828 dtk | 0,906 dtk |
| Pengembangan | Tepat 60 | 30 | 0,484 dtk | 0,500 dtk |
| Pembanding | Hook dan konteks | 22 | 0,625 dtk | 0,625 dtk |
| Pembanding | Tepat 60 | 30 | 0,359 dtk | 0,344 dtk |

Dalam 30 hasil episode pengembangan, tiga dari lima pembuka usulan berada dalam toleransi ±5 detik, dibanding satu pada Tepat 60. Ini hanya kecocokan waktu mulai dengan usulan kasar. Kedua metode memiliki batas durasi yang berbeda. Periksa pembuka tiga detik, emosi atau manfaat serta konteks hingga akhir pada episode baru dengan penilai manusia sebelum mempertimbangkan perubahan bawaan.

Lulus 383 tes backend terisolasi, 47 tes frontend, ESLint dan build. Chrome pada 1366 dan 390 piksel menampilkan hasil pratinjau dan dapat beralih kembali ke Tepat 60. Ekspor sintetis 720p menghasilkan 3.600 frame, video dan audio 120 detik serta SRT lokal 0–120 detik. Pemeriksaan API terisolasi mencakup pengambilan takarir, cache dan pencarian ulang Tepat 60.

## Deskripsi klip dari contoh pengguna

`train_descriptions.py` mencocokkan CSV dan JSONL dengan transkrip melalui video, ID dan waktu. Dua pemeringkat kalimat belajar dari kemiripan kosakata dengan pembuka dan isi. Panjang isi, jumlah kalimat dan jumlah hashtag mengikuti median contoh. Ajakan memakai aturan lokal. `description_model.py` membedakan pemilihan kalimat pada klip baru dari penggunaan ulang teks acuan. Penggunaan ulang memerlukan video yang sama, cakupan minimal 90% acuan dan 75% hasil render, serta irisan pasangan kata minimal 55% dari himpunan yang lebih besar. `upload_prep.prepare` dipakai oleh editor proyek dan pembuatan draf sosial. Draf tersimpan tetap diutamakan.

Lima contoh unik dari satu episode cocok pada rentang acuan. Dalam pemeriksaan 52 kandidat berdasarkan takarir dua episode, 4 menggunakan acuan, 19 menggunakan pemeringkat lokal dan 29 memakai jalur standar. Ini mengukur cakupan. Kualitas ringkasan dan dampak terhadap engagement belum dinilai oleh penonton. Untuk evaluasi berikutnya, tinjau deskripsi pada video lain tanpa pencocokan acuan, tandai salah topik, penghilangan informasi, kesalahan nama dan ajakan yang kurang sesuai.

Lulus 388 tes backend pada SQLite terisolasi, 47 tes frontend, lint dan build. Chrome pada lebar 1366 dan 390 piksel memeriksa penerapan deskripsi saja, urungkan, kesamaan format empat kolom serta penyimpanan pada simulasi sosial. Tidak ada pengiriman ke platform. [Langkah pelatihan lokal](README.md#deskripsi-dari-contoh-klip).

## Deskripsi v2 dan evaluasi lintas video

Tiga berkas v2 memuat 17 contoh unik dari empat video, termasuk lima contoh sebelumnya. Tujuh contoh tidak memakai ajakan. Pelatih mencocokkan ID video dan klip, durasi, topik, ringkasan dan target. Teks masukan berasal dari takarir Indonesia yang mulai dalam rentang klip, dengan batas akhir eksklusif. Topik dan ringkasan memberi sinyal tambahan saat melatih pemeringkat pembuka dan isi. Prediksi pada klip baru hanya memakai teks klip dan saran standar. Model dapat membuka dengan pernyataan, memilih pertanyaan lanjutan yang terkait dan menyaring pengulangan dengan akhiran kepemilikan.

[Prosedur Git Bash dan ekspor tinjauan](README.md#deskripsi-dari-contoh-klip). Dalam pemeriksaan `upload_prep.prepare` dengan SRT dari rentang takarir, seluruh 17 acuan cocok dan draf manual tetap utuh. Saat tiap video disisihkan bergiliran, 16 klip memakai pemeringkat dan satu memakai saran standar. Pada 12 klip di luar data v1, rata-rata F1 himpunan kata bermakna pembuka dan isi naik dari 0,062 menjadi 0,112. Enam meningkat, lima tetap dan satu turun. Beberapa aturan ditinjau dengan data ini, sehingga hasil tersebut adalah evaluasi pengembangan. Takarir otomatis dapat menghasilkan kalimat janggal. Perlu penilaian manusia di episode baru sebelum menyimpulkan peningkatan kualitas atau dampak pada penonton.

Model lokal sekitar 60 KB. Pada mesin pengembangan, 85 panggilan `description_model.suggest` tanpa pencocokan acuan (17 teks × 5) menghasilkan median 6,9 ms, termasuk membaca model. Angka ini tidak mencakup pembuatan varian standar, pengambilan takarir atau render. Data pelatihan, bobot dan CSV evaluasi tetap lokal.

Verifikasi pada SQLite terisolasi meluluskan 393 tes backend. Seluruh 47 tes frontend, lint dan build berhasil. Tidak ada pengiriman ke media sosial.

## Pratinjau deskripsi dan bantuan login YouTube

[Rapikan deskripsi](README.md#merapikan-deskripsi) tersedia di editor proyek dan draf sosial melalui `UploadDetails`. `polishDescription.js` hanya menjalankan aturan bahasa saat pengguna meminta pratinjau. Teks asli dipertahankan sampai pengguna memilih Terapkan deskripsi. Pratinjau menjadi tidak berlaku setelah deskripsi diubah. Model lokal dan pemeringkatan klip tetap sama. Pemeriksaan pada 17 keluaran v2 memberi 4 usulan perubahan. Angka dan hashtag seluruh contoh tetap sama. Kelayakan editorial masih perlu dinilai pengguna.

Di Media sosial → Akun → YouTube, panduan login menjelaskan pengaturan alamat pengalihan dan daftar penguji. Google dapat menghentikan proses di jendelanya sendiri tanpa mengirim hasil. Ulangi login YouTube menutup sesi lokal sebelumnya dan membuka sesi baru. Clipforge tidak mengetahui daftar penguji di Google Cloud.

Verifikasi meliputi 393 tes backend pada SQLite terisolasi, 52 tes frontend, lint dan build. Simulasi di Chrome pada lebar 1366 dan 390 piksel menguji pratinjau draf sosial, terapkan, urungkan, perubahan manual, batas panjang, penolakan, pengulangan login, pengabaian balasan sesi lama dan callback berhasil. Layanan Google dan pengiriman ke media sosial tidak dipanggil.

## Pemeringkatan dari pilihan klip dan validasi independen

`hookPreferences.js` menghitung bobot dari pilihan eksplisit di peramban. [Panduan latihan dan validasi](backend/QUICK_CLIPS.md#urutan-pribadi-dari-pilihan-klip). Pengaruhnya dibatasi pada urutan opsional lima kandidat dalam satu fokus. Laporan v2 menyimpan ciri sebelum penilaian. Validasi memakai profil lokal saat laporan dimuat dan mengecualikan semua video uji yang dikonfirmasi. Versi awal tetap dibaca untuk rekap per kriteria.

Laporan pengguna versi awal mencakup satu episode independen dengan durasi tepat 60 detik. Pembuka menarik dan klip layak masing-masing 0/5 untuk Umum dan 1/5 untuk Humor. Kandidat Humor yang layak ada di posisi keempat. Urutan pasangan tepat 1/4. Laporan itu tidak berisi ciri input yang dibutuhkan untuk membandingkan urutan pribadi. Peningkatan pada episode independen belum terbukti.

Verifikasi melalui Git Bash dari akar proyek dengan `(cd frontend && node --test tests/*.test.mjs && npm run lint && npm run build)`. Simulasi Chrome pada 1366 dan 390 piksel memeriksa penilaian, uji acak tanpa skor, unduh, coba dan pulihkan urutan, centang render serta impor laporan lama dan baru. Dengan 100 nilai sintetis dari 10 episode dan daftar 30 klip, 1.000 penghitungan profil dan urutan di Node membutuhkan rata-rata sekitar 0,71 ms waktu berlalu per panggilan. Pengukuran tidak mencakup jaringan, antarmuka atau render.

## Arsip uji independen dan kelayakan tiga teratas

[Alur validasi](backend/QUICK_CLIPS.md#validasi-pembuka-lintas-episode) mendukung penyimpanan lokal atas pilihan pengguna, pengunduhan dan penghapusan per laporan. `reviewArchive.js` membatasi arsip ke 50 hasil v2. Hasil lama tidak ditimpa otomatis. Impor JSON tetap sementara. Indikator Latihan episode ini menghitung sinyal dari episode, fokus, mode durasi dan opsi batas dialog yang sedang digunakan. Arsip dan latihan disimpan terpisah.

Rekap per fokus membedakan episode yang punya klip layak di tiga teratas, baru layak pada posisi 4–5 dan tanpa klip layak pada daftar yang dinilai. Episode tanpa kandidat tidak masuk ketiga kategori. Laporan pengguna yang tersedia menunjukkan satu kasus Humor dengan klip pertama yang layak pada posisi 4 dan satu kasus Umum tanpa klip layak dalam episode yang sama. Belum ada bukti lintas episode untuk mengubah peringkat awal.

Verifikasi dari Git Bash dengan `(cd frontend && node --test tests/*.test.mjs && npm run lint && npm run build)` meluluskan 61 tes, lint dan build. Chrome pada lebar 1366 dan 390 piksel dengan API simulasi menguji indikator latihan, uji acak, penyimpanan, pemuatan ulang, pengecualian, ekspor, impor duplikat, perbandingan, pemulihan urutan serta penghapusan. Kode backend tidak berubah.
