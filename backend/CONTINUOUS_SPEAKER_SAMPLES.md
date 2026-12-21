# Contoh suara utuh untuk ekstraksi selektif

**Keputusan** — pertahankan audio asli bila tidak ada tumpang tindih yang terdeteksi. Pemilihan tiga detik dari contoh utuh layak diuji lebih jauh. Penggabungan banyak jendela meningkatkan biaya tanpa manfaat yang konsisten. Kode produksi tidak berubah.

Eksperimen 14 Desember 2026 melanjutkan [pengujian VoxLock](TARGET_SPEAKER_EXTRACTION.md). Pengujian memakai CPU, dua thread, VoxLock v2 INT8, audio mono 16 kHz. Semua perubahan berada di skrip eksperimen.

## Contoh yang diuji

[Antarmuka VoxLock](https://pypi.org/project/voxlock/1.3.1/) menerima contoh suara minimal tiga detik. Pada versi 1.3.1, masukan encoder berukuran tepat 48.000 sampel. Pustaka memilih tiga detik dengan energi tertinggi jika contoh lebih panjang. Eksperimen memakai tujuh kondisi.

| Kondisi | Cara memakai rekaman |
|---|---|
| `repeat2` | Kontrol lama. Dua detik pertama diulang hingga tiga detik. |
| `first3` | Tiga detik pertama secara utuh. |
| `loud10` | Pilihan bawaan dari sepuluh detik. |
| `stable6`, `stable10` | Pilih tiga detik berurutan dari enam atau sepuluh detik. Utamakan ucapan aktif yang levelnya mendekati median dan hindari lonjakan yang hampir terpotong. |
| `full6`, `full10` | Cakup seluruh contoh dengan dua atau empat jendela tiga detik. Ratakan gelombang hasil tiap jendela dengan bobot sama. |

Pemilih stabil memakai interval 20 ms, deteksi ucapan Silero dan syarat sedikitnya separuh jendela berisi ucapan. Pilihan perlu ditinjau jika pembicara lain terdengar dalam contoh. Keseluruhan contoh `full10` dicakup dengan awal sekitar 0, 2,33, 4,67 dan 7 detik. Beberapa bagian contoh masuk ke dua jendela. Audio hasil menggantikan audio asli hanya pada rentang tumpang tindih, dengan transisi 20 ms di tepinya. Seluruh metode memakai batas tumpang tindih yang sudah ditentukan.

## Gameplay dari dua kreator lain

Dua rekaman baru terpisah dari video Windah dan tidak dipakai pada uji sebelumnya. Audio berasal dari 32 MiB pertama masing-masing video berikut.

- [Oroboro’s Dark Souls II Parry Tips](https://commons.wikimedia.org/wiki/File:Oroboro%E2%80%99s_Dark_Souls_II_Parry_Tips.webm) dari Bandai Namco Entertainment America, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Contoh 18–28 detik. Cuplikan penilaian mulai pada 31, 53, 93 dan 108,5 detik.
- [Let's Play 0 A.D.](https://commons.wikimedia.org/wiki/File:Let%27s_Play_0_AD.webm) dari Fratm, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Contoh 6–16 detik. Cuplikan penilaian mulai pada 25, 48, 75 dan 82,6 detik.

Agar dampak suara pengganggu dapat diukur, setiap cuplikan 3,2 detik dicampur dengan audio gameplay lain selama 0,4–2,8 detik relatif terhadap cuplikan. Urutan pengganggu adalah Age of Empires IV, The Witcher 3, Blackwood Crossing dan Fantastic Contraption dari [sumber beserta lisensi pengujian awal](OVERLAP_SEPARATION.md#hasil-campuran-terkontrol). Level target relatif terhadap pengganggu masing-masing 0, −3, +3 dan 0 dB. Pasangan kedua kreator menggunakan potongan pengganggu yang sama. Enam kasus pertama menjadi dasar eksplorasi. Dua cuplikan terakhir ditambahkan setelah membandingkan pemilih satu jendela, berasal dari dua video yang sama.

Kedua rekaman sudah memuat audio game dan suara kreator. Acuan sinyal adalah audio gameplay sebelum penambahan gangguan, bukan trek mikrofon bersih. SI-SDR dihitung hanya pada sampel dengan aktivitas suara di kedua trek. Semakin positif perubahannya, semakin mirip keluaran dengan rekaman sebelum gangguan ditambahkan. Tidak ada takarir manual yang tersedia untuk mengukur WER kedua kreator. Hasil ini tidak memastikan bahwa percakapan asli di dalam game sudah hilang atau transkripsi lebih akurat.

### Kualitas sinyal dan beban CPU

Ada 12,10 detik aktivitas serentak yang terdeteksi pada delapan cuplikan. Rata-rata dan median memberi setiap kasus bobot sama. Kolom waktu menjumlahkan biaya pemisahan dan penggabungan untuk 25,6 detik audio, termasuk pemrosesan contoh oleh encoder. Biaya deteksi suara, pemilihan referensi, pemuatan model, baca tulis dan transkripsi dikecualikan. Angka dihitung satu kali per kondisi. Jendela yang identik diproses sekali dan waktu yang sama dimasukkan ke setiap metode terkait. Memori puncak proses sekitar 299 MiB.

| Metode | Rata-rata ΔSI-SDR | Median | Membaik | Waktu proses | Waktu CPU |
|---|---:|---:|---:|---:|---:|
| Kontrol dua detik | +7,17 dB | +9,73 dB | 6/8 | 33,36 dtk | 53,53 dtk |
| Tiga detik pertama | +7,83 dB | +10,12 dB | 6/8 | 33,92 dtk | 55,47 dtk |
| Paling keras dari 10 detik | +8,14 dB | +9,96 dB | 7/8 | 33,92 dtk | 56,58 dtk |
| Stabil dari 6 atau 10 detik | +8,69 dB | +9,73 dB | 7/8 | 33,44 dtk | 56,25 dtk |
| Seluruh 6 detik | +6,50 dB | +8,83 dB | 6/8 | 65,91 dtk | 110,91 dtk |
| Seluruh 10 detik | +7,21 dB | +8,72 dB | 6/8 | 128,32 dtk | 221,17 dtk |

Kedua panjang contoh stabil memilih sampel yang sama untuk setiap kreator, yakni detik 18,64–21,64 pada Oroboro dan 7,32–10,32 pada Fratm. Keduanya dihitung sebagai satu perbandingan. Pada enam campuran awal, pemilih stabil mencapai rata-rata +9,23 dB dan pemilih bawaan +9,76 dB. Peringkat berbalik setelah dua kasus tambahan, terutama karena cuplikan terakhir Oroboro yang hanya menyumbang 0,32 detik aktivitas serentak.

| Metode | Oroboro (4 kasus) | Fratm (4 kasus) |
|---|---:|---:|
| Kontrol dua detik | +7,60 dB | +6,73 dB |
| Paling keras | +8,23 dB | +8,04 dB |
| Stabil | +10,06 dB | +7,31 dB |

Pemilih stabil menurunkan kualitas sebesar 3,01 dB pada cuplikan kedua Fratm. Pemilih paling keras menurunkan kualitas sebesar 2,86 dB pada cuplikan terakhir Oroboro. Hasil belum cukup untuk menetapkan satu metode terbaik bagi semua kreator.

## Transkripsi asli Windah

Contoh suara 0,20–10,20 detik dari video GTA dipakai untuk GTA dan RDR2 karena keduanya memiliki streamer yang sama. Tidak ada bagian acuan yang muncul dalam contoh. Pemilihan contoh lintas video ini juga mengubah kondisi awal RDR2. Kontrol dua detik di sini berbeda dari [eksperimen sebelumnya](TARGET_SPEAKER_EXTRACTION.md) yang memakai contoh pendek dari masing-masing rekaman. Tidak ada suara tambahan yang dicampur pada uji ini.

| Metode | Kesalahan GTA | Kesalahan RDR2 | WER dari 13 kata |
|---|---:|---:|---:|
| Audio asli | 3 | 5 | 61,54% |
| Kontrol dua detik | 3 | 7 | 76,92% |
| Tiga detik pertama | 4 | 5 | 69,23% |
| Paling keras dari 10 detik | 2 | 5 | 53,85% |
| Stabil dari 6 detik | 4 | 7 | 84,62% |
| Stabil dari 10 detik | 4 | 5 | 69,23% |
| Seluruh 6 detik | 5 | 5 | 76,92% |
| Seluruh 10 detik | 5 | 7 | 92,31% |

Hanya satu kesalahan berkurang relatif terhadap audio asli dengan pilihan paling keras. Hasil tersebut menyamai skor terbaik pada eksperimen sebelumnya. Kata “pesawat” kembali dikenali, “jet” masih keliru. Cuplikan tanpa acuan manual dikeluarkan dari WER. Sampel kecil ini tidak memastikan akurasi umum pada video Indonesia.

## Pengujian tambahan MrBeast Gaming

[Video yang diberikan pengguna](https://youtu.be/ymCHX_Dcc-U?t=25) tidak digunakan saat merancang pemilih jendela. Kami menguji dua trek terpisah. Contoh suara selalu diambil dari trek yang sedang diuji pada detik 7,50–17,50. Trek bahasa Indonesia berisi suara sulih suara sehingga hasil tidak mengukur kecocokan suara asli kreator dengan bahasa lain.

### Trek Indonesia pada detik 25–41

Acuan pengguna memuat tujuh kalimat, 42 kata. Tanda baca dan kapitalisasi diabaikan sesuai `wer.py`. Skor utama mempertahankan ejaan pengguna. Tidak ada identitas pembicara di setiap kalimat sehingga WER mengukur kecocokan seluruh percakapan dengan acuan yang diberikan.

Pyannote memberi satu label pada giliran yang terdeteksi pada bagian ini. Tidak ada irisan dua label. Pemisahan yang bergantung pada irisan otomatis akan mempertahankan rekaman asli. Untuk menguji dampak intervensi, skrip juga memproses keseluruhan rentang 25–41 detik yang ditandai pengguna sebagai satu interval. Ini uji terpisah dengan batas manual. Hasilnya tidak menunjukkan bahwa dua suara selalu aktif bersamaan selama 16 detik.

| Perlakuan detik 25–41 | Kesalahan | WER | Waktu ekstraksi | Waktu CPU |
|---|---:|---:|---:|---:|
| Audio asli atau tanpa irisan terdeteksi | 11 | 26,19% | — | — |
| Kontrol dua detik | 14 | 33,33% | 18,46 dtk | 33,67 dtk |
| Tiga detik pertama | 22 | 52,38% | 18,45 dtk | 33,66 dtk |
| Paling keras dari 10 detik | 17 | 40,48% | 17,54 dtk | 32,62 dtk |
| Stabil dari 6 detik | 15 | 35,71% | 18,52 dtk | 33,70 dtk |
| Stabil dari 10 detik | 14 | 33,33% | 17,65 dtk | 32,70 dtk |
| Seluruh 6 detik | 22 | 52,38% | 36,97 dtk | 67,38 dtk |
| Seluruh 10 detik | 23 | 54,76% | 72,26 dtk | 133,84 dtk |

Dengan audio asli, Whisper menghasilkan delapan penggantian, satu penghapusan dan dua penyisipan. Tiga detik pertama serta penggabungan seluruh contoh menghilangkan masing-masing 19 kata acuan. Mengganti “bersar” menjadi “besar” dan “ngak” menjadi “nggak” dalam pemeriksaan tambahan mengurangi satu kesalahan di setiap kondisi tanpa mengubah peringkat. Tidak ada kondisi pemrosesan penuh yang meningkatkan kecocokan dengan acuan seluruh dialog.

### Trek asli berbahasa Inggris

Pyannote mendeteksi irisan pada detik 56,792–57,298 dalam cuplikan 56–59 detik. Semua strategi ekstraksi menghasilkan teks yang sama setelah diproses Whisper Inggris. Teks memuat lebih banyak ucapan mengenai jumlah uang daripada hasil asli. Karena takarir yang tersedia dibuat otomatis dan label pembicara tidak terverifikasi, kami tidak menghitung WER dari takarir tersebut.

Sebagai pemeriksaan sinyal tambahan, cuplikan asli 19,80–23,00 detik dicampur dengan gangguan Age of Empires IV dari detik 34,20 selama 2,4 detik pada level 0 dB. Untuk 2,232 detik yang terdeteksi aktif bersamaan, perubahan SI-SDR berturut-turut adalah +1,49 dB untuk kontrol, +1,02 dB untuk tiga detik pertama, +3,49 dB untuk pilihan paling keras, +2,51 dan +1,39 dB untuk pilihan stabil dari 6 dan 10 detik, serta +1,61 dan +2,04 dB untuk seluruh contoh 6 dan 10 detik. Kasus ini dilaporkan terpisah dari delapan campuran sebelumnya.

## Menjalankan ulang

Dari `backend`, siapkan `.venv312`, model dan berkas VoxLock mengikuti [petunjuk TSE](TARGET_SPEAKER_EXTRACTION.md#menjalankan-ulang). Untuk campuran, siapkan juga `game0.wav` sampai `game3.wav` melalui [persiapan audio gameplay](OVERLAP_SEPARATION.md#mengulang-eksperimen). Inferensi berjalan offline. Opsi `--fetch` mengambil dua cuplikan publik baru, 64 MiB secara keseluruhan. SHA-256 berkas sumber diperiksa sebelum dekode.

```powershell
$app = ".\.venv312\Scripts\python.exe"
$exp = "storage/experiments"
$root = "$exp/overlap_validation"
$env:PYTHONPATH = (Resolve-Path "$root/tse/voxlock-1.3.1-py3-none-any.whl").Path
& $app "$exp/test_continuous.py"
& $app "$exp/benchmark_continuous.py" --fetch
& $app "$exp/benchmark_continuous.py" --summary
```

Untuk mengulang uji Windah diperlukan WAV asli berizin, manifest dan cuplikan yang disiapkan lewat [uji video sendiri](OVERLAP_SEPARATION.md#menguji-video-sendiri). Nama kasus untuk GTA adalah `gta`. Acuan teks harus hanya mencakup ucapan streamer di dalam cuplikan.

```powershell
& $app "$exp/native_continuous.py" extract --reference "$root/gta.wav" --start 0.2 --same-recording gta
& $app "$exp/native_continuous.py" transcribe --language id
& $app "$exp/native_continuous.py" rescore --language id
```

Gunakan `--base` untuk menunjuk folder lain berisi `cases.json` dan folder tiap kasus. Tentukan `--group` terpisah untuk hasil rekaman lain dan gunakan nama grup yang sama saat ekstraksi, transkripsi serta penilaian. Masukkan nama semua kasus yang berasal dari berkas contoh dalam `--same-recording`. Mode `--language en` memakai Whisper berbahasa Inggris. Tanpa teks manual, hilangkan properti `reference` sehingga kasus itu tidak masuk WER. Opsi `--reuse` memakai ulang hasil jendela tunggal dan teks dengan sidik jari audio yang sama. Jangan gunakan setelah mengubah model atau parameter. Hasil ulang menimpa laporan lokal yang sesuai.

### Menyiapkan satu kasus baru

Sediakan audio berizin dalam WAV mono 16 kHz dan teks ucapan manual di folder `continuous`. Perintah `prepare` memerlukan direktori kasus baru. Berikut contoh untuk sulih suara Indonesia. Interval sama dengan cuplikan karena pengujian ini juga mengukur dampak pemrosesan paksa pada seluruh cuplikan.

```powershell
$trial = "$root/continuous"
& $app "$exp/native_continuous.py" prepare --audio "$trial/beast_id.wav" --base "$trial/beast_eval_id" --same-recording beast --excerpt 25 41 --interval 25 41 --transcript "$trial/acuan.txt"
& $app "$exp/native_continuous.py" extract --base "$trial/beast_eval_id" --group mrbeast_id --reference "$trial/beast_id.wav" --start 7.5 --same-recording beast
& $app "$exp/native_continuous.py" transcribe --base "$trial/beast_eval_id" --group mrbeast_id --language id
```

Untuk pengujian Inggris, gunakan direktori kasus dan grup lain, ubah `--language` menjadi `en`, isi `--excerpt 56 59` dan `--interval 56.792 57.298`, lalu hilangkan `--transcript` bila tidak ada acuan manual. Opsi `--interval` memilih bagian di dalam cuplikan yang akan diganti. Acuan teks tetap berlaku bagi seluruh cuplikan.

### Satu cuplikan tanpa rangkaian benchmark

Gunakan WAV mono 16 kHz, contoh suara 3–10 detik yang terpisah dari cuplikan, dan cuplikan maksimum 10 detik. Waktu dalam detik dari awal rekaman. Pastikan hanya suara target yang dominan dalam contoh. Pilih `loud`, `stable` atau `full`. Jika contoh disimpan terpisah, tambahkan `--voice-file` dan berikan waktu contoh relatif terhadap berkas itu.

```powershell
& $app "$exp/extract_continuous.py" "$root/gta.wav" --voice 0.2 10.2 --excerpt 56.3 59 --overlap 57.423 58.132 --strategy loud --output "$root/continuous/review_gta"
```

Perintah satu cuplikan memerlukan folder keluaran baru. `extracted.wav` berisi hasil sesuai panjang cuplikan, sedangkan `review.wav` memutar audio asli dan hasil dengan jeda 750 ms serta volume yang disetarakan. File sumber, hipotesis, contoh dengar dan bobot model tidak diunggah ke Git.
