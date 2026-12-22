# AI YouTube Video Clipper

Aplikasi lokal untuk meninjau video milik sendiri atau video yang pengguna berhak proses. Unggah video, buat transkrip, koreksi dialog, simpan pilihan highlight, lalu ekspor MP4 vertikal dengan subtitle.

**Melanjutkan proyek dari akun baru?** Mulai di [serah terima Clipforge](PROJECT_PROGRESS.md). Baca juga [panduan kerja Codex](AGENTS.md) dan [prioritas pengembangan](ROADMAP.md). Pada 19 Desember 2026 versi pengembangan berada di `feat/social-oauth-calendar-insights`. Panduan Git Bash, pemeriksaan cabang dan pemulihan data ada di dokumen serah terima.

## Prasyarat
- Python 3.11 atau lebih baru
- Node.js 20.19+ atau 22.12+
- FFmpeg dengan libx264, AAC dan filter subtitles, serta FFprobe

## Instal FFmpeg di Windows
```powershell
winget install --id Gyan.FFmpeg
ffmpeg -version
ffprobe -version
```
Jika perintah belum dikenali, tambahkan folder `bin` instalasi FFmpeg ke Windows PATH, lalu restart terminal.

## Menjalankan backend (PowerShell)
```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```
API: http://127.0.0.1:8000  
Dokumentasi: http://127.0.0.1:8000/docs

## Menjalankan frontend (PowerShell baru)
```powershell
cd frontend
npm install
$env:VITE_API_BASE_URL="http://127.0.0.1:8000"
npm run dev
```
Buka URL Vite, biasanya http://localhost:5173.

## Ruang kerja proyek

[Proyek kamu](http://localhost:5173/#projects) menampilkan daftar proyek, status dan hasil yang siap diunduh. Cari berdasarkan nama proyek, nama video atau tautan. Pilih baris proyek untuk membuka alat yang tersedia. Pencarian dan filter tetap berlaku saat kembali ke daftar selama halaman belum dimuat ulang.

| Tujuan | Lokasi |
|---|---|
| Buat proyek dari video atau simpan referensi | [Proyek baru](http://localhost:5173/#new) → Tautan, File lokal atau Draf |
| Pilih momen dan edit klip | Buka proyek → Buat klip → Cari highlight setelah transkrip tersedia. Untuk impor sebagian gunakan Edit klip. |
| Transkripsikan, lanjutkan pekerjaan, fokuskan suara atau pulihkan dialog | Buka proyek → Transkrip |
| Tinjau, unduh dan siapkan unggahan | Buka proyek → Hasil. Pilih Riwayat render untuk berpindah batch atau melihat render manual. |
| Isi draf, ganti video lokal atau hapus proyek | Buka proyek → Sumber. Unduh hasil yang perlu disimpan sebelum mengganti atau menghapus sumber. |
| Pantau pekerjaan dan atur CPU atau RAM | [Antrean](http://localhost:5173/#queue) |
| Bandingkan laporan evaluasi | [Uji pembuka](http://localhost:5173/#review) |
| Siapkan postingan dan kelola akun | [Media sosial](http://localhost:5173/#social) |

## Unggah file atau impor tautan

Untuk mencari percakapan utuh, buka **Proyek baru → Cari momen cepat → Durasi klip → Hook dan konteks · 60–120 detik (uji coba)**. Model lokal menilai perkiraan tiga detik pertama, emosi atau manfaat dan penutup dari takarir Indonesia. Periksa sendiri awal dan akhir sebelum render. Instalasi baru memerlukan [pelatihan lokal dari pasangan klip](backend/QUICK_CLIPS.md#model-lokal-untuk-klip-60120-detik).

Untuk menguji pembuka humor, centang **Uji Umum dan Humor tanpa melihat skor** di **Cari momen cepat → Opsi pencarian**. Nilai cuplikan acak, periksa hasil per kriteria, lalu unduh laporan atau pilih klip yang ditandai layak. Pilihan render tetap mengikuti fokus utama. [Panduan uji pembuka](backend/QUICK_CLIPS.md#uji-pembuka-tanpa-skor).

Untuk [validasi lintas episode](backend/QUICK_CLIPS.md#validasi-pembuka-lintas-episode), tandai **Uji independen** sebelum menilai episode baru. Setelah menilai, pilih **Simpan di Uji pembuka**. Buka **Uji pembuka → Arsip peramban**, centang laporan yang ingin dibandingkan lalu klik **Hitung hasil validasi**. Anda juga bisa menambahkan berkas JSON. Rekap menunjukkan apakah ada klip layak di tiga teratas, baru muncul di urutan keempat atau kelima, atau belum ditemukan. Urutan bawaan tetap sama.

Untuk mencoba [urutan pribadi](backend/QUICK_CLIPS.md#urutan-pribadi-dari-pilihan-klip), nilai klip **Cocok** dan **Kurang cocok** di satu episode latihan melalui pencarian biasa. Di episode baru gunakan fokus, durasi dan opsi batas dialog yang sama. Biarkan **Dahulukan klip yang saya nilai cocok** nonaktif. Buka **Urutan pribadi → Coba urutan pribadi** untuk membandingkan lima teratas tanpa mengubah centang render. Di rekap validasi, buka **Bandingkan dengan urutan pribadi** menggunakan laporan baru dari episode independen.

**Cari momen cepat** sekarang menyediakan pengaturan waktu per kandidat. Geser batas sambil mengunci durasi dan selaraskan subtitle sebelum render. Jika video lengkap sudah tersimpan, bandingkan audio lima kandidat teratas dan tinjau saran jeda. Untuk unduhan baru, tersedia opsi uji coba mengambil rentang terpilih saja dengan cadangan unduhan penuh. [Panduan peninjauan dan batas proyek parsial](backend/QUICK_CLIPS.md#meninjau-batas-dan-menyelaraskan-subtitle).
Format MP4, MOV, MKV, WEBM, dan M4V. Batas ukuran 500 MB dan durasi maksimal 2 jam. Backend memeriksa stream dan durasi menggunakan FFprobe. File disimpan lokal di `backend/storage/projects/`.

Di **Proyek baru → Tautan**, tempel satu tautan YouTube publik atau tautan HTTPS langsung ke file video. Kosongkan nama proyek untuk memakai judul video, lalu pilih **Impor biasa · Whisper** untuk YouTube dan **Impor video**. Pada proyek kosong gunakan **Sumber → Tautan**. Pantau kemajuan atau batalkan di antrean. Jika gagal, buka proyek dan periksa tautan di **Sumber**. Lihat [format tautan, pengaturan dan API](backend/VIDEO_LINKS.md).

Untuk YouTube, **Cari momen cepat** membaca takarir sebelum mengunduh video. Di **Durasi klip**, pilih **Tepat 60 detik** untuk klip satu menit. Tersedia juga 15 dan 30 detik. Pilihan **Fleksibel** mengikuti batas percakapan dan dapat berakhir jauh lebih cepat. Masukkan rentang atau kata kunci bila perlu, lalu klik **Cari momen**. Tinjau maksimal 30 kandidat dan pilih hingga 10 untuk dirender. Periksa durasi pada tombol **Impor & render**. Gunakan **Impor biasa · Whisper** untuk alur impor dan transkripsi lokal di atas. Lihat [cara memilih durasi](backend/QUICK_CLIPS.md#memilih-durasi).

Untuk mencoba urutan baru, pilih **Humor · konteks dan punchline** dan centang **Utamakan batas dialog dan variasi topik**. Periksa takarir terakhir dan peringatan akhir klip. Jika ada salinan lokal, klik **Putar pembuka** atau **Putar penutup** untuk meninjau lima detik. Tanpa salinan lokal, gunakan **Cek penutup di YouTube**. Tandai **Cocok** atau **Kurang cocok**, lalu aktifkan **Dahulukan klip yang saya nilai cocok** saat mencari ulang video tersebut.

Di **Proyek baru → File lokal**, pilih atau seret video. Nama file dipakai jika nama proyek kosong. Klik **Unggah video**. Jika unggahan gagal setelah proyek dibuat, buka kembali draf yang sama dan pilih **File lokal**. Gunakan **Draf** untuk menyimpan proyek kosong atau alamat referensi tanpa mengunduh.

## Klip otomatis dari unggahan
Di **File lokal** atau impor biasa, buka **Klip otomatis** dan, pilih hingga 10 klip dan tata letak **Vertikal** atau **Gaming**. Aktifkan **Proses otomatis setelah unggah atau impor** lalu unggah file atau pilih **Impor dan buat klip**. Aplikasi akan mengantrekan transkripsi, memilih highlight yang berbeda, menghitung skor potensi viral, mengatur kamera dan merender MP4 9:16 sesuai pilihan subtitle. Buka kartu hasil untuk meninjau video dan mengunduh MP4 serta SRT.

Di **Klip otomatis** atau **Cari momen cepat → Pengaturan render**, tentukan gaya subtitle bersama lalu buka **Atur template per klip** jika ada klip yang perlu gaya berbeda. Mode **Hemat CPU dan RAM saat render** aktif secara bawaan. [Antrean](backend/JOB_QUEUE.md) memproses klip bergiliran dan menunggu RAM tersedia. Jika satu render gagal, pilih **Ulangi klip** pada kartu itu. Klip yang sudah berhasil tetap tersedia.

Untuk video yang sudah ada, klik **Buat klip otomatis**. Transkrip aktif dan koreksi yang telah disimpan dapat dipakai kembali. Target awal tiga klip bisa menghasilkan lebih sedikit jika kandidat terbatas. Lihat [panduan klip otomatis](backend/AUTO_CLIPS.md).

## Siapkan unggahan

1. Setelah render selesai, klik **Siapkan unggahan** di hasil klip otomatis, editor vertikal, atau **Antrean → Riwayat dan hasil MP4 → Buka hasil**.
2. Pilih bingkai video lalu atur teks thumbnail di atas, tengah, atau bawah. Kosongkan teks untuk memakai bingkai apa adanya. **Unduh JPG** menyimpan gambar vertikal 1080 × 1920 piksel.
3. Bandingkan hingga tiga saran standar dan satu [saran deskripsi lokal](#deskripsi-dari-contoh-klip) jika tersedia. **Pakai deskripsi** hanya mengganti teks deskripsi. **Pakai 4 isian** juga memperbarui judul, hashtag dan tag. Klik **Urungkan** bila perlu. **Pertanyaan**, **Kutipan**, **Tips**, dan **Simpan kejutan** muncul sesuai isi klip. Pilihan terakhir memakai pengantar sebelum kejutan dan membatasi kata kunci otomatis pada bagian itu. Periksa kembali kutipan dan pertanyaan untuk penonton. Tanpa kutipan yang sesuai, draf baru memakai judul proyek.
4. Klik **Pakai judul** atau **Pakai 4 isian** untuk mengganti judul, deskripsi, hashtag, dan tag. **Urungkan** membatalkan penerapan terakhir sebelum Anda menyunting kolom terkait atau menyimpan. Klik kata kunci untuk menambah atau menghapusnya. Daftar pilihan mencakup akhir klip sehingga beberapa kata bisa membocorkan lelucon. Tambahkan kredit yang diperlukan dan periksa izin penggunaan. **Salin + hashtag** menyertakan hashtag di akhir deskripsi.
5. Pilih visibilitas dan penonton bila sudah diketahui. **Simpan draf** menyimpan isian dan pilihan thumbnail pada hasil render tersebut. Lakukan sebelum membuat postingan baru dari klip di **Media sosial**. Postingan yang sudah dibuat tetap memakai teks sebelumnya. Draf unggahan ikut hilang ketika hasil render dihapus.
6. **Unduh paket ZIP** memakai isian saat ini, termasuk perubahan yang belum disimpan. Isinya adalah `klip.mp4`, `thumbnail.jpg`, `unggahan.txt`, `metadata.json` dan `klip.srt` bila tersedia. Jika perbaikan diterima, paket memakai video dan subtitle versi perbaikan.

Paket dibuat di browser. Anda bisa mengunggahnya secara manual atau menggunakan halaman **Media sosial** untuk mengirim video langsung. Batas judul dan deskripsi mengikuti [panduan YouTube](https://support.google.com/youtube/answer/57407?hl=id). Deskripsi dihitung bersama hashtag.

### Merapikan deskripsi

Di **Siapkan unggahan** atau **Media sosial → Edit draf**, klik **Rapikan deskripsi** di bawah kolom deskripsi. Tinjau hasilnya lalu pilih **Terapkan deskripsi** atau **Tutup pratinjau**. **Urungkan** mengembalikan teks sebelum penerapan. Mengetik di kolom deskripsi membatalkan pratinjau lama. Simpan setelah memeriksa hasil.

Aturan bahasa Indonesia berjalan di peramban. Misalnya, “Nah, gimana sih kalau kamu nggak bisa main?” menjadi “Bagaimana kalau kamu enggak bisa main?”. Pertanyaan pembuka yang pendek dapat dipisahkan dari penjelasannya. Periksa kembali makna, nama dan gaya bicara. Alat ini tidak mendengarkan audio atau memperbaiki salah dengar. Judul, hashtag terpisah dan tag tetap sama. Batas 5.000 karakter mencakup hashtag.

### Deskripsi dari contoh klip

**Siapkan unggahan** dan **Media sosial → Postingan baru → Klip proyek** memakai draf yang sama. Untuk draf baru, Clipforge mendahulukan saran berikut bila tersedia. Draf yang disimpan dan postingan yang sudah dibuat tidak ditimpa.

- **Contoh Anda** menggunakan teks yang disediakan bila video YouTube, rentang hasil render dan subtitle cocok. Periksa kembali nama dan detail karena batas waktu contoh dapat berupa perkiraan.
- **Model lokal** memilih kalimat pembuka dan isi dari subtitle Indonesia. Model v2 juga menerima pembuka naratif. Jika isi sudah diakhiri pertanyaan atau tidak ada ajakan yang sesuai, ajakan dapat kosong. Hashtag mengikuti topik. Baca ulang ejaan dan konteks, terutama jika subtitle berasal dari pengenalan suara otomatis. Hashtag disimpan terpisah dan muncul sekali di paragraf terakhir saat disalin.
- Bila tidak ada model atau pasangan kalimat yang sesuai, saran standar tetap tersedia. Jalur gaming, bahasa Inggris dan Simpan kejutan mempertahankan aturan khusus. MP4 mandiri di Media sosial tidak memiliki subtitle proyek.

**Pelatihan v2** memakai `deskripsi-klip-v2.csv`, `deskripsi-klip-v2.jsonl` dan `latih-deskripsi.jsonl` dalam satu folder. CSV dan JSONL harus berisi deskripsi yang sama. Untuk setiap video, siapkan takarir Indonesia dengan waktu relatif terhadap awal video di `backend/storage/experiments/<video_id>.srt`. Jika tersedia, pelatih mengutamakan cache `<video_id>.source.json` dari `quick_clips.youtube_source` di folder itu. Pelatihan berlangsung lokal tanpa mengunduh video.

Dari akar repositori di Git Bash Windows, jalankan perintah berikut.

```bash
(cd backend && source .venv312/Scripts/activate && python train_descriptions.py "$HOME/Downloads" --captions storage/experiments)
```

Untuk membandingkan dengan versi sebelumnya, sediakan juga ketiga berkas v1 dan tambahkan `--review "$HOME/Downloads/review-v2.csv"` sebelum tanda kurung tutup. Pilih nama berkas baru agar penilaian lama tetap tersimpan. CSV berisi acuan, hasil, tautan waktu dan kolom `pilihan_pengguna` serta `catatan`. Isi pilihan dengan v1, v2, setara atau perlu ditulis ulang. Kolom ini untuk tinjauan manual. Pengujian v2 menyisihkan satu video utuh bergiliran dan menonaktifkan penggunaan ulang acuan. Hasil v1 dikosongkan pada video yang dipakai melatih v1. F1 mengukur irisan kosakata pembuka dan isi, tanpa ajakan dan hashtag. Periksa juga relevansi topik, kejelasan bahasa dan kebenaran informasi.

**Pelatihan v1** masih tersedia. Untuk kembali ke model tersebut, letakkan `deskripsi-klip.csv`, `deskripsi-klip.jsonl` dan `dataset-klip.jsonl` dalam satu folder. Kedua berkas deskripsi harus memuat contoh yang sama. Gunakan ID video, ID klip dan waktu yang sesuai dengan transkrip. Sertakan contoh lama bila ingin mempertahankannya.

```bash
(cd backend && source .venv312/Scripts/activate && python train_descriptions.py "$HOME/Downloads")
```

Perintah mengganti `backend/models/description.json` setelah pelatihan berhasil. Berkas lokal ini memuat bobot, teks deskripsi acuan dan pasangan kata dari transkrip. Jaga privasinya. Setelah versi backend yang baru berjalan, cukup buka ulang editor untuk membaca hasil pelatihan berikutnya.

## Media sosial

Jalankan satu proses backend pada `127.0.0.1:8000`. Buka [Media sosial](http://localhost:5173/#social). Penyimpanan draf tidak memerlukan akun. Navigasi atas sama dengan halaman Proyek. Di bawah judul ada empat tab, yaitu **Postingan**, **Kalender**, **Statistik** dan **Akun**.

1. Klik **Postingan baru**. Di **Klip proyek**, pilih hasil render dan klik **Gunakan klip**. Untuk video dari perangkat, buka **File lokal** dan pilih satu MP4 (maksimal 500 MB). Clipforge menyalin judul, deskripsi, hashtag, tag, dan pengaturan YouTube dari draf klip bila tersedia. Editor memakai empat kolom yang sama dengan **Siapkan unggahan**. **Salin + hashtag** dan pengiriman ke YouTube atau Facebook menempatkan hashtag di akhir deskripsi setelah satu baris kosong. Tag video digunakan untuk YouTube. Untuk memperbarui teks draf sosial lama, buka **Edit draf → Pakai 4 isian dari proyek** saat isian berbeda. Periksa hasilnya, lalu pilih **Simpan draf** atau **Urungkan**. Tujuan, jadwal, dan draf proyek tetap sama. MP4 lokal memakai kolom yang sama tanpa saran dari subtitle proyek.
2. Buka **Kelola akun** di editor atau tab **Akun** di halaman Media sosial. Klik kartu platform, pilih **Hubungkan Akun**, lalu masuk di halaman resmi platform. Periksa nama akun yang muncul. Untuk Facebook, pilih Halaman yang akan digunakan. Jika aplikasi developer belum disiapkan, ikuti bagian konfigurasi di bawah.
3. Pilih satu atau beberapa tujuan. Periksa video, hak audio, judul dan deskripsi. Untuk YouTube, pilih penonton dan visibilitas. Facebook Reels akan bersifat publik. **Simpan draf** hanya menyimpan isi dan tujuan.
4. Klik **Kirim sekarang** atau pilih waktu lokal lalu klik **Jadwalkan**. Konfirmasikan nama akun dan tujuan. Komputer, internet dan backend harus tetap aktif sampai selesai. Waktu merupakan awal pengiriman, bukan jaminan waktu terbit. Browser boleh ditutup.
5. Di **Postingan**, cari judul atau nama video dan pilih status. Filter **Perlu diperiksa** menampilkan riwayat dengan tujuan yang gagal, ditolak atau belum pasti. Gunakan tombol pada baris untuk mengedit draf, membatalkan jadwal, memeriksa status atau mencoba ulang tujuan yang gagal. Buka **Detail postingan** untuk menyalin deskripsi atau menghapus salinan lokal. **Hapus lokal** menghapus catatan dan salinan MP4 yang dipilih langsung. Klip proyek serta unggahan di platform tetap ada.

| Tujuan | Token dan izin | Hasil |
| --- | --- | --- |
| [YouTube Data API](https://developers.google.com/youtube/v3/guides/authentication) | Token OAuth pengguna dengan `youtube.upload` dan `youtube.readonly` untuk satu channel | [Unggah video](https://developers.google.com/youtube/v3/docs/videos/insert) dengan judul, deskripsi, tag, penonton dan visibilitas. Periksa status setelah pemrosesan karena platform dapat membatasi visibilitas. |
| [Facebook Reels](https://developers.facebook.com/docs/video-api/guides/reels-publishing/) | Token Halaman dengan `pages_show_list`, `pages_read_engagement` dan `pages_manage_posts` | Reels publik pada Halaman. Siapkan video 9:16 berdurasi 3–90 detik, minimal 540 × 960, 24–60 fps. |
| [TikTok Upload API](https://developers.tiktok.com/doc/content-posting-api-reference-upload-video) | Token pengguna dengan `user.info.basic` dan `video.upload` | Video dikirim ke kotak masuk. Buka notifikasi di TikTok, tempel deskripsi dari riwayat, atur privasi, lalu terbitkan. |

### Konfigurasi OAuth

1. Perbarui dependensi di virtual environment backend dengan `python -m pip install -r requirements.txt`. Gunakan satu proses backend lokal. Jangan membuka port aplikasi ke jaringan.
2. Daftarkan aplikasi developer untuk platform yang ingin dipakai. Daftarkan URL pengalihan persis `http://localhost:5173/oauth.html` dan buka Clipforge dari `http://localhost:5173`. Host, port dan protokol harus sama. Izinkan pop-up dan selesaikan login dalam sepuluh menit.
3. Isi hanya variabel platform terkait di `backend/.env`. Lihat [contoh konfigurasi](backend/.env.example). Jangan memasukkan rahasia di frontend, chat, atau Git.

| Aplikasi | Variabel di backend | Konfigurasi dan izin |
| --- | --- | --- |
| [Google Cloud](https://developers.google.com/identity/protocols/oauth2/web-server) | `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` | Aktifkan YouTube Data API v3 dan buat klien Web application dengan izin unggah serta baca channel. |
| [Facebook Login](https://developers.facebook.com/docs/facebook-login/guides/advanced/manual-flow/) | `FACEBOOK_APP_ID`, `FACEBOOK_APP_SECRET` | Siapkan akses Halaman dengan `pages_show_list`. Izin tambahan bergantung pada pilihan saat login. |
| [TikTok Login Kit Desktop](https://developers.tiktok.com/doc/login-kit-desktop/) | `TIKTOK_CLIENT_KEY`, `TIKTOK_CLIENT_SECRET` | Gunakan Login Kit Desktop untuk alamat lokal, Content Posting API dan izin `video.list` untuk statistik. |

4. Secara bawaan, koneksi bertahan selama sesi backend. Agar akun OAuth bisa dipulihkan, buat kunci pribadi sekali di terminal lokal dengan `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Simpan nilainya sebagai `SOCIAL_TOKEN_KEY` di `backend/.env` sebelum login. Cadangkan kunci secara aman dan terpisah dari database. Kunci berbeda tidak dapat membuka sesi lama.
5. Perubahan ID dan rahasia aplikasi OAuth di `backend/.env` terbaca saat memulai login. Variabel proses yang ditetapkan secara eksplisit tetap diutamakan. Mulai ulang backend jika mengubah `SOCIAL_TOKEN_KEY` atau konfigurasi lain. Ketersediaan akses untuk pengguna di luar akun penguji bergantung pada persetujuan aplikasi developer masing-masing platform.

Untuk YouTube, buka **Media sosial → Akun → YouTube → Panduan login YouTube dan akses penguji**. Jika Google memblokir akun karena aplikasi eksternal berstatus Testing, pengelola proyek OAuth perlu menambahkan akun yang dipakai untuk login melalui [Audience](https://console.cloud.google.com/auth/audience) → Test users → Add users → Save sesuai [panduan Google](https://developers.google.com/workspace/guides/configure-oauth-consent). Jika jendela Google tidak kembali ke aplikasi, pilih **Ulangi login YouTube** di tab Clipforge. Hasil sesi lama akan diabaikan. Pembatalan login juga bisa memicu penolakan akses.

Untuk Facebook, buka **Media sosial → Akun → Facebook → Tautkan Halaman saja → Hubungkan Akun**. Biarkan tab ini terbuka selama login. Izinkan akses ke Halaman yang Anda kelola di Meta, lalu kembali ke tab Clipforge dan pilih **Tautkan** pada nama Halaman. Kartu Facebook akan menampilkan nama Halaman setelah tautan berhasil. Membuka `/oauth.html` secara langsung hanya menampilkan petunjuk login.

- **Tautkan Halaman saja** meminta `pages_show_list` dan menyimpan identitas Halaman untuk draf tanpa menyimpan token Facebook. Menautkan ulang dengan pilihan ini menggantikan koneksi sebelumnya.
- **Terbitkan Reels** menambahkan `pages_read_engagement` dan `pages_manage_posts`. Pastikan akun boleh membuat konten di Halaman tersebut.
- **Reels dan statistik** juga meminta `pages_manage_engagement` dan `read_insights`. Pastikan pengguna dapat menganalisis performa Halaman sesuai [persyaratan Video Insights](https://developers.facebook.com/docs/graph-api/reference/video/video_insights/). Klik **Hubungkan ulang**, setujui izin, lalu tautkan kembali Halaman yang sama. Mengubah pilihan saja belum mengubah izin.

Jika Meta menampilkan **Invalid Scopes: pages_read_user_content**, [Meta mensyaratkan izin ini](https://developers.facebook.com/docs/permissions/) untuk `pages_manage_engagement`. Untuk statistik, buka [Meta App Dashboard](https://developers.facebook.com/apps/) → **Kasus penggunaan** → **Manage everything on your Page** → **Sesuaikan** → **Izin dan fitur**. Tambahkan `pages_read_user_content`, batalkan login lama dan hubungkan ulang dengan **Reels dan statistik**.

Jika hanya perlu mengunggah video, klik **Coba Terbitkan Reels saja** saat menunggu login statistik, atau pilih **Terbitkan Reels** lalu hubungkan ulang. Koneksi sebelumnya tetap tersimpan sampai Anda menautkan Halaman pada sesi baru.

Backend memeriksa masa berlaku token setiap menit dan saat akun digunakan. YouTube dan [TikTok](https://developers.tiktok.com/doc/oauth-user-access-token-management/) menggunakan refresh token bila tersedia. [Facebook](https://developers.facebook.com/docs/facebook-login/guides/access-tokens/get-long-lived/) memakai token Halaman jangka panjang. Login ulang bila izin dicabut atau akses kedaluwarsa. Token manual hanya untuk sesi berjalan dan menggantikan koneksi OAuth. **Lepas akun** menghapus koneksi lokal. Kelola pencabutan izin di platform.

Ketika backend dimulai ulang, hanya jadwal mendatang dengan semua identitas akun yang berhasil dipulihkan yang dilanjutkan. Kiriman terputus memerlukan pemeriksaan. Untuk hasil yang belum pasti, lihat akun langsung agar video tidak terkirim dua kali.

### Kalender dan statistik

- **Kalender** menampilkan draf, jadwal dan riwayat sesuai waktu lokal browser. Pilih tanggal hari ini atau mendatang, lalu klik **Postingan baru** di samping tanggal dan pilih video. **Simpan draf** mencatat tanggal rencana tanpa mengirim. **Jadwalkan** memerlukan akun tujuan dan konfirmasi. Batalkan jadwal untuk mengedit ulang.
- **Statistik** menampilkan kiriman dari Clipforge yang sudah mempunyai ID platform. Klik **Perbarui statistik** untuk mengambil data terbaru. Filter tanggal memilih kiriman berdasarkan waktu kirim. Angka menunjukkan total sepanjang usia kiriman. Pilih metrik untuk mengurutkan performa.
- [YouTube](https://developers.google.com/youtube/v3/docs/videos#statistics) memberikan tayangan, suka dan komentar yang tersedia. [Facebook Reels](https://developers.facebook.com/docs/graph-api/reference/video/video_insights/) menggunakan jumlah pemutaran termasuk pemutaran ulang. [TikTok](https://developers.tiktok.com/doc/tiktok-api-v2-video-query/) memerlukan ID video publik setelah publikasi dan moderasi. Definisi tayangan tiap platform berbeda.
- Tanda **—** berarti metrik tidak tersedia. Jika sinkronisasi gagal, dashboard mempertahankan data terakhir beserta waktu pengukuran dan menampilkan peringatan.

Setiap tujuan menerima video melalui API terpisah. Gambar JPG dan SRT terpisah tetap tersedia di **Siapkan unggahan**. Draf dari proyek merujuk ke hasil render. Pertahankan video sumber dan hasil render hingga pengiriman selesai.

### Performa hook

1. Di **Media sosial → Statistik**, klik **Perbarui statistik** untuk kiriman publik dari hasil render Clipforge. Buka **Isi retensi** bila dasbor platform menyediakan rata-rata persentase video yang ditonton. Nilai retensi diisi manual. Biarkan kosong bila tidak tersedia.
2. Di **Cari momen cepat** atau **Cari highlight**, buka **Performa hook**, pilih platform, lalu klik **Bandingkan & urutkan**. Lihat perubahan skor dan kontribusi suka, komentar, bagikan serta retensi. Klik **Urutan awal** untuk mengembalikan daftar.
3. Periksa klip yang dicentang sebelum render. Pembanding tidak mengubah pilihan, rentang klip atau antrean. Urutan awal dipertahankan bila riwayat yang sebanding belum cukup.
4. Untuk memeriksa akurasi, buka **Media sosial → Statistik**, pilih satu platform lalu klik **Uji skor hook**. Laporan memakai seluruh tanggal pada akun aktif. Periksa berapa klip yang memenuhi syarat dan berapa video terpisah yang sudah dapat diuji. Hasil yang belum tersedia tidak dihitung sebagai nol.

[Cara menghitung skor dan syarat pembanding](backend/HOOK_PERFORMANCE.md)

## Perbaikan otomatis
Opsi **Perbaiki klip secara otomatis** aktif secara bawaan untuk klip otomatis. Setelah evaluasi pertama, aplikasi dapat menyesuaikan batas cerita, posisi wajah, waktu subtitle dan level audio. Jika ada perbaikan yang bisa dicoba, aplikasi membuat maksimal satu render tambahan dari video sumber.

Buka rincian perbaikan untuk membandingkan skor sebelum dan sesudah. MP4 dan SRT awal tetap bisa diunduh jika versi baru terpilih. Matikan opsi ini untuk menghemat waktu CPU atau gunakan editor manual untuk menetapkan sendiri posisi dan rentang. Lihat [panduan perbaikan otomatis](backend/REFINEMENT.md).

## Evaluasi kualitas klip
Setiap MP4 baru diperiksa otomatis setelah render. Buka **Kualitas** pada kartu hasil atau riwayat antrean untuk melihat keutuhan cerita, pembukaan, keterbacaan subtitle, posisi wajah dan audio. Klik waktu pada kartu untuk memeriksa bagian terkait di MP4.

Setelah seluruh render satu video selesai, aplikasi mengurutkan klip berdasarkan kelayakan publikasi dan skor kualitas. **Prioritas tinjauan** berarti masih ada bagian yang perlu diperiksa. Penilaian kualitas tidak memicu unggahan. Pengiriman atau penjadwalan dilakukan terpisah di **Media sosial**. Lihat [cara penilaian dan hasil pengujian](backend/CLIP_QUALITY.md).

## Analisis multimodal
Seleksi otomatis memadukan transkrip, intensitas suara dan pergantian adegan. Untuk mengaktifkan juga indikasi tawa, teriakan dan perubahan ekspresi wajah, jalankan `python media_models.py` sekali dari folder `backend` dengan lingkungan Python proyek aktif. Unduhan sekitar 21 MB. Setelah itu pemrosesan berjalan lokal.

Di **Cari highlight**, pilih **Analisis alur, audio dan video** untuk meninjau kandidat tanpa merender. Buka **Potensi viral** lalu klik waktu untuk memeriksa sinyal di video. Skor membantu membandingkan momen pada satu rekaman. Lihat [bobot, keterbatasan dan hasil uji](backend/MULTIMODAL.md).

## Klip berdasarkan alur cerita
Saat seleksi berjalan di antrean, aplikasi memeriksa percakapan sebelum dan setelah momen menarik. Aplikasi mencoba menyertakan pembukaan, konflik, klimaks, dan penutup dalam 20–60 detik. Klik penanda **Alur cerita** di cuplikan atau MP4 untuk memeriksa waktunya. Jika penutup belum teridentifikasi, periksa akhir klip sebelum publikasi.

Untuk bantuan AI, jalankan Ollama dengan model `qwen2.5:1.5b` di komputer yang sama. Saat model tidak tersedia, penilaian tetap berjalan memakai aturan dialog dan sinyal multimodal. Gunakan `CLIP_CONTEXT_AI=0` di `backend/.env` untuk mematikan permintaan konteks otomatis ke Ollama. Lihat [cara pemilihan dan pengujian alur cerita](backend/STORY.md).

## Antrean pekerjaan
Klik **Antrekan … video baru · Adaptif** untuk memproses semua video yang baru diunggah, atau mulai dari tab Transkrip dalam proyek. Transkripsi, Fokus streamer dan render MP4 berjalan bergantian sesuai urutan masuk. Di **Pengaturan CPU dan RAM**, pilih 1–4 thread per tahap dan batas minimum RAM tersedia sebelum pekerjaan berikutnya dimulai. Pengguna versi sebelumnya perlu memperbarui dependensi dari `backend/requirements.txt` untuk memasang `psutil`.

Panel menampilkan estimasi waktu selesai, RAM backend dan RAM tersedia. Pilih **Riwayat dan hasil MP4 → Buka hasil** untuk mengunduh hasil setelah memuat ulang halaman. Baca [panduan antrean, pemulihan dan pengujian](backend/JOB_QUEUE.md).

## Transkripsi lokal
Aplikasi memakai Faster-Whisper `small` pada CPU dengan `int8`, dua thread secara bawaan dan satu worker. Deteksi aktivitas suara (VAD) membagi audio di jeda sekitar 800 ms dengan batas sekitar 20 detik per rentang.

Mode bawaan **Adaptif · hemat CPU** memilih bahasa Indonesia atau Inggris per rentang. Jika deteksi bahasa atau transkrip awal meragukan, aplikasi memeriksa kedua bahasa. Hasil encoder yang sama bisa dipakai kembali di dalam rentang tersebut. Pilih **Selalu cek ID + EN** untuk menjalankan cara lama, misalnya saat meninjau percakapan yang sering berganti bahasa. Kolom `language_routing` dalam JSON mencatat jumlah rentang, dekode dan penggunaan ulang encoder. Lihat [pengukuran CPU dan WER](backend/ADAPTIVE_LANGUAGE.md).

Untuk segmen yang saling menutupi setidaknya separuh durasi segmen yang lebih pendek, layanan memilih kandidat dengan skor tertinggi. Skor memakai log probabilitas rata-rata dengan penalti untuk pengulangan dan kemungkinan hening. Jika kedua bahasa menghasilkan frasa sama yang panjangnya minimal dua kata dan satu rentang termuat secara unik dalam rentang lain, layanan memakai batas waktu yang lebih sempit. Ini membantu mencegah satu kandidat menghapus ujaran lain di awal atau akhir rentang.

Progres transkripsi standar diperbarui otomatis. Klik **Jeda** untuk menyimpan rentang ucapan yang sedang diproses dan berhenti sebelum rentang berikutnya. Setelah jeda atau restart backend, pilih **Lanjutkan** di tab **Transkrip**. **Mulai ulang** membuang checkpoint dan menjalankan transkripsi dari awal. Lihat [panduan pemulihan dan hasil uji](backend/TRANSCRIPTION_RESUME.md).

JSON menyimpan waktu asli, teks dan bahasa setiap segmen terpilih. `language_segment_counts` menghitung segmen per bahasa. Klik **Ulangi transkripsi** untuk menerapkan perubahan pada proyek lama. Lihat [hasil pengujian seleksi per segmen](backend/BILINGUAL_COMPARISON.md#seleksi-per-segmen).

Dua kali inferensi per rentang dapat memperlambat video dengan banyak jeda. Model diunduh saat pertama dipakai dan audio diproses lokal. Untuk perangkat terbatas, atur `WHISPER_MODEL_SIZE=base` atau `tiny` di `backend/.env` lalu restart backend. Pemilihan bahasa masih bisa keliru saat dua orang berbicara bersamaan atau bahasa berganti tanpa jeda.

## Cari highlight
Setelah transkripsi selesai, pilih **Cari highlight** untuk meninjau hingga lima cuplikan berdurasi 20–60 detik. Putar video asli melalui **Pratinjau**, centang cuplikan lalu klik **Simpan pilihan**. Anda dapat meminta Qwen mengurutkan beberapa cuplikan dengan Ollama lokal. Lihat [panduan dan batasan seleksi highlight](backend/HIGHLIGHTS.md).

## Subtitle otomatis

Gunakan **Template subtitle** di hasil pencarian cepat, **Subtitle untuk klip otomatis**, atau editor 9:16. Pilih **Podcast**, **Gaming**, atau **Edukasi**. Buka **Atur tampilan dan simpan** untuk mengubah font, ukuran, warna, posisi dan batas baris. Pilih **Sorot kata** untuk mengatur warna sorotan. Simpan hingga 12 template di peramban. Lihat [cara memakai template dan memeriksa hasil MP4](backend/SUBTITLES.md#template-subtitle-dinamis).

Di **Cari highlight**, centang cuplikan dan klik **Simpan pilihan**. Buka **Pratinjau** untuk memutar video dengan subtitle. Tombol **SRT** dan **VTT** mengunduh subtitle dengan waktu relatif terhadap awal cuplikan. Simak [cara sinkronisasi dan batas akurasinya](backend/SUBTITLES.md).

## Video vertikal 9:16
Pada highlight yang sudah disimpan, klik **Atur video 9:16 dan render MP4**. Pilih **Vertikal** untuk mengikuti wajah atau gerakan, atau **Gaming** untuk menempatkan kamera di atas gameplay. Untuk mengoreksi perpindahan kamera, matikan pelacakan dan tandai posisi pada beberapa waktu. Tinjau posisi, atur subtitle, klik **Antrekan render MP4**, lalu **Unduh MP4** setelah selesai.

**Resolusi MP4** tersedia di editor, Klip otomatis, dan Cari momen cepat. Pilih 720 × 1280 untuk render ringan atau 1080 × 1920 untuk Full HD. Keduanya menggunakan 30 fps. Di Cari momen cepat, atur juga **Unduhan** hingga 1080p jika dibutuhkan. Membesarkan sumber kecil tidak menambah detail asli. Baca [panduan crop dan render](backend/VERTICAL_RENDER.md) untuk pengaturan manual, batas pelacakan dan pengukuran RAM.

**[Gerak dan audio](backend/CLIP_EFFECTS.md)** menyediakan zoom otomatis, transisi pudar, dua musik latar dan tiga efek suara. Semua efek awalnya mati. Di editor klip, atur waktu zoom, tambahkan musik MP3 atau WAV berizin, lalu dengarkan pratinjau empat detik. Opsi peredaman otomatis mengurangi volume musik selama dialog berdasarkan waktu transkrip.

Di **Enkode MP4**, pilih Standar, [Cepat · eksperimen](backend/VERTICAL_RENDER.md#enkode-mp4-cepat) atau Ukuran kecil untuk editor tunggal. Mode cepat juga tersedia untuk kelompok dan dapat menghasilkan berkas lebih besar. [Uji rekaman streamer nyata](backend/STREAMER_E2E.md) memuat perbandingan waktu, RAM, kualitas gambar dan ukuran berkas.

### Gaya referensi

Di **Cari highlight**, simpan pilihan dan buka **Atur video 9:16 dan render MP4 → Gaya referensi**. Pilih berkas lokal berizin (2 detik atau lebih, maksimal 48 MiB) lalu klik **Analisis gaya**. Clipforge memeriksa hingga 8 detik pertama tanpa audio. Pilih bagian yang menampilkan teks, zoom dan pergantian adegan yang ingin Anda jadikan contoh.

Tinjau perkiraan font, warna, animasi teks, tempo, zoom dan pudar. Ubah pengaturan lalu pilih **Cek gaya** atau **Coba gaya · 4 dtk**. **Simpan preset** menyimpan parameter di peramban agar bisa dimuat pada klip lain. **Terapkan gaya** memperbarui editor klip saat ini. Anda tetap menentukan kapan render dimulai.

Tempo mengatur panjang frasa subtitle dan ritme zoom tanpa memotong percakapan. [Panduan dan batas deteksi](backend/VERTICAL_RENDER.md#gaya-referensi).

### Subtitle sumber dan kamera Gaming

Buka **Subtitle dalam MP4** di pengaturan render atau editor klip. **Deteksi teks sumber** menghindari subtitle ganda. Kamera Vertikal otomatis tanpa efek zoom dapat menggunakan Layar utuh jika teks sumber akan terpotong. Periksa ukuran teks sebelum render. Gunakan **Selalu tambah subtitle** atau **Jangan tambah subtitle** untuk menentukan sendiri. Panel Gaming mencari wajah yang muncul berulang di sudut layar. [Panduan pengaturan dan batas deteksi](backend/VERTICAL_RENDER.md#deteksi-teks-sumber-dan-wajah-streamer).

### Grafis bergerak

Grafis otomatis bersifat opsional. Di **Cari momen cepat → Pengaturan render** atau **Klip otomatis**, buka **Grafis otomatis**. Pilih Podcast, Komedi, Gaming atau Edukasi. Atur intensitas, warna, kutipan pembuka, sorotan kata, gerak subtitle dan nama kanal. **Atur template dan grafis per klip** memungkinkan satu klip memakai gaya lain atau mematikan grafis. Simpan gaya untuk dipakai lagi di peramban yang sama.

Di **Animasi grafis**, coba ASS dinamis untuk label dan kata penting, [Canvas selektif](backend/VERTICAL_RENDER.md#canvas-eksperimental) atau pemilihan otomatis menurut CPU dan RAM. Pasang modul opsional di backend untuk memakai Canvas. Tinjau peringatan waktu baca di **Cek bingkai**. ASS standar tetap menjadi bawaan.

Untuk meninjau satu klip, buka **Cari highlight**, simpan pilihan, lalu buka **Atur video 9:16 dan render MP4 → Grafis bergerak**. Pilih **Grafis otomatis** atau **Atur manual**. Dalam mode manual, sunting judul dan kata yang akan disorot. Geser **Waktu pratinjau** ke giliran pembicara, tambahkan label, lalu isi nama dan waktu tampilnya.

Pilih **Cek bingkai** untuk melihat posisi, waktu tampil, dan jumlah grafis yang dilewati. Klik waktu pada daftar untuk melihat grafis itu atau putar **Pembuka 4 dtk** sebelum mengantrekan render. Periksa wajah saat kamera bergerak cepat. [Panduan grafis bergerak](backend/VERTICAL_RENDER.md#grafis-bergerak) menjelaskan perkiraan waktu dan batas deteksi wajah.

### AI Editor dengan perintah teks

Di **Cari highlight**, simpan pilihan lalu buka **Atur video 9:16 dan render MP4**. Tulis perintah di **AI Editor** atau klik tombol contoh untuk menyusun beberapa perubahan.

> Zoom 12% detik 3-5, subtitle podcast kuning di bawah, transisi hitam 0,5 detik dan musik santai 15%.

1. Periksa **Usulan perubahan**. Editor membaca pola perintah dalam bahasa Indonesia di peramban. Teks tetap lokal. Jika ada bagian yang belum dikenali, perbaiki bagian itu sebelum menerapkan usulan.
2. Klik **Lihat bingkai** untuk satu gambar atau putar cuplikan 720p dengan audio hingga empat detik. Pilih bagian awal, sekitar zoom, akhir atau posisi saat ini. Waktu dihitung dari awal klip. Jika RAM terbatas, coba satu bingkai. Tunggu antrean aktif selesai untuk mencoba cuplikan.
3. Klik **Terapkan perubahan** atau **Batal**. **Urungkan perintah** memulihkan pengaturan sebelumnya hingga Anda melakukan penyuntingan manual berikutnya. Periksa hasilnya lalu klik **Antrekan render MP4**. Urungkan tidak membatalkan pekerjaan yang sudah masuk antrean.

Lihat [pola perintah dan batas pengaturan](backend/VERTICAL_RENDER.md#perintah-teks) untuk contoh lain.

## Kamus adaptif
Saat menyunting draf di **Pulihkan dialog**, centang kata yang perlu diingat. Whisper akan memakai hingga enam istilah sebagai petunjuk pada transkripsi berikutnya. Secara bawaan, istilah hanya berlaku di proyek yang sama. Buka **Kamus adaptif** untuk melihat, melupakan, atau menonaktifkan istilah. Lihat [cara kerja dan hasil uji](backend/ADAPTIVE_VOCABULARY.md).

## Pulihkan dialog
Jika ada ucapan yang terlewat atau salah, buka **Pulihkan dialog** di tab **Transkrip**. Pilih celah atau segmen, lalu pilih gaya Indonesia informal, campuran Jawa, atau campuran Sunda. Klik **Buat pratinjau**, dengarkan audio dan koreksi draf sebelum menyimpannya. Fitur ini juga tersedia jika transkripsi awal gagal. Lihat [panduan dan hasil uji](backend/DIALOGUE_REVIEW.md).

## Fokus streamer (uji coba)
Untuk video dengan dialog game dan komentar berbahasa Indonesia, [siapkan Pyannote lokal](backend/STREAMER_FOCUS.md) lalu buka **Fokus streamer** di tab **Transkrip**. Masukkan waktu mulai dan akhir dalam detik saat hanya streamer yang berbicara. Klik **Transkripsi fokus**, lalu buka **Antrean** untuk melihat status dan **Lihat transkrip** setelah selesai.

Transkripsi bilingual tetap menjadi pilihan standar. Hasil fokus disimpan terpisah dan menjadi transkrip aktif. Suara game yang bersamaan masih bisa ikut terbaca. Lihat [hasil pengujian dan kebutuhan memori](backend/STREAMER_FOCUS.md#hasil-pengujian) serta [eksperimen awal](backend/DIARIZATION_WER.md).

### Uji pemisahan suara bersamaan
[Laporan pemisahan suara](backend/OVERLAP_SEPARATION.md) membandingkan empat campuran terkontrol dan cuplikan dari dua video gameplay asli. Pemisahan membantu pada campuran terkontrol, tetapi meningkatkan jumlah kesalahan pada rekaman asli secara keseluruhan. Skrip eksperimen berjalan terpisah dari aplikasi.

### Uji ekstraksi suara target
[Evaluasi VoxLock INT8 dan FP32](backend/TARGET_SPEAKER_EXTRACTION.md) membandingkan contoh suara streamer dan suara pengganggu, kesalahan kata serta beban CPU. Eksperimen berjalan secara lokal dan terpisah dari API.

### Contoh suara utuh 3–10 detik
[Uji lintas kreator dan petunjuk skrip](backend/CONTINUOUS_SPEAKER_SAMPLES.md) membandingkan pemilihan tiga detik ucapan dengan penggabungan beberapa jendela. Tersedia alat lokal untuk mendengarkan cuplikan sebelum dan sesudah ekstraksi. Transkripsi standar aplikasi tetap sama.

### Pemilihan transkrip adaptif
[Hasil validasi dan cara menjalankan eksperimen](backend/ADAPTIVE_TRANSCRIPT_SELECTION.md) membandingkan transkrip asli dengan ekstraksi suara berdasarkan tumpang tindih, keyakinan Whisper dan indikasi kata hilang. Pada delapan rekaman uji, pemilih mengurangi empat kesalahan dibandingkan audio asli dengan biaya CPU hampir dua kali lipat. Fitur ini belum aktif di aplikasi.

[Integrasi evaluasi Fokus Streamer](backend/FOCUS_ADAPTIVE_VALIDATION.md) menguji versi kedua pada sepuluh rekaman tambahan dan membandingkan dialog gameplay dengan transkripsi bilingual. Pengamatan opsional di worker tidak mengubah teks atau waktu tampil. Penggantian transkrip secara otomatis belum diaktifkan.

[Uji satu kali dekode pada gameplay asli](backend/SINGLE_PASS_FOCUS.md) membandingkan konteks pendek dan panjang, perlindungan kata di batas dua suara, serta waktu CPU pada audio yang sama. Pemisahan otomatis masih berada di tahap evaluasi.

[Konteks panjang dan kosakata gaming Indonesia](backend/GAMING_CONTEXT.md) tersedia sebagai opsi Fokus Streamer. Audio asli menjadi sumber teks. Petunjuk istilah dan pengamatan ekstraksi dinonaktifkan secara default karena manfaat pada cuplikan baru belum konsisten.

[Deteksi risiko kesalahan transkripsi](backend/SMART_RETRY.md) menandai bagian yang perlu diperiksa dan membatasi panggilan ulang Whisper. Opsi `FOCUS_SMART_RETRY` masih dinonaktifkan secara bawaan.

[Audit dialog dan uji pemotongan audio](backend/DIALOGUE_ARTIFACTS.md) membahas pengulangan lintas pembicara, kata yang sangat panjang dan hasil transkripsi kosong. Alat eksperimen berjalan offline dan tidak mengubah transkrip aplikasi.

[Pemulihan ucapan yang hilang](backend/GAP_RECOVERY.md) tersedia sebagai opsi uji coba Fokus Streamer. `FOCUS_GAP_RECOVERY=1` memakai Whisper `base` lokal untuk mengisi celah ucapan tanpa mengganti kata lama. Fitur ini nonaktif secara bawaan.

## Batasan dan keamanan
- Impor memerlukan internet. Gunakan hanya video yang boleh Anda unduh dan proses. Aplikasi tidak menggunakan cookie akun atau mencoba membuka video terbatas.
- Durasi sumber maksimal 2 jam dengan batas ukuran 500 MB. Seleksi manual standar mencari hingga 5 kandidat dan Klip otomatis hingga 10 klip berdurasi 20–60 detik. Cari momen cepat menawarkan hingga 30 kandidat dengan maksimal 10 pilihan render.

## Tahap yang sudah tersedia
1. Fondasi proyek, API, dan database lokal.
2. Impor file video berizin dan validasi FFprobe.
3. Transkripsi lokal dengan Faster-Whisper CPU.
4. Seleksi highlight dari dialog, suara dan gambar dengan analisis lokal.
5. Pratinjau subtitle dan unduhan SRT atau WebVTT.
6. Crop vertikal 9:16 dan ekspor MP4 dengan FFmpeg.
7. Draf unggahan per klip, thumbnail vertikal dan paket ZIP.
8. Kelola postingan dan pengiriman lintas platform dari satu video.
9. Login OAuth, pembaruan token, kalender konten dan statistik per kiriman.

Inferensi berjalan berurutan pada CPU agar sesuai untuk perangkat dengan RAM terbatas.
