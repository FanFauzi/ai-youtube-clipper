# Validasi hook, tipografi dan performa publikasi

Pengujian 20 Desember 2026 memakai kode `3c08d62` tanpa mengubah pemeringkatan, mengaktifkan server lokal atau mengirim konten ke platform. Hasil berikut memisahkan cakupan pencarian, penilaian editorial, pengenalan visual dan perilaku penonton.

## Cakupan pencarian humor

Gunakan takarir otomatis Indonesia melalui `quick_clips.youtube_source`. Jalankan `quick_clips.candidates` tanpa kata kunci sampai akhir video, dengan target 60 detik, `hook` bernilai `humor` atau `general`, `duration_mode` bernilai `fixed` atau `flexible` serta `refine_hooks` mati dan aktif. Takarir daring dapat berubah. Angka berikut memakai pemeringkatan bawaan tanpa pergeseran manual atau audio.

| Sumber | Baris dengan penanda tawa | Baris berakhir . ! ? | Humor tepat | Humor fleksibel | Umum tepat |
|---|---:|---:|---:|---:|---:|
| Podcast A mulai 17:50 | 34 | 591 | 6 | 9 | 21 |
| Gameplay B | 37 | 154 | 5 | 9 | 6 |
| [Ngobrol Sama Pelawak](https://www.youtube.com/watch?v=_A0z0ymj15s) | 0 | 0 | 0 | 0 | 30 |
| [Obrolan Orang Pendiam](https://www.youtube.com/watch?v=ugXvB39C9JU) | 0 | 0 | 0 | 0 | 28 |

A dan B pernah digunakan untuk kajian transkripsi. Dua episode publik tambahan baru digunakan dalam pengujian ini. Pada dua episode tersebut, penyempurnaan peringkat juga tidak menghasilkan kandidat Humor. Ada 15 dan 9 baris dengan kata perubahan arah. Tanpa tawa, aturan juga memerlukan pertanyaan, konteks dan skor yang cukup. Nol kandidat tidak menjelaskan ada atau tidaknya lelucon dalam video.

Untuk menguji ketergantungan pada format takarir, salin segmen ke memori, hapus pola `humor_hooks.LAUGH` atau tanda baca `[.!?]`, rapikan spasi dan lewati baris kosong. Pertahankan waktu baris lainnya. Pada A dan B, menghapus penanda tawa menghilangkan seluruh kandidat Humor di kedua mode durasi. Hanya menghapus tanda baca menyisakan 3 kandidat di A dan 1 di B pada masing-masing mode.

## Lima teratas per sumber

Peninjauan teks oleh asisten memakai 28 interval unik berdurasi tetap dan 29 interval fleksibel dari A dan B. Urutan ditukar sebelum melihat peringkat. Setiap rentang identik dinilai sekali per mode. Empat kriteria terdiri dari pembuka yang menarik, konteks yang bisa dipahami, punchline yang berkaitan dan penutup yang tidak menggantung atau masuk topik baru. Klip lulus jika keempatnya terpenuhi. Takarir yang menyentuh batas klip dapat mencakup kata di luar potongan.

| Pengaturan | Podcast A | Gameplay B | Total |
|---|---:|---:|---:|
| Umum tepat | 0/5 | 0/5 | 0/10 |
| Humor tepat | 0/5 | 1/5 | 1/10 |
| Humor tepat dengan penyempurnaan | 0/5 | 1/4 | 1/9 |
| Umum fleksibel | 0/5 | 0/5 | 0/10 |
| Humor fleksibel | 1/5 | 3/5 | 4/10 |
| Humor fleksibel dengan penyempurnaan | 1/5 | 3/5 | 4/10 |

Pada Humor tepat bawaan, 6 dari 10 memiliki konteks dan punchline. Sebagian beralih topik sebelum detik ke-60. Sepuluh kandidat Humor fleksibel bawaan berdurasi 7,78–23,68 detik. Gunakan opsi ini bila durasi boleh berubah. Pertahankan mode Tepat untuk permintaan tepat 60 detik.

Sampel berasal dari dua sumber dengan kandidat. Banyak rentang saling beririsan. Tidak ada anotasi manusia independen, pemeriksaan intonasi, daftar semua lelucon atau ukuran retensi untuk sampel ini. Hasil mengukur kelayakan awal dan belum mengukur berapa banyak lelucon yang terlewat. Uji berikutnya perlu mencakup dialog tanpa penanda tawa dan penilaian penonton yang tidak melihat skor.

## Tipografi di luar ekspor Clipforge

Buat MP4 H.264 melalui FFmpeg `drawtext` tanpa memakai preset Clipforge. Gunakan berkas Windows Arial Bold, Verdana Bold, Trebuchet MS Bold, Georgia Bold dan Impact. Jalankan setiap font dengan teks Indonesia putih, tepi hitam 3 piksel, tengah horizontal, posisi atas teks pada 70% tinggi, 12 fps dan CRF 21. Panggil `reference_style.analyze` tanpa riwayat ekspor. Bandingkan nama font yang disarankan dengan berkas sumber. Jika teks tidak ditemukan, hitung sebagai gagal.

| Kelompok | Teks ditemukan | Nama font tepat |
|---|---:|---:|
| Dua latar polos dan satu pola bergerak, 2 detik | 14/15 | 4/15 |
| Tiga potongan rekaman nyata, teks ditambahkan secara terkontrol, 3 detik | 14/15 | 4/15 |
| Total | 28/30 | 8/30 |

Resolusi dan ukuran font berturut-turut 540 × 960 pada 36 piksel, 960 × 540 pada 30 piksel dan 432 × 768 pada 31 piksel. Tiga potongan rekaman yang sama tanpa teks tambahan tidak memicu deteksi. Keenam contoh Impact dikenali, Arial dan Verdana masing-masing satu. Heuristik visual hanya dapat menghasilkan Arial, Verdana dan Impact. Georgia dan Trebuchet MS belum bisa dipilih otomatis melalui jalur ini.

Ini pengujian font berlabel buatan di luar aplikasi. Generalisasi ke video jadi milik editor lain masih membutuhkan contoh berlabel. Untuk saat ini periksa font secara manual. Hasil pemulihan konfigurasi ekspor lokal identik tidak digabung ke angka di atas.

## Engagement dan retensi

Pemeriksaan lokal memakai statistik tersimpan dalam mode baca saja. Belum ada pasangan lintas episode yang dapat dinilai. Tayangan, jumlah suka dan retensi tidak dapat saling menggantikan. Pertahankan pemeringkatan opsional. Ikuti [prosedur pengukuran](HOOK_PERFORMANCE.md#uji-skor-hook) setelah umur kiriman dan jumlah tayangan memenuhi syarat. Siapkan setidaknya tiga sumber per kelompok pembanding dan satu episode uji berikutnya. Catat retensi pada waktu pengamatan jika platform menyediakannya.

Sebanyak 47 tes terarah lulus di SQLite terisolasi untuk `test_humor_hooks.py`, `test_quick_clips.py`, `test_reference_style.py` dan `test_hook_performance.py`. Pengujian ini memeriksa perilaku program. Hasil statistik penonton tetap memerlukan data publikasi nyata.

## Uji lanjutan kalimat dan font

Perbandingan `dc8cb04` dengan `52009b7` memakai empat sumber di atas. Teks dan waktu blok otomatis cocok dengan data sebelumnya. Waktu kata membagi 1.728 blok podcast A menjadi 2.097 dan 318 blok gameplay B menjadi 434. Dua episode tanpa tanda baca tidak menghasilkan pemisahan. Hasil pencarian tanpa penyempurnaan tetap identik pada empat sumber untuk Humor tepat dan fleksibel 60 detik.

Dengan penyempurnaan aktif, periksa lima hasil pertama per sumber. Gunakan penanda penutup yang sama untuk menilai kedua versi, yaitu akhir blok setelah pemisahan berdasarkan waktu kata, bertanda baca penutup atau akhir keterangan suara dan tidak menggantung menurut aturan teks. Ini berbeda dari ukuran jarak terhadap sembarang tepi takarir. Satu pemanasan diikuti lima pengukuran bergantian pada fungsi pencarian.

| Humor tepat 60 detik | Sebelum | Sesudah |
|---|---:|---:|
| Penutup berjarak maksimal 250 ms dari penanda akhir, A dan B | 3/10 | 8/10 |
| Penutup tepat pada penanda atau maksimal 250 ms sesudahnya, A dan B | 3/10 | 4/10 |
| Klip berakhir di dalam blok takarir asli, A dan B | 9/10 | 8/10 |
| Median waktu setelah reaksi, A dan B | 34,10 dtk | 34,12 dtk |
| Median CPU / waktu berlalu A | 94 / 94 ms | 156 / 145 ms |
| Median CPU / waktu berlalu B | 31 / 36 ms | 31 / 42 ms |

Empat dari delapan penutup yang dekat dengan penanda masih sedikit terlalu awal. Dua sumber tanpa tanda baca tetap memberi masing-masing dua usulan kontras. Tidak ada bukti peningkatan kelucuan atau retensi dari pengukuran waktu ini. Uji FFmpeg pada takarir otomatis sintetis yang memuat dua kalimat di blok terakhir mempertahankan ID 2000–62000, 1.800 bingkai pada 720 × 1280, serta audio dan video 60 detik. SRT dimulai pada 0,300 detik dan berakhir pada 60,000 tanpa memuat topik berikutnya.

Pada 30 kombinasi font, latar dan ukuran di atas, pengenalan naik dari 8/30 ke 30/30. Tiga kontrol tanpa teks tambahan tidak memicu usulan. Pada 10 contoh tambahan dengan teks kuning di bagian atas, font reguler dan dua tata letak lain, 9/10 dikenali. Satu contoh Georgia 27 piksel tidak terdeteksi. Kedua kontrol tambahan juga tidak memicu usulan. Sampel ini dibuat dengan FFmpeg dan font Windows setempat. Uji video jadi dari aplikasi lain masih diperlukan.

Pada tiga cuplikan dua detik, median waktu analisis setelah pemanasan berubah dari 281–327 ms ke 358–413 ms. Tambahan pada setiap pasangan berkisar 73–93 ms. Pengukuran pertama termasuk penyiapan contoh huruf memerlukan 730 ms pada putaran ini. Biaya bergantung pada perangkat dan beban aplikasi lain.

Sebanyak 375 tes backend dengan SQLite terisolasi dan 28 tes frontend lulus, termasuk pemeriksaan ESLint dan build. Uji panel di Chrome dengan respons simulasi memeriksa tampilan pada lebar 1.366 dan 390 piksel serta penerapan font yang diganti manual.
