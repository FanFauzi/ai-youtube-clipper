# Memilih transkrip asli atau hasil ekstraksi suara

Tindak lanjut pada [validasi versi kedua](FOCUS_ADAPTIVE_VALIDATION.md) mencakup acuan dialog QQV yang diterima setelah percobaan ini dan pengujian integrasi di Fokus Streamer.

**Keputusan 14 Desember 2026** — pertahankan pemilih sebagai eksperimen. Pada delapan rekaman independen, pemilih mengurangi 4 dari 38 kesalahan transkripsi audio asli. Menggunakan hasil ekstraksi di semua bagian yang terdeteksi bertumpuk mengurangi 11 kesalahan dan memerlukan lebih sedikit waktu CPU daripada pemilih. Biaya dan manfaat pada gameplay asli belum mendukung integrasi produksi.

## Cara kerja

Pemilihan berlaku per cuplikan mono 16 kHz hingga 10 detik. Keputusan hanya memakai sinyal dan keluaran model. Teks acuan dibaca terpisah oleh skrip penilaian setelah prediksi disimpan.

1. Model segmentasi [pyannote Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) menjumlahkan probabilitas kelas dengan setidaknya dua pembicara aktif. Ambang per bingkai 0,5. Gabungkan jeda hingga 80 ms dan abaikan rentang dengan bukti kurang dari 100 ms.
2. Transkripsikan audio asli dengan faster-whisper small, INT8, CPU dua thread, bahasa Indonesia, beam 1, suhu nol dan waktu per kata. Tidak ada VAD atau konteks segmen sebelumnya. Ini perbandingan terkendali dengan konfigurasi ASR yang sama untuk setiap jalur. Pemilih bahasa aplikasi belum diuji dalam percobaan ini.
3. Hitung skor dari rerata log probabilitas segmen berbobot jumlah token, ditambah 0,4 × (rerata probabilitas kata − 1), dikurangi 0,5 × probabilitas tanpa ucapan tertinggi serta 0,25 × kelebihan rasio kompresi tertinggi di atas 2. Skor ini heuristik. Pertahankan audio asli jika total tumpang tindih di wilayah uji kurang dari 0,20 detik atau skor asli setidaknya −0,20.
4. Bila diperlukan, [VoxLock INT8](TARGET_SPEAKER_EXTRACTION.md) menggunakan tiga detik berenergi tertinggi dari [contoh suara utuh 3–10 detik](CONTINUOUS_SPEAKER_SAMPLES.md). Model memproses seluruh wilayah uji. Ganti audio hanya di rentang bertumpuk, dengan transisi 20 ms. Jalankan Whisper kembali jika audionya berubah.
5. Tolak kandidat kosong, metrik tidak valid, skor di bawah −1, probabilitas tanpa ucapan ≥0,6 atau rasio kompresi >2,4. Kandidat yang lolos boleh memulihkan transkrip kosong. Jika transkrip asli berisi teks, pertahankan bila skornya tidak tersedia atau kata hasil normalisasi sama.
6. Tolak jika jumlah kata berkurang lebih dari 20%, jumlah karakter kata berkurang lebih dari 30%, atau kata asli berprobabilitas ≥0,85 di luar wilayah bertumpuk beserta toleransi 150 ms hilang. Pemeriksaan menghitung kemunculan kata termasuk pengulangan, tanpa memeriksa urutan. Untuk mengganti transkrip asli yang berisi teks, skor harus naik setidaknya 0,05.

Deteksi dua suara tidak menentukan identitas pembicara. Kata yang dilindungi bisa berasal dari pembicara lain. Mode `predict` memuat pemisah hanya saat diperlukan dan mempertahankan transkrip asli bila ekstraksi tidak tersedia. Mode evaluasi tetap menghasilkan semua pembanding dan memeriksa sidik jari audio, contoh suara, rentang deteksi dan keputusan. Uji langsung `predict` pada test187 dan test212 menghasilkan keputusan dan teks yang sama dengan evaluasi lengkap.

## Validasi independen

Sumber [Google FLEURS](https://huggingface.co/datasets/google/fleurs), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), split validasi. Delapan rekaman Indonesia dan enam pengganggu Inggris memakai ID kalimat berbeda dari eksperimen sebelumnya. Daftar kasus dan ambang dipilih sebelum melihat hasil. Ini menguji kalimat baru, tanpa jaminan semua penutur berbeda. Dua rekaman dibiarkan bersih. Enam lainnya dicampur dengan bagian tengah rekaman Inggris mulai detik ketiga. Tiga detik awal menjadi contoh suara dan tetap masuk penilaian seluruh kalimat. Kondisi ini lebih mudah daripada mencari contoh solo di gameplay.

| Baris target | Target relatif terhadap pengganggu | Asli | Ekstraksi penuh | Ekstraksi selektif | Adaptif | Alasan keputusan adaptif |
|---|---|---:|---:|---:|---:|---|
| 187 | Bersih | 3 | 3 | 3 | 3 | Lewati ekstraksi |
| 211 | −3 dB | 5 | 5 | 4 | 5 | Skor ekstraksi rendah |
| 212 | 0 dB | 9 | 7 | 6 | 6 | Pilih ekstraksi |
| 213 | +3 dB | 3 | 2 | 4 | 3 | Kandidat terlalu pendek |
| 214 | −3 dB | 13 | 5 | 6 | 13 | Skor ekstraksi rendah |
| 220 | 0 dB | 0 | 0 | 0 | 0 | Teks setara |
| 222 | +3 dB | 5 | 7 | 4 | 4 | Pilih ekstraksi |
| 228 | Bersih | 0 | 0 | 0 | 0 | Lewati ekstraksi |

| Metrik | Asli | Ekstraksi penuh | Ekstraksi selektif | Adaptif |
|---|---:|---:|---:|---:|
| WER semua, 97 kata | 39,18% | 29,90% | 27,84% | 35,05% |
| WER campuran, 69 kata | 50,72% | 37,68% | 34,78% | 44,93% |
| WER bersih, 28 kata | 10,71% | 10,71% | 10,71% | 10,71% |
| Substitusi / penghapusan / sisipan | 30 / 5 / 3 | 22 / 3 / 4 | 19 / 4 / 4 | 26 / 5 / 3 |
| Estimasi waktu proses, detik | 101,86 | 124,60 | 135,49 | 205,94 |
| Estimasi waktu CPU, detik | 185,42 | 231,25 | 241,23 | 366,05 |
| Waktu proses / durasi audio | 1,81× | 2,21× | 2,40× | 3,66× |

Pemilih meminta kandidat kedua pada enam campuran, mengganti dua transkrip dan melewati kedua rekaman bersih. Dua perubahan mengurangi kesalahan. Jumlah penghapusan kata tetap lima. Deteksi sesuai dengan kondisi delapan cuplikan pada tingkat ada atau tidaknya tumpang tindih. Ketepatan batas waktu belum diukur.

**Kegagalan terbesar** terjadi pada baris 214. Skor membaik dari −1,27 menjadi −1,16, tetapi ambang absolut −1 menolak kandidat yang sebenarnya mengurangi tujuh kesalahan. Pada baris 211 Whisper mengulang kata dengan tanda hubung. Normalisasi standar proyek menghapus tanda baca sehingga rangkaian dihitung sebagai satu kata. Jika tanda hubung dipisahkan menjadi spasi pada acuan dan hipotesis, WER asli naik menjadi 77,32%, penuh 30,93%, selektif 27,84% dan adaptif 73,20%. Ini analisis sensitivitas setelah pengujian. Ambang pemilihan tidak diubah berdasarkan hasil tersebut.

**Pengukuran CPU** memakai 56,34 detik audio, satu pengukuran per tahap dan penggunaan ulang dekode untuk sinyal identik. Waktu proses adalah jumlah durasi nyata tahap terkait. Waktu CPU menjumlahkan waktu kerja semua thread. Keduanya perkiraan untuk jalur masing-masing, di luar pemuatan model, baca tulis berkas dan persiapan contoh. Pembanding selektif membayar biaya deteksi dan ekstraksi semua cuplikan, termasuk yang akhirnya tetap memakai audio asli. Adaptif membayar deteksi dan ASR asli untuk semua, lalu ekstraksi serta ASR kedua sesuai permintaan. Puncak memori proses deteksi, ekstraksi dan ASR terpisah sekitar 464, 261 dan 707 MiB. Pengukuran ini tidak mewakili penggunaan memori saat model dimuat bersama.

## Gameplay baru

[MrBeast Gaming, QQV-0OUGxGs](https://youtu.be/QQV-0OUGxGs?t=25) adalah video baru dari kreator yang pernah diuji. Gunakan sulih suara Indonesia. Contoh suara diambil pada 0,10–10,10 detik tanpa verifikasi identitas pembicara tunggal.

| Waktu video | Tumpang tindih terdeteksi | Skor asli | Skor selektif | Pilihan |
|---|---|---:|---:|---|
| 25–35 detik | 29,48–29,98 dan 30,37–31,17 | −0,86 | −1,07 | Asli |
| 35–45 detik | 41,77–42,48 | −0,69 | −0,75 | Asli |

Untuk 20 detik audio, estimasi waktu proses bertambah dari 25,15 ke 75,69 detik dan waktu CPU dari 46,67 ke 142,06 detik tanpa perubahan teks. Belum tersedia acuan manual pada interval ini. Takarir otomatis tidak dipakai sebagai acuan WER. Teks yang diberikan untuk video terdahulu hanya berlaku bagi video tersebut.

## Uji ulang gameplay dengan acuan lama

Ketiga video berikut pernah dipakai dalam pengembangan. Hasilnya dilaporkan terpisah dari data independen. Detektor hanya menerima audio dan tidak memakai rentang tumpang tindih lama.

| Video | Jumlah kata | Kesalahan asli | Penuh | Selektif | Adaptif |
|---|---:|---:|---:|---:|---:|
| [Windah GTA](https://youtu.be/UtxufCJJJX4?t=56), 56,30–59,00 | 6 | 3 | 4 | 3 | 3 |
| [Windah RDR2](https://youtu.be/hsROEAYZGz0?t=5), 5,70–10,68 | 7 | 5 | 10 | 5 | 5 |
| [MrBeast Gaming](https://youtu.be/ymCHX_Dcc-U?t=25), 25–41 | 42 | 12 | 30 | 12 | 12 |

Kedua cuplikan Windah memakai contoh GTA 0,20–10,20 detik. Pada GTA detektor menemukan dua suara pada 57,52–58,21 detik, dekat dengan konfirmasi pengguna 57,42–58,13. Kedua kandidat masih salah mengenali “pesawat jet nya”. Pada RDR2 tidak terdeteksi tumpang tindih dan acuan lama mungkin belum mencakup akhir ucapan. Total WER Windah tetap 61,54% dengan estimasi CPU naik dari 47,97 menjadi 81,81 detik.

Pada video MrBeast lama, contoh suara sulih Indonesia berasal dari 7,50–17,50 detik. Dua segmen delapan detik dinilai setelah teks digabung agar satu acuan manual tetap utuh. Tidak ada rentang tumpang tindih terdeteksi. Pemisahan menjadi dua segmen dapat mengubah hasil Whisper dibandingkan uji terdahulu dengan satu segmen 16 detik. WER adaptif dan asli sama-sama 28,57%. Estimasi CPU bertambah dari 51,06 menjadi 51,78 detik.

**Prioritas berikutnya** adalah menguji penanganan pengulangan ekstrem, membedakan ketidakpastian absolut dari kenaikan skor relatif, serta menekan biaya dekode kedua. Gunakan data pengembangan terpisah untuk kalibrasi. Sebelum integrasi, ulangi uji pada gameplay baru dengan acuan khusus streamer dan periksa regresi pada rekaman solo.

## Mengulang eksperimen

Jalankan dari `backend`. Siapkan [lingkungan diarization](DIARIZATION_WER.md), [VoxLock 1.3.1 beserta bobot yang diperiksa](TARGET_SPEAKER_EXTRACTION.md#menjalankan-ulang) dan cache Whisper small. Diperlukan bobot segmentasi Community-1 pada revisi `3533c8cf8e369892e6b79ff1bf80f7b0286a54ee` sesuai hak akses pengguna. Inferensi berjalan lokal. Opsi `--fetch` mengambil sumber FLEURS yang belum ada. Gunakan folder baru untuk setiap video agar acuan lokal tidak tertukar.

```powershell
$app = ".venv312/Scripts/python.exe"
$diar = ".venv-diarization/Scripts/python.exe"
$exp = "storage/experiments"
$base = "$exp/adaptive_validation"
$env:PYTHONPATH = (Resolve-Path "$exp/overlap_validation/tse/voxlock-1.3.1-py3-none-any.whl").Path
& $app "$exp/test_adaptive.py"
& $app "$exp/prepare_adaptive.py" --fetch
& $diar "$exp/detect_adaptive.py" --base $base

# Jalur pemilihan saja
& $app "$exp/run_adaptive.py" predict --base $base

# Perbandingan lengkap dengan tiga pembanding
& $app "$exp/run_adaptive.py" extract --base $base
& $app "$exp/run_adaptive.py" transcribe --base $base
& $app "$exp/report_adaptive.py" --base $base
```

Untuk video baru, gunakan trek Indonesia lokal berizin yang dimulai dari awal video dan berdurasi minimal 45 detik. Perintah berikut mereproduksi interval penilaian di atas.

```powershell
& $app "$exp/prepare_adaptive.py" --video "$base/qqv_id.webm" --video-base "$base/qqv"
$base = "$exp/adaptive_validation/qqv"
```

Ulangi perintah dari tahap deteksi dengan nilai `$base` yang baru. Untuk acuan manual gabungan, setelah prediksi simpan `answers.json` berisi properti `combined_reference` dengan teks berurutan untuk kedua cuplikan. Jalankan kembali tahap laporan. Tanpa acuan, laporan hanya menyajikan keputusan dan biaya. Pastikan cakupan waktu, bahasa dan pembicara acuan sesuai dengan tujuan evaluasi.

Untuk mengulang video lama, sediakan kasus `native`, `gta.wav`, `continuous/beast_id.wav` dan `continuous/beast_eval_id/cases.json` sesuai [persiapan sebelumnya](CONTINUOUS_SPEAKER_SAMPLES.md). Jalankan `prepare_adaptive.py --replay`, lalu ulangi dari deteksi untuk setiap subfolder `windah` dan `beast` di `adaptive_validation`.

Mode pemilihan menyimpan `prediction.json` dengan kata dan waktu relatif terhadap awal cuplikan. Tambahkan `offset` untuk waktu di video. Evaluasi lengkap menghasilkan `decision.json` per cuplikan serta `report.json` per kelompok. Hasil ulang menimpa berkas lokal yang sesuai. Audio, bobot, hipotesis dan acuan tetap lokal.
