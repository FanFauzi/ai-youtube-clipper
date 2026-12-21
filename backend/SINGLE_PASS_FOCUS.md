# Batas kata dan satu kali dekode pada gameplay asli

**15 Desember 2026.** Pertahankan mode evaluasi. Konteks panjang membantu transkripsi, tetapi dampak ekstraksi pada rekaman asli belum konsisten. Mode pengamatan Fokus Streamer tetap opsional. Jalur satu dekode hanya digunakan oleh skrip evaluasi, tanpa perubahan pada teks pengguna, API atau jalur bilingual.

## Dua mekanisme yang diuji

**Perlindungan kata pada mode pengamatan.** Ketika kedua transkrip tersedia, pemilih memeriksa waktu dan urutan kata. Kata berprobabilitas minimal 0,85 dilindungi bila kurang dari 30% durasinya masuk tumpang tindih. Kemunculan yang cocok harus berada dalam toleransi 450 ms dan mengikuti urutan asli. Pemilih menerima hingga tiga bagian berurutan untuk kata yang terpisah saat dekode. Satu kemunculan tidak dapat melindungi dua pengulangan. Waktu tidak valid mempertahankan transkrip asli. Pemeriksaan panjang dan deteksi pengulangan tetap berlaku.

Ada pengecualian untuk transkrip yang tampaknya terputus sebelum bagian bertumpuk. Transkrip awal harus memiliki paling banyak dua kata, skor di bawah −1 dan berakhir minimal 750 ms sebelum tumpang tindih pertama yang panjangnya minimal satu detik. Kandidat harus lolos pemeriksaan keandalan, mempunyai sedikitnya lima kata, skor setidaknya sama, dan setidaknya dua kata berprobabilitas 0,75 atau lebih yang beririsan dengan rentang itu. Ucapan singkat yang sah masih dapat keliru dianggap terputus. Karena itu perubahan ini hanya menghasilkan saran di mode pengamatan.

Pada data pengembangan [versi sebelumnya](FOCUS_ADAPTIVE_VALIDATION.md), delapan rekaman pertama tetap 26 kesalahan dari 97 kata. Pada sepuluh rekaman berikutnya, hasil berubah dari 53 menjadi 47 dari 151 kata. Seluruh perbaikan berasal dari kasus 201, saat transkrip dua kata berakhir sebelum suara bertumpuk. Contoh ini digunakan untuk mengembangkan aturan sehingga tidak dapat menjadi bukti generalisasi.

**Ekstraksi satu dekode.** Keputusan diambil dari audio dan interval pembicara sebelum Whisper berjalan. Jalur ini tidak dapat menggunakan probabilitas kata yang baru tersedia setelah dekode. Ia melindungi awal dan akhir bunyi melalui transisi kosinus sepanjang maksimum 100 ms. Di tengah rentang, audio asli tetap memiliki bobot 18%. Sampel di luar rentang tidak disentuh. Jika keluaran tidak sejajar, tidak valid, terlalu lemah atau terlalu kuat, seluruh jendela kembali ke audio asli sebelum memanggil Whisper. Kegagalan Whisper tidak memicu dekode kedua.

Pengujian menjalankan jalur ini dahulu dan mencatat jumlah pemanggilan. Pembanding audio asli dijalankan terpisah sesudahnya. Untuk sinyal identik, pembanding memakai kembali hasil yang sama. Laporan juga memutar ulang pemilih dengan dua kandidat untuk diagnosis terpisah. Hasil pemilih tersebut tidak dihitung sebagai hasil satu dekode.

## Rekaman dan batas interpretasi

Semua cuplikan menggunakan suara yang sudah ada dalam video tanpa tambahan campuran. Digunakan Whisper small INT8 CPU dua thread, beam 1, bahasa sesuai trek, transkripsi dengan waktu kata dan VoxLock 1.3.1 INT8. Uji mencakup empat sumber kreator dari enam video. Sebagian rekaman telah digunakan pada eksperimen sebelumnya. Rentang baru dari video yang sama tidak dianggap kreator independen baru.

| Sumber | Contoh suara, detik | Cuplikan, detik | Acuan |
|---|---|---|---|
| [Windah GTA](https://youtu.be/UtxufCJJJX4?t=41) | 0,20–4,20 | 41–48, 48–56,30, 56,30–59 | Ucapan target 41–59. Rentang 47,20–49,02 hanya untuk pemeriksaan tambahan |
| [Windah RDR2](https://youtu.be/hsROEAYZGz0?t=5) | 13,25–16,50 | 5,70–10,68 dan 33,50–36,70 | Acuan lama hanya pada cuplikan pertama, akhir ucapan mungkin tidak lengkap |
| [MrBeast Gaming QQV](https://youtu.be/QQV-0OUGxGs?t=7) | 0,10–3,20 | 7–15, 15–22, 25–35, 35–45, 45–53, 53–61 | Dialog sulih suara Indonesia |
| [MrBeast Gaming sebelumnya](https://youtu.be/ymCHX_Dcc-U?t=25) | 7,50–17,50 | 25–33, 33–41 | Dialog sulih suara Indonesia |
| [Oroboro dan Fratm](CONTINUOUS_SPEAKER_SAMPLES.md#gameplay-dari-dua-kreator-lain) | 18–28 dan 6–16 | 40–48, 72–80 dan 30–38, 60–68 | Kontrol bahasa Inggris tanpa teks manual. Atribusi dan lisensi mengikuti sumber tertaut |

Untuk Windah, waktu tumpang tindih dihitung dari giliran pembicara tersimpan dengan memilih target melalui contoh suara. Pada video lain, dipakai segmentasi Community-1 per cuplikan sehingga identitas target belum terverifikasi. Empat cuplikan Inggris tidak memicu ekstraksi. Hasil ini menguji jalur tanpa perubahan audio dan tidak membuktikan akurasi saat pembicara bertumpuk.

Teks acuan berasal dari pengguna dan memiliki waktu perkiraan. Pada QQV salinan takarir dihapus, pengulangan asli dipertahankan dan interval 22–25 dikeluarkan. Acuan QQV awal dan toko memiliki batas waktu kasar. Hasil dialog mencakup beberapa suara. WER memakai normalisasi proyek tanpa menyamakan ejaan angka, singkatan atau bahasa percakapan. Acuan khusus GTA enam kata pada detik 56,30–59 dinilai terpisah untuk menghindari penghitungan ganda. Uji pendek tetap tiga kesalahan pada enam kata tersebut.

## Hasil per interval

Potongan pendek memakai ambang 200 ms, dengan konteks pemisahan hingga sepuluh detik. Percobaan lanjutan mempertahankan konteks kalimat 15–20 detik, melewati rentang di bawah 400 ms dan membatasi masukan pemisah ke sekitar satu detik tambahan di tiap sisi, minimal tiga detik bila tersedia. Puncak sinyal estimasi dibatasi sebelum pencampuran. Perubahan ini dirancang setelah melihat kegagalan awal GTA. Kolom di bawah berisi jumlah kesalahan kata. Bandingkan tiap metode dengan audio asli yang memiliki segmentasi sama.

| Acuan | Kata | Asli pendek | Selektif pendek | Asli panjang | Selektif panjang |
|---|---:|---:|---:|---:|---:|
| Windah GTA | 29 | 18 | 20 | 16 | 15 |
| Windah RDR2 | 7 | 5 | 5 | — | — |
| QQV 7–22 | 35 | 21 | 21 | 21 | 21 |
| QQV 25–45 | 70 | 21 | 23 | 20 | 18 |
| QQV 45–61 | 31 | 11 | 11 | 6 | 8 |
| MrBeast sebelumnya | 42 | 12 | 12 | 11 | 11 |

Pada GTA dua kesalahan berkurang saat memperpanjang konteks audio asli, lalu satu kesalahan lagi berkurang setelah ekstraksi. Kata “jet” masih keliru dikenali. Walau WER GTA turun dari 55,17% menjadi 51,72% pada jendela panjang, jumlah kata yang terhapus naik dari 3 menjadi 7. Simulasi perlindungan kata menolak penggantian itu. Pada empat rentang dialog MrBeast, jumlah kesalahan dengan konteks panjang tetap 58 dari 178 kata (32,58%) dengan atau tanpa ekstraksi. Dua perbaikan pada detik 25–45 diimbangi dua kesalahan tambahan pada 45–61. Perbaikan konteks tanpa ekstraksi dibanding potongan pendek menurunkan kesalahan dari 65 menjadi 58. Hasil ini tidak menjamin perbaikan pada dialog lain.

## Biaya dan keputusan rilis

Jalur pendek menjalankan 18 dekode untuk 18 jendela (127 detik audio termasuk cuplikan diagnosis yang beririsan). Waktu proses 350,58 detik dan CPU 633,17 detik, dibandingkan 243,38 dan 448,64 detik untuk kontrol. Enam jendela menggunakan ekstraksi, dua kembali ke audio asli karena risiko puncak sinyal melampaui batas, sisanya tidak memenuhi ambang. Jalur panjang menjalankan lima dekode untuk lima jendela (85 detik). Waktu proses 94,76 detik dan CPU 170,41 detik. Kontrol panjang tanpa ekstraksi membutuhkan 73,39 dan 137,75 detik. Ekstraksi menambah 23,7% CPU dibandingkan kontrol yang memakai konteks sama.

Jika hanya menghitung 85 detik audio yang persis sama dalam kedua percobaan, CPU metode selektif turun dari 436,94 detik untuk 11 potongan pendek menjadi 170,41 detik untuk lima jendela panjang (61,0% lebih rendah). CPU kontrol asli juga turun dari 277,92 menjadi 137,75 detik. Penghematan berasal dari gabungan perubahan jumlah dekode, ambang waktu dan panjang audio yang dipisahkan. Efek masing-masing belum dipisahkan.

Waktu proses mencakup persiapan sinyal dan Whisper, termasuk pemuatan awal VoxLock bila dipanggil. Penghitungan CPU mencakup semua thread. Pengukuran satu kali tanpa pemuatan Whisper, deteksi tumpang tindih yang sudah tersedia, I/O atau proses API. Total pada 127 detik dan 85 detik tidak dibandingkan langsung karena cakupan audionya berbeda.

Kriteria yang masih perlu dibuktikan sebelum penggantian teks di produksi adalah penurunan WER yang berulang untuk ucapan target pada video kreator lain, tanpa kenaikan penghapusan kata dan dengan biaya CPU yang dapat diterima. Gunakan contoh suara tunggal yang diverifikasi dan pisahkan acuan tiap penutur. Pertahankan pengamatan tanpa perubahan teks sampai ada hasil tersebut.

## Reproduksi lokal

Gunakan lingkungan dan aset lokal yang disiapkan melalui [petunjuk tahap pengamatan](FOCUS_ADAPTIVE_VALIDATION.md#uji-lokal), termasuk variabel PowerShell `$app`, `$focus`, `$exp`, `FOCUS_VOXLOCK_DIR` dan `PYTHONPATH`. Jalankan dari folder `backend`. Skrip persiapan memakai WAV lokal berizin beserta `gta_turns.json` dan `rdr_turns.json` dari eksperimen sebelumnya. Lokasi dan interval tertera di `prepare_single_pass.py`.

```powershell
$base = "$exp/adaptive_validation/single_pass"
& $app "$exp/prepare_single_pass.py"
& $focus "$exp/detect_adaptive.py" --base $base
& $app "$exp/benchmark_single_pass.py"
& $app "$exp/benchmark_single_pass.py" --context
```

Untuk penilaian, simpan `answers.json` lokal dalam `$base` berupa daftar objek seperti contoh format ini. Isi teks dengan acuan yang sesuai.

```json
[
  {"name": "windah_gta", "scope": "target", "clips": ["gta41", "gta48", "gta56"], "text": "<ucapan target>"},
  {"name": "mr_dialog", "scope": "dialogue", "clips": ["qqv25", "qqv35"], "text": "<seluruh dialog>"}
]
```

Gunakan `target` untuk satu pembicara, `dialogue` untuk semua suara dan `diagnostic` untuk pemeriksaan yang tidak masuk total. Laporan panjang hanya menilai kombinasi berurutan dalam `GROUPS`. Tahap pengukuran menolak referensi utama yang menghitung ulang interval yang sama. Kasus tanpa acuan dikecualikan dari WER. File hasil sementara dan teks tetap lokal.

```powershell
& $app "$exp/report_single_pass.py"
& $app "$exp/report_single_pass.py" --context
& $app "$exp/report_focus_validation.py" --boundaries --base "$exp/adaptive_validation" "$exp/adaptive_validation/validation2"
& $app -m unittest discover -s tests -q
& $app "$exp/test_single_pass_report.py"
```

Laporan `short_report.json` dan `context_report.json` membedakan `selected` (keputusan audio sebelum dekode) dari `v2` dan `boundary` (simulasi dengan dua kandidat). Opsi `--boundaries` menulis `boundary_report.json` baru sehingga evaluasi lama tetap tersedia. Pengujian ulang akan menimpa hasil lokal dengan nama sama.
