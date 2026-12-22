# Prioritas pengembangan Clipforge

Diperbarui 22 Desember 2026. [Progres dan cara menjalankan](PROJECT_PROGRESS.md) · [Panduan kerja](AGENTS.md)

**Kesembilan tahap memiliki implementasi inti.** [Hasil uji teknis](PROJECT_PROGRESS.md#uji-prioritas-utama-pada-20-desember-2026) mencakup audio, impor rentang, ketepatan waktu, ekspor 1080p, dua mode antrean dan pemulihan gaya. Berikutnya nilai kelayakan lima pembuka teratas pada episode baru, cek font video luar dan kumpulkan statistik penonton pada umur kiriman yang sebanding. Pertahankan pembanding opsional sampai buktinya cukup.

**21 Desember.** [Uji pembuka tanpa skor](backend/QUICK_CLIPS.md#uji-pembuka-tanpa-skor) tersedia di Cari momen cepat. Perbandingan acak Umum dan Humor mencatat hasil per kriteria sebelum penyesuaian peringkat. Panel [validasi lintas episode](backend/QUICK_CLIPS.md#validasi-pembuka-lintas-episode) membandingkan laporan tanpa mengubah peringkat. Berikutnya kumpulkan penilaian pengguna pada episode independen dan tinjau topik berulang. Urutan utama tetap berlaku.

[Urutan pribadi](backend/QUICK_CLIPS.md#urutan-pribadi-dari-pilihan-klip) tersedia sebagai percobaan lokal. Validasi berikutnya memerlukan pasangan Cocok dan Kurang cocok dari episode latihan dan laporan v2 dari episode uji berbeda. Simpan hasil melalui **Simpan di Uji pembuka**. Bandingkan kelayakan posisi pertama, keberhasilan tiga teratas dan urutan pasangan sebelum mempertimbangkan perubahan bawaan.

## Urutan pengembangan

[Uji lanjutan 20 Desember](backend/VALIDATION_2026_12_20.md#uji-lanjutan-kalimat-dan-font) mencakup waktu kata dan pencocokan lima font lokal. Berikutnya periksa kata terpotong dengan mendengarkan rekaman independen, terutama saat takarir tidak bertanda baca. Uji font pada video jadi dari editor lain dengan nama font yang diketahui. Pemeringkatan berdasarkan statistik tetap opsional sampai ada cukup episode pembanding.

Prioritas dan kompleksitas mengikuti usulan pengguna. Urutan dalam setiap kelompok mempertimbangkan manfaat langsung, fitur yang sudah ada, ketergantungan teknis, dan beban perangkat. Kolom terakhir berisi pekerjaan yang diusulkan.

| Urutan | Pengembangan | Prioritas | Kompleksitas | Kondisi saat ini dan sasaran berikutnya |
|---|---|---|---|---|
| 1 | AI Highlight Discovery · 20–30 kandidat | Tinggi | Sedang | [Cari momen cepat](backend/QUICK_CLIPS.md) mendukung 30 kandidat, pratinjau dan penilaian lokal. Pemeringkatan baru tersedia untuk uji. Validasi editorial masih terbuka. |
| 2 | Subtitle dinamis dan template | Tinggi | Sedang | [Tiga preset dan lima font](backend/SUBTITLES.md#template-subtitle-dinamis) dengan ukuran, warna, posisi vertikal dan penyimpanan lokal. Pencarian cepat menyediakan penyuntingan batas klip dan pergeseran subtitle hingga dua detik. |
| 3 | Batch generation hingga 10 klip | Tinggi | Sedang | Jalur cepat dan [Klip otomatis](backend/AUTO_CLIPS.md) mendukung 10 klip, template per klip dan render ulang. Kedua mode antrean lulus uji 10 klip per mode. Impor rentang pilihan tersedia sebagai opsi uji coba. |
| 4 | Render 1080p dan smart reframing | Tinggi | Sedang | [Render vertikal](backend/VERTICAL_RENDER.md) tersedia pada 720 × 1280 dan 1080 × 1920. Pelacakan membedakan pergantian adegan dan editor menerima hingga 12 titik fokus manual. Evaluasi lebih lanjut pada dialog nyata. |
| 5 | Auto zoom, transisi, musik dan SFX | Menengah | Sedang | [Gerak dan audio](backend/CLIP_EFFECTS.md) mendukung zoom otomatis atau terjadwal, transisi awal dan akhir, musik dengan peredaman, serta satu efek suara per klip. Tinjau hasil pada percakapan nyata. |
| 6 | AI Editor berbasis perintah teks | Menengah | Tinggi | [Editor per klip](backend/VERTICAL_RENDER.md#perintah-teks) mendukung perintah Indonesia untuk zoom, subtitle, transisi dan musik. Tersedia pratinjau satu bingkai, video dengan audio dan urungkan. Uji variasi kalimat dari pengguna. |
| 7 | AI Motion Graphic | Menengah | Tinggi | [Grafis bergerak](backend/VERTICAL_RENDER.md#grafis-bergerak) mendukung empat preset, penempatan otomatis, label manual, pratinjau per klip dan pengaturan untuk 10 klip. Dua putaran masing-masing 10 klip 1080p lulus pemeriksaan ekspor. Deteksi teks sumber, pelacakan wajah di sudut dan sorotan sesuai konteks tersedia. Tersedia [eksperimen Canvas pada latar judul](backend/VERTICAL_RENDER.md#canvas-eksperimental). [Uji 10 ekspor 60–120 detik](PROJECT_PROGRESS.md#optimasi-canvas-dan-10-ekspor-berurutan) lulus. Delapan menampilkan judul, dua melewatinya. [Animasi dialog, mode otomatis dan enkode cepat](PROJECT_PROGRESS.md#animasi-dialog-dan-enkode-cepat) lulus pemeriksaan teknis pada dua sumber. Validasi keterbacaan oleh penonton dan ambang CPU/RAM di perangkat lain sebelum mengubah bawaan. Lanjutkan uji subtitle sebagian, kamera berpindah dan dialog kreator lain. |
| 8 | Reference Style Editing | Menengah | Tinggi | [Gaya referensi](backend/VERTICAL_RENDER.md#gaya-referensi) memulihkan pengaturan ekspor identik dan memperkirakan gaya video lain. Periksa nama font hasil estimasi sebelum menyimpan preset. |
| 9 | Optimasi skor berdasarkan performa postingan | Lanjutan | Tinggi | [Performa hook](backend/HOOK_PERFORMANCE.md) membandingkan interaksi dan retensi manual pada akun yang sama. Pembanding per kandidat tersedia secara opsional. Dampak pada respons penonton belum diukur. |

**Alasan urutan.** Template didahulukan karena jalur cepat sudah dapat merender 10 klip. Satu preset yang diuji pada satu klip dapat dipakai di seluruh kelompok. Editor teks bisa memakai kontrol yang sudah tersedia sebelum grafis bergerak dikembangkan. Analisis referensi kemudian dapat menggunakan kontrol dan template yang sama. Pengumpulan data performa bisa disiapkan lebih awal, sedangkan perubahan skor menunggu data yang memadai.

## Prioritas tinggi — kualitas dan produksi klip

### 1. Seleksi kandidat dan kualitas humor

**Status 20 Desember.** Pembanding awal `92bdb18` telah dicatat. Versi `4d7c995` menyediakan pemilihan awal humor, penalti pergantian topik, variasi lima teratas, penilaian lokal yang bisa dihapus dan pratinjau lima detik. [Hasil per sumber](backend/QUICK_CLIPS.md#uji-pemeringkatan-19-desember-2026) menunjukkan bahwa pengaturan durasi tepat masih bisa memotong takarir. Versi `3c08d62` menambahkan pembanding audio lokal dan saran jeda yang bisa ditinjau. Opsi `refine_hooks` tetap nonaktif secara bawaan. Penilaian editorial lintas episode masih diperlukan.

**Masalah.** Penanda tawa memberi petunjuk lokasi lelucon. Tawa bisa berasal dari penonton atau muncul setelah konteks hilang. Memaksa durasi tepat juga dapat memasukkan topik baru. Pengukuran terdahulu hanya memeriksa batas takarir.

1. Bekukan hasil saat ini untuk pembanding. Ambil beberapa rekaman baru berizin dari pembicara berbeda, termasuk dialog cepat, humor tanpa tanda tawa, tawa latar dan pergantian topik. Pisahkan data pengembangan dan data uji.
2. Bandingkan fokus Umum dan Humor memakai sumber, rentang dan target yang sama. Bandingkan mode Tepat dan Fleksibel secara terpisah. Untuk setiap pilihan, simpan ID sampel anonim, waktu, pengaturan dan alasan skor. Simpan materi privat di luar Git.
3. Acak urutan peninjauan. Nilai apakah lima detik pertama menarik, konteks dapat dimengerti, punchline terbayar, akhir tidak menggantung dan kandidat tidak mengulang topik. Laporkan berapa dari lima pertama yang layak serta jumlah kandidat tersedia jika kurang dari lima. Jangan mengisi kekurangan dengan duplikat.
4. Periksa kasus saat beberapa posisi awal dalam bab tetap memotong kalimat. Bandingkan dengan mode fleksibel dan catat selisih durasi. Hindari pemindaian ulang seluruh media.
5. Terima perbaikan bila penilaian pada rekaman terpisah membaik, pilihan durasi tetap valid, dan biaya CPU serta memori masih sebanding. Jika bukti campuran, tampilkan per kasus dan pertahankan perilaku yang sudah diuji.

**Uji regresi** berada di `test_humor_hooks.py`, `test_quick_clips.py`, `test_highlights.py`, `test_subtitles.py` dan `test_vertical.py` di bawah `backend/tests/`. Periksa durasi nyata 15, 30 dan 60 detik, ujung bab, sumber lebih pendek, SRT parsial, takarir bertumpuk, perubahan fokus dengan cache dan render ulang pilihan lama.

**Pekerjaan pendukung** disisipkan ke tahap terkait agar satu fitur tidak dihitung dua kali.

| Tahap | Perubahan | Cara menilai dan batas |
|---|---|---|
| 1 | Umpan balik lokal per kandidat | Tombol cocok atau kurang cocok dengan alasan seperti konteks hilang, punchline terpotong, berulang. Awali dengan pencatatan dan opsi hapus. Sebelum mengubah peringkat, ukur hasil pada episode baru. Hindari menyimpan transkrip lengkap atau token untuk tujuan ini. |
| 1 | Variasi antarklip | Pertahankan penyaringan interval dan kemiripan frasa yang sudah ada. Tambahkan pemeriksaan kata penting pada kandidat teratas agar satu topik tidak mendominasi. Ukur keragaman dan jumlah klip layak. |
| 1 | Pratinjau pembuka sekitar 5 detik | Gunakan sumber lokal bila ada. Pertahankan tautan waktu sebagai alternatif. Jangan memicu unduhan penuh hanya untuk melihat pembuka. |
| 1, opsional | Pemeriksaan audio | Tersedia untuk lima teratas. Bandingkan hasil penilaian manusia terhadap urutan teks saja. Kenaikan volume juga bisa berasal dari musik. |
| 2 | Penyuntingan waktu | Tersedia pada pencarian cepat dengan durasi terkunci atau fleksibel. Uji waktu WebVTT, MP4 dan SRT sudah dilakukan. |
| 3 | Kurangi biaya impor baru | Tersedia penggabungan rentang berdekatan, pemetaan waktu sumber dan cadangan unduhan penuh. Ukur ulang waktu dan tingkat kegagalan pada lebih banyak sumber. |

### 2–4. Kriteria penerimaan

- **Subtitle dan template.** Versi `45cdb00` sudah diuji dengan teks panjang, dialog cepat, dua pembicara, pemuatan ulang preset, pratinjau FFmpeg dan ekspor. Berikutnya periksa keterbacaan berdasarkan tampilan MP4 aktual dan akurasi waktu sorotan kata.
- **Batch.** Versi `574c9b6` lulus pengujian 1, 5 dan 10 klip, kandidat terbatas, RAM rendah dan pengulangan satu render tanpa kehilangan draf klip lain. Pada uji satu sumber nyata di `3c08d62`, mode normal lebih cepat dan puncak RAM terukur lebih rendah. Ulangi pengukuran dengan urutan mode bergantian.
- **1080p dan pembingkaian.** Versi `9b31b2a` memisahkan resolusi MP4 dari batas unduhan cepat, menyesuaikan penilaian kualitas dan menyertakan uji sintetis. Berikutnya periksa perpindahan fokus pada dialog beberapa pembicara, kilatan cahaya, gerakan cepat dan wajah kecil pada rekaman nyata. Uji ketersediaan unduhan 1080p pada video berizin.

## Prioritas menengah — penyuntingan kreatif

5. **Efek dan audio.** Pratinjau 4 detik dan kombinasi efek dalam satu render sudah diuji pada sumber sintetis. Kontrol efek telah diuji di Chrome. Bandingkan kejelasan ucapan pada video dengan takarir rapat, jeda panjang dan pergantian pembicara. Periksa sambungan musik pendek dan ketepatan penekanan otomatis.
6. **Perintah teks.** Contoh “pakai subtitle kuning dan zoom perlahan pada detik 3–5” sudah diuji. Pembaca pola lokal membatasi perubahan pada parameter yang didukung dan memeriksa durasi klip. Selanjutnya kumpulkan variasi perintah yang sering gagal dipahami dan pertahankan pengujian bahwa perintah tidak memulai render atau publikasi.
7. **Grafis bergerak.** Editor menempatkan elemen di luar area subtitle dan wajah yang terdeteksi. Uji berikutnya perlu mencakup perpindahan kamera cepat, antarmuka game dan beberapa pembicara di layar. Catat tabrakan yang luput dari deteksi dan grafis yang dilewati karena ruang penuh.
8. **Gaya referensi.** Pengukuran lokal memeriksa 48 bingkai atau kurang. Uji berikutnya perlu membandingkan hasil dengan pengaturan asli video berizin pada berbagai resolusi. Catat salah deteksi teks dari logo, animasi singkat yang terlewat, zoom akibat gerakan subjek, serta manfaat preset bagi penyunting.

## Prioritas lanjutan — performa postingan

### 9. Pemeringkatan berdasarkan hasil publikasi

- **Uji skor hook** tersedia di Statistik setelah memilih platform. Pemeriksaan awal dengan publikasi nyata menemukan data yang masih terlalu muda dan hanya satu sumber. Kumpulkan pengukuran pada usia sebanding dari beberapa video lain dan ukur akurasi per metrik pada episode baru. Pertahankan mode opsional sampai hasilnya konsisten.

- Profil pembuka tersimpan bersama tujuan, rentang ekspor dan penanda pengaturan render. Sinkronisasi mengelompokkan pengukuran berdasarkan umur kiriman. Tambahkan retensi manual sesuai waktu pengukuran bila dasbor platform menyediakannya.
- Bandingkan postingan pada platform dan umur publikasi yang sebanding. Pisahkan penilaian pribadi pengguna pada tahap 1 dari tanggapan penonton. Jangan menyimpulkan retensi hanya dari jumlah tayangan.
- Bandingkan urutan usulan dengan skor editorial saat ini tanpa mengubah pilihan pengguna. Uji pada episode terpisah dan pertahankan skor awal saat data belum cukup atau izin statistik tidak tersedia.

## Pengukuran lintas tahap

Untuk setiap percobaan gunakan mesin dan pengaturan yang sama. Pisahkan waktu jaringan, waktu CPU proses, waktu berlalu, puncak RAM serta biaya render. Ulangi pengukuran dan laporkan median, konfigurasi, jumlah sampel serta pencarian pertama dan berulang secara terpisah. Jangan menjadikan GPU, model bahasa besar atau API berbayar sebagai syarat alur dasar.

## Jalur terpisah — suara bertumpuk dan dialog

- Pertahankan pembanding audio asli dan transkripsi adaptif. Untuk evaluasi suara target, pakai contoh solo utuh 3–10 detik yang terpisah dari potongan uji. Sertakan penutur baru dan kejadian halusinasi alami. Lacak bagian solo, tumpang tindih dan ucapan penutur lain.
- Siapkan acuan manual per orang berisi mulai, akhir, teks dan bagian tidak pasti. Pada video `A3IZFzotUs8` pengguna mengonfirmasi pergantian pembicara sebelum detik 23. Batas persisnya belum terverifikasi. Hindari menyatukan seluruh ucapan awal sebagai satu penutur.
- Bandingkan WER, kata hilang di batas, sisipan penutur lain, pengulangan abnormal, koreksi yang salah, jumlah dekode, waktu CPU berulang dan RAM. Tunjukkan jumlah koreksi yang benar-benar diterima. Nol perubahan tidak membuktikan kenaikan akurasi.
- Jika data mendukung, mulai dari observasi `FOCUS_CROSS_TURN=shadow`, lalu pertimbangkan `pilot` hanya pada proyek yang dipilih. Untuk menghentikan pilot, kembalikan ke `off` dan periksa juga `FOCUS_LOCAL_REPAIR` yang independen. Mulai ulang dengan mempertimbangkan antrean. Lihat [pengaturan dan batas](backend/CROSS_TURN.md) dan [validasi alami](backend/NATURAL_DIALOGUE.md).

## Jalur terpisah — publikasi dan keandalan

- Periksa perbedaan kemampuan akun tertaut, izin terbit dan statistik. Simulasikan izin parsial, token kedaluwarsa, pembatalan jadwal serta restart selama pengiriman. Pastikan status tidak pasti tidak memicu kiriman ganda. Catat status uji akun nyata terpisah dari simulasi.
- Uji pemulihan data pada salinan terisolasi sebelum perpindahan komputer. Pastikan jalur media lama, draf, SRT dan MP4 dapat dibuka. Jangan menyalakan dua pengirim dengan salinan basis data dan kredensial aktif yang sama.
- Pertimbangkan uji antarmuka terotomatisasi di repositori untuk desktop dan ponsel. Pemeriksaan Chrome terdahulu menggunakan alat lokal dan belum menjadi rangkaian tes frontend dalam repositori.
- Untuk rilis, periksa selisih cabang terhadap `main`, dependensi instalasi bersih, migrasi SQLite dan rencana pemulihan. Penggabungan ke `main` dan penerbitan konten adalah tindakan tersendiri.

## Catatan setiap perubahan berikutnya

Catat tanggal dan commit, tujuan, jalur yang berubah, data tanpa identitas sensitif, perbandingan sebelum dan sesudah, tes yang dijalankan, risiko yang tersisa, keputusan aktivasi dan cara kembali ke perilaku lama. Pindahkan pekerjaan selesai ke [riwayat proyek](PROJECT_PROGRESS.md).
