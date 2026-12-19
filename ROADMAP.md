# Prioritas pengembangan Clipforge

Terakhir ditinjau 19 Desember 2026 pada `92aa743`. [Progres dan cara menjalankan](PROJECT_PROGRESS.md) · [Panduan kerja](AGENTS.md)

**Arah produk yang telah disampaikan pengguna** adalah klip dengan pembuka kuat, terutama humor yang menyertakan konteks dan punchline, waktu tunggu singkat, serta pemakaian CPU dan RAM yang ringan. Pilihan 60 detik harus menghasilkan 60 detik dalam mode tepat. Pertahankan pilihan dialog fleksibel. Daftar di bawah adalah rekomendasi untuk dipilih sesuai kebutuhan pengguna berikutnya. Belum ada mandat untuk mengaktifkan eksperimen, melakukan publikasi atau merilis ke produksi.

## Prioritas pertama — nilai kualitas humor dari perspektif penonton

**Masalah.** Penanda tawa memberi petunjuk lokasi lelucon. Tawa bisa berasal dari penonton atau muncul setelah konteks hilang. Memaksa durasi tepat juga dapat memasukkan topik baru. Pengukuran terdahulu hanya memeriksa batas takarir.

1. Bekukan hasil saat ini untuk pembanding. Ambil beberapa rekaman baru berizin dari pembicara berbeda, termasuk dialog cepat, humor tanpa tanda tawa, tawa latar dan pergantian topik. Pisahkan data pengembangan dan data uji.
2. Bandingkan fokus Umum dan Humor memakai sumber, rentang dan target yang sama. Bandingkan mode Tepat dan Fleksibel secara terpisah. Untuk setiap pilihan, simpan ID sampel anonim, waktu, pengaturan dan alasan skor. Simpan materi privat di luar Git.
3. Acak urutan peninjauan. Nilai apakah lima detik pertama menarik, konteks dapat dimengerti, punchline terbayar, akhir tidak menggantung dan kandidat tidak mengulang topik. Laporkan berapa dari lima pertama yang layak serta jumlah kandidat tersedia jika kurang dari lima. Jangan mengisi kekurangan dengan duplikat.
4. Mulai dengan perubahan ringan pada `backend/humor_hooks.py` dan `backend/quick_clips.py`. Untuk durasi tetap, pertimbangkan beberapa posisi awal di dalam bab yang mempertahankan lelucon utuh. Kurangi nilai jika topik berubah setelah tawa. Hindari pemindaian ulang seluruh media.
5. Terima perbaikan bila penilaian pada rekaman terpisah membaik, pilihan durasi tetap valid, dan biaya CPU serta memori masih sebanding. Jika bukti campuran, tampilkan per kasus dan pertahankan perilaku yang sudah diuji.

**Uji regresi** berada di `test_humor_hooks.py`, `test_quick_clips.py`, `test_highlights.py`, `test_subtitles.py` dan `test_vertical.py` di bawah `backend/tests/`. Periksa durasi nyata 15, 30 dan 60 detik, ujung bab, sumber lebih pendek, SRT parsial, takarir bertumpuk, perubahan fokus dengan cache dan render ulang pilihan lama.

## Pilihan lanjutan yang hemat sumber daya

| Urutan usulan | Perubahan | Cara menilai dan batas |
|---|---|---|
| 1 | Umpan balik lokal per kandidat | Tombol cocok atau kurang cocok dengan alasan seperti konteks hilang, punchline terpotong, berulang. Awali dengan pencatatan dan opsi hapus. Sebelum mengubah peringkat, ukur hasil pada episode baru. Hindari menyimpan transkrip lengkap atau token untuk tujuan ini. |
| 2 | Variasi antarklip | Pertahankan penyaringan interval dan kemiripan frasa yang sudah ada. Tambahkan pemeriksaan kata penting pada kandidat teratas agar satu topik tidak mendominasi. Ukur keragaman dan jumlah klip layak. |
| 3 | Pratinjau pembuka sekitar 5 detik | Gunakan sumber lokal bila ada. Pertahankan tautan waktu sebagai alternatif. Jangan memicu unduhan penuh hanya untuk melihat pembuka. |
| 4 | Kurangi biaya impor baru | Uji pengambilan rentang video berizin, gabungkan rentang berdekatan dan ukur byte, waktu serta kegagalan. Jaga pemetaan waktu asli, audio, SRT, batas keyframe, penggunaan ulang dan ekspor ulang. Sediakan jalur unduhan penuh ketika sumber tidak mendukungnya. |
| 5 | Konfirmasi reaksi lewat audio | Jika data teks kurang, periksa hanya bagian pendek di sekitar kandidat dari sumber lokal. Bandingkan terhadap teks saja. Jangan menambah beban untuk semua pencarian. |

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
