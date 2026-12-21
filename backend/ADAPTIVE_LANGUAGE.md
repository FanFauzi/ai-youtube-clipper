# Transkripsi adaptif di CPU

Pengujian 16 Desember 2026. Mode `adaptive` menjadi bawaan tombol transkripsi dan `POST /api/v1/projects/{id}/transcribe`. Untuk memeriksa dialog yang meragukan, pilih **Selalu cek ID + EN** atau kirim `?language_mode=dual`. Fokus streamer tetap memakai jalur terpisah. Fungsi internal dan eksperimen lama yang memanggilnya langsung tetap memakai `dual` secara bawaan agar perbandingan terdahulu bisa diulang.

## Keputusan per rentang ucapan

1. VAD membagi audio seperti sebelumnya. Untuk rentang 1,8–9 detik, detektor Whisper memilih kandidat pertama jika probabilitas bahasa Indonesia atau Inggris minimal 0,90. Jika durasi di luar batas, deteksi gagal atau bahasa kurang meyakinkan, aplikasi menjalankan kedua dekode. Setiap rentang dinilai sendiri supaya pergantian bahasa tetap mungkin.
2. Dekode kedua hanya dilewati jika kandidat pertama yang lolos penyaringan terdiri dari satu segmen dengan skor minimal −0,65 dan mencakup sedikitnya 70% durasi. Jarak awal maksimal 0,6 detik dan sisa akhir maksimal 1,2 detik. Teks harus berisi minimal empat kata, setidaknya 60% kata berbeda dan paling banyak lima kata per detik. Hasil kosong atau meragukan memicu pemeriksaan bahasa kedua dan [seleksi per segmen](BILINGUAL_COMPARISON.md#seleksi-per-segmen). Petunjuk kamus hanya diterapkan saat mendekode bahasa Indonesia.
3. Mode adaptif menyimpan sementara hasil encoder jendela pertama. Deteksi bahasa dan dekode boleh memakainya kembali jika tipe data, bentuk dan seluruh nilai fitur sama. Pergeseran jendela dapat memerlukan pemrosesan baru. Data dibuang saat rentang selesai, termasuk saat terjadi kesalahan. Teks tidak disimpan dalam cache.

Di `transcript.json`, `language_routing` mencatat mode, total rentang VAD (`regions`), jumlah rentang satu bahasa (`single.id`, `single.en`) dan dua bahasa (`dual`), jumlah panggilan transkripsi (`decodes`) dan penggunaan ulang hasil encoder (`encoder_reuses`). Satu panggilan transkripsi bisa menghasilkan beberapa segmen. Penggunaan ulang juga bisa terjadi setelah deteksi bahasa.

## Hasil pengukuran

Faster-Whisper 1.2.1, model `small`, CPU INT8, dua thread, satu worker, beam 3, tanpa petunjuk kamus. Setiap mode berjalan sekali dalam proses terpisah, dua bahasa dahulu. Waktu dihitung sejak VAD hingga segmen digabung, di luar pemuatan model, pembacaan WAV dan penghitungan WER. Deteksi bahasa termasuk dalam biaya adaptif. Kolom encoder menghitung eksekusi encoder yang benar-benar terjadi.

| Data | Mode | Encoder | Dekode | CPU (detik) | Waktu berlalu (detik) |
|---|---|---:|---:|---:|---:|
| 6 kasus dengan acuan lengkap | Dua bahasa | 14 | 14 | 241,49 | 127,25 |
| 6 kasus dengan acuan lengkap | Adaptif | 7 | 9 | 120,25 | 64,10 |
| 8 kasus termasuk tumpang tindih dan game | Dua bahasa | 26 | 26 | 464,19 | 244,37 |
| 8 kasus termasuk tumpang tindih dan game | Adaptif | 13 | 20 | 231,39 | 122,73 |

Pada delapan kasus, waktu CPU turun 50,2% dan waktu berlalu turun 49,8%. Enam dari 13 rentang cukup dengan satu dekode. Hash keluaran segmen kedua mode cocok pada setiap kasus, termasuk teks, bahasa dan batas waktu.

### Akurasi

WER dihitung dari total substitusi, penghapusan dan penyisipan, dibagi total kata acuan setelah normalisasi di `wer.py`. Acuan percakapan bergantian mencakup kedua penutur sesuai urutan masing-masing.

| Kasus FLEURS | Kesalahan / kata acuan | WER dua bahasa | WER adaptif |
|---|---:|---:|---:|
| Indonesia, 3 rekaman | 7 / 37 | 18,92% | 18,92% |
| Inggris, 2 rekaman | 0 / 35 | 0% | 0% |
| Indonesia lalu Inggris | 6 / 23 | 26,09% | 26,09% |
| **Total** | **13 / 95** | **13,68%** | **13,68%** |

Seluruh 13 kesalahan berupa substitusi. Dua kasus lain hanya memiliki teks acuan penutur sasaran. WER terhadap acuan tersebut sama untuk kedua mode, yakni 83,33% (10/12) pada ucapan bertumpuk dan 284,62% (37/13) pada game. Dialog lain bisa dihitung sebagai penyisipan sehingga WER dapat melebihi 100%. Keduanya dikeluarkan dari total WER.

Sampelnya kecil dan kecepatan dapat berubah menurut beban mesin. Deteksi yang yakin tetap bisa keliru pada bahasa daerah, peralihan bahasa di tengah kalimat atau musik keras. Hasil ini belum mengukur akurasi untuk setiap logat.

### Rekaman streamer

FastAPI TestClient menjalankan ulang tahap persiapan [uji streamer](STREAMER_E2E.md) sampai pemilihan highlight dengan MP4 60 detik yang identik menurut SHA-256. Sebagai pembanding, pengukuran lama memakai dua bahasa dan dilakukan pada sesi sebelumnya. Angka tahap ini mencakup pemuatan model serta pembacaan media.

| Mode | CPU (detik) | Waktu berlalu (detik) | Puncak RAM (MiB) |
|---|---:|---:|---:|
| Dua bahasa | 490,08 | 283,83 | 735,7 |
| Adaptif | 216,16 | 107,44 | 739,2 |

Pada 11 rentang ucapan, mode adaptif menjalankan 21 dekode, memeriksa dua bahasa pada 10 rentang dan memakai ulang hasil encoder 15 kali. Seluruh 18 segmen identik dan highlight tetap pada detik 21,392–52,304. Tidak tersedia acuan lengkap untuk menghitung WER rekaman 60 detik ini.

## Mengulang pengukuran

Gunakan lingkungan Python backend dengan model `small` yang sudah tersimpan lokal. Ikuti [persiapan FLEURS](BILINGUAL_COMPARISON.md) hingga `compare_bilingual.py bilingual` untuk membuat WAV dan manifest bila belum ada. Opsi `--game` memerlukan sampel lokal yang sesuai dengan acuan. Jalankan PowerShell dari `backend` dengan nama berkas keluaran baru setiap kali.

```powershell
$python = "./.venv312/Scripts/python.exe"
$exp = "storage/experiments"
$out = "$exp/adaptive_validation/paired"
New-Item -ItemType Directory -Force -Path $out
& $python "$exp/benchmark_language.py" dual "$out/dual.jsonl"
& $python "$exp/benchmark_language.py" adaptive "$out/adaptive.jsonl"
& $python "$exp/report_language.py" "$out/dual.jsonl" "$out/adaptive.jsonl"
```

Skrip pengukuran berjalan offline. JSONL berisi metrik, kode bahasa dan hash tanpa teks. Laporan memeriksa pasangan kasus, hash audio dan acuan, lalu memisahkan WER penutur sasaran. Untuk menguji proyek video, tambahkan `--language-mode adaptive` pada perintah `streamer_e2e.py --prepare` dengan folder baru. Skrip persiapan tersebut memakai `dual` bila opsi ini tidak diberikan.
