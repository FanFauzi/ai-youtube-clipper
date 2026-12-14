# Target Speaker Extraction pada rekaman gameplay

**Keputusan 14 Desember 2026** — pertahankan VoxLock sebagai eksperimen. Pada dua cuplikan asli dengan 13 kata acuan, INT8 yang dibatasi pada bagian tumpang tindih mengurangi satu kesalahan. Pemisahan sepanjang cuplikan menambah tiga kesalahan. Belum ada dasar untuk mengaktifkan pemisahan ini pada aplikasi. Uji berikutnya perlu menggunakan contoh solo utuh minimal tiga detik dan video dari streamer lain dengan acuan manual.

Pengujian dilakukan di luar aplikasi dan semua inferensi berjalan lokal di CPU. Tujuannya mengukur perubahan ucapan streamer yang dikenali saat suara lain masuk bersamaan, serta biaya komputasinya.

## Video asli

Dua video berasal dari streamer yang sama. Penilaian mempertahankan acuan, ejaan dan cuplikan eksperimen sebelumnya. Contoh suara disisihkan dari audio yang masuk ke Whisper. Acuan GTA memuat enam kata pada [56,30–59,00 detik](https://youtu.be/UtxufCJJJX4?t=56), dengan dua suara yang dikonfirmasi pengguna pada 57,42–58,13 detik. Acuan RDR2 memuat tujuh kata pada [5,70–10,68 detik](https://youtu.be/hsROEAYZGz0?t=5) dan mungkin belum mencakup semua ucapan menjelang akhir cuplikan. Ketiga cuplikan memakai contoh GTA pada 0,20–2,40 detik atau contoh RDR2 pada 2,24–4,05 detik.

| Metode | Kesalahan GTA | Kesalahan RDR2 | Total | WER |
|---|---:|---:|---:|---:|
| Audio asli | 3 | 5 | 8/13 | 61,54% |
| SepFormer | 3 | 8 | 11/13 | 84,62% |
| VoxLock INT8 | 3 | 8 | 11/13 | 84,62% |
| VoxLock FP32 | 3 | 8 | 11/13 | 84,62% |
| VoxLock INT8 selektif | 2 | 5 | 7/13 | 53,85% |
| VoxLock FP32 selektif | 3 | 5 | 8/13 | 61,54% |

Pemisahan penuh dengan kedua versi VoxLock gagal menangkap frasa “pesawat jet nya” di GTA. Versi INT8 selektif memulihkan kata “pesawat”, tetapi bagian “jet nya” tetap keliru. FP32 selektif menulis “pesawatnya” sehingga tidak cocok dengan pemenggalan acuan. Pada RDR2, versi INT8 penuh menghasilkan enam penyisipan dan dua penggantian. Satu kesalahan saja mengubah WER gabungan sekitar 7,7 poin persentase. Angka WER berlaku untuk seluruh cuplikan yang memiliki acuan. Tidak ada trek mikrofon bersih untuk mengukur SI-SDR video asli.

Setelah melihat penurunan akurasi, kami menguji variasi selektif. Gunakan hasil ekstraksi hanya pada irisan dua label Pyannote dengan transisi 20 ms. Rentang yang dipakai adalah 57,423–58,132 detik untuk GTA serta 9,785–10,021 dan 33,865–36,312 detik untuk RDR2. Biaya inferensi pemisahan tetap sama karena variasi ini memotong hasil yang telah diekstrak. Pengujian lanjutan ini memakai data yang sama sehingga belum menjadi bukti independen.

### Pengaruh contoh suara

Pada GTA, menggunakan contoh lain menghasilkan enam kesalahan untuk setiap versi. Pada RDR2 pendek, kontrol menghasilkan lima kesalahan dengan INT8 dan tujuh dengan FP32. Kesamaan WER antara dua versi tidak berarti teks yang dihasilkan sama.

Pada [RDR2 detik 33,50–36,70](https://youtu.be/hsROEAYZGz0?t=33), kedua versi tetap mengeluarkan sinyal yang hampir identik ketika contoh streamer diganti. Korelasi bentuk gelombang target dan kontrol pada irisan mencapai 0,999 dengan selisih level hanya 0,22 dB. Nilai ini menunjukkan pengaruh contoh suara sangat kecil pada kasus tersebut. Cuplikan ini tidak memiliki acuan manual dan dikecualikan dari semua angka WER.

## Rancangan

- Gunakan [VoxLock v2](https://huggingface.co/arbazsiddiqui/voxlock) melalui [antarmuka contoh suara eksplisit](https://pypi.org/project/voxlock/1.3.1/). Kedua konfigurasi memakai model pendaftaran suara yang sama. Nama INT8 mengacu pada varian `chunk_int8` yang menguantisasi LSTM. FP32 memakai `chunk` standar.
- Model menerima 3 detik contoh suara mono pada 16 kHz. Contoh lama sepanjang 1,81–2,20 detik diulang hingga 3 detik. Tidak ada sampel dari interval penilaian yang ditambahkan ke contoh target. Pengulangan menjaga perbandingan dengan contoh pendek di [uji SepFormer](OVERLAP_SEPARATION.md), tetapi tidak menambah variasi suara seperti contoh asli 3 detik.
- Uji kontrol mengganti contoh target dengan suara lain tanpa mengubah campuran. Pada video asli digunakan 2 detik awal rekaman Indonesia dari kasus terkontrol pertama. Pada campuran terkontrol dipakai bagian trek gameplay yang juga hadir sebagai pengganggu, sehingga kontrol itu hanya menguji kepekaan model terhadap contoh yang dipilih. Keluaran kontrol tidak dipakai untuk memilih transkrip.
- Verifikasi setiap masukan, contoh, dan keluaran dengan SHA-256 sampel audio. Gunakan Faster-Whisper `small` bahasa Indonesia, INT8, dua thread, beam 1, suhu 0. Hitung WER dari total penggantian, penghapusan dan penyisipan dibagi total kata acuan. WER lebih rendah lebih baik.

## Empat campuran terkontrol

Gunakan empat sumber video, empat ucapan Indonesia dari Google FLEURS, komposisi campuran dan lisensi seperti pada [eksperimen terdahulu](OVERLAP_SEPARATION.md#hasil-campuran-terkontrol). SI-SDR menilai kemiripan keluaran terhadap sinyal target bersih pada sampel yang **kedua** treknya terdeteksi berisi ucapan. Total 9,864 detik dinilai. Tabel memperlihatkan perubahan dari audio asli dalam dB. Nilai positif lebih baik.

| Video | SepFormer | VoxLock INT8 | VoxLock FP32 |
|---|---:|---:|---:|
| Age of Empires IV | +2,93 | +0,52 | +0,42 |
| The Witcher 3 | +0,93 | −8,94 | −8,74 |
| Blackwood Crossing | +2,18 | +6,08 | +6,04 |
| Fantastic Contraption | +8,32 | +5,69 | +5,63 |
| **Median** | **+2,55** | **+3,11** | **+3,03** |
| **Rata-rata** | **+3,59** | **+0,84** | **+0,84** |

Pada keempat campuran, keluaran dengan contoh suara target lebih mirip target bersih dibandingkan kontrol dengan contoh pengganggu. Pada The Witcher 3, kedua varian melemahkan sinyal target meski memakai contoh yang benar. Satu penurunan besar ini membuat median saja kurang mewakili risiko pemakaian.

Untuk WER, rentang bicara Fokus streamer ditentukan sekali dari campuran asli dan dipakai ulang pada setiap kondisi. Contoh awal yang bersih tetap disertakan dalam penilaian kalimat penuh. Pengukuran ini dipisahkan dari penilaian cuplikan asli yang memakai jendela waktu tetap.

| Metode | Kesalahan per kasus sesuai urutan tabel | Total | WER |
|---|---|---:|---:|
| Fokus streamer pada campuran asli | 3, 7, 1, 1 | 12/38 | 31,58% |
| Dengan SepFormer | 3, 3, 1, 0 | 7/38 | 18,42% |
| Dengan VoxLock INT8 | 5, 9, 1, 0 | 15/38 | 39,47% |
| Dengan VoxLock FP32 | 5, 10, 2, 0 | 17/38 | 44,74% |

Pyannote memberi peringatan statistik pada cuplikan pendek selama inferensi. Proses selesai dan pengukuran ulang untuk campuran asli serta SepFormer menghasilkan hitungan kesalahan per kasus yang sama dengan eksperimen sebelumnya. Empat rekaman ini sudah digunakan pada pengujian terdahulu dan tidak mewakili video baru.

## Efisiensi pada cuplikan asli

Masing-masing versi diuji di proses terpisah menggunakan ONNX Runtime CPU, dua thread, satu model aktif. Untuk tiga cuplikan dengan jumlah durasi 10,88 detik, waktu dijumlahkan dari median tiga pengulangan per cuplikan. Setiap pengulangan memproses contoh target dan campuran. Waktu CPU menjumlahkan waktu kerja thread. Faktor waktu nyata (RTF) adalah waktu tunggu dibagi durasi audio target. Nilai di atas 1 berarti proses lebih lambat daripada pemutaran.

| Versi | Muat model | Waktu tunggu | Waktu CPU | RTF | Memori puncak |
|---|---:|---:|---:|---:|---:|
| VoxLock INT8 | 0,96 dtk | 18,70 dtk | 33,09 dtk | 1,72 | 256 MiB |
| VoxLock FP32 | 1,06 dtk | 22,43 dtk | 40,61 dtk | 2,06 | 276 MiB |

Waktu tunggu dan CPU mengecualikan pemuatan model, kontrol, baca tulis, diarization dan pengenalan kata. Memori merupakan puncak proses sejak awal, termasuk kontrol. Hasil bergantung pada CPU dan beban sistem. Kedua varian dijalankan berurutan dengan INT8 lebih dahulu. Pembanding SepFormer sebelumnya memerlukan 134,08 detik dan sekitar 1.051 MiB untuk tiga kasus yang sama. Pengukuran SepFormer hanya sekali dan memproses contoh suara sebagai bagian dari sinyal gabungan. Gunakan perbandingan ini sebagai gambaran biaya, karena cakupan dan pengulangannya berbeda.

Pada 17,70 detik campuran terkontrol yang diekstrak setelah contoh awal, waktu tunggu INT8 sebesar 31,30 detik dan FP32 sebesar 30,97 detik. Keunggulan waktu INT8 pada rekaman asli tidak berlaku merata.

## Menjalankan ulang

Jalankan di PowerShell dari `backend`. Gunakan Python 3.12, Faster-Whisper 1.2.1, ONNX Runtime CPU 1.32.0 dan NumPy 2.5.5 seperti pada mesin uji. Siapkan rekaman, acuan, `input.wav`, `separation.json` dan `separated.wav` melalui [eksperimen pemisahan suara](OVERLAP_SEPARATION.md). Simpan acuan pada `reference` di spesifikasi lokal sebelum tahap `prepare_gameplay.py`. Gunakan environment diarization dengan model yang sudah tersimpan untuk pengujian `focus`.

Unduh [VoxLock 1.3.1](https://pypi.org/project/voxlock/1.3.1/) dan [bobot ONNX v2](https://huggingface.co/arbazsiddiqui/voxlock/tree/1df3074af3359070ec1c08d9627f3a28d711b9b9/onnx/v2) ke direktori eksperimen. Kode di bawah memuat wheel langsung untuk eksperimen dalam sesi terminal ini. Fungsi pemuat audio bawaan paket tidak dipakai. Skrip memeriksa SHA-256 bobot sebelum inferensi.

```powershell
$app = ".\.venv312\Scripts\python.exe"
$focus = ".\.venv-diarization\Scripts\python.exe"
$dir = "storage/experiments/overlap_validation/tse"
& $app -m pip download --no-deps --only-binary=:all: voxlock==1.3.1 --dest $dir
$wheel = (Resolve-Path "$dir/voxlock-1.3.1-py3-none-any.whl").Path
if ((Get-FileHash $wheel).Hash -ne "1BBC2E285E9D6D8B84844F631DB9E2995545C612B998234347129D34E6523D2A") { throw "Periksa paket VoxLock" }
$url = "https://huggingface.co/arbazsiddiqui/voxlock/resolve/1df3074af3359070ec1c08d9627f3a28d711b9b9/onnx/v2"
foreach ($name in "enroll", "chunk_int8", "chunk") {
    curl.exe -fsSL "$url/$name.onnx" -o "$dir/$name.onnx"
    if ($LASTEXITCODE) { throw "Unduhan model gagal" }
}
$env:PYTHONPATH = $wheel
& $app storage/experiments/extract_tse.py int8
& $app storage/experiments/extract_tse.py fp32
& $app storage/experiments/score_tse.py cost
& $app storage/experiments/score_tse.py signal
& $app storage/experiments/score_tse.py native
& $app storage/experiments/score_tse.py selective
& $focus storage/experiments/score_tse.py focus
& $app storage/experiments/test_tse.py
```

Setiap perintah pemisahan memakai satu proses tersendiri. Pengujian `native` memerlukan cuplikan asli lokal. Jalankan `selective` setelah `native` jika setiap cuplikan memiliki batas `overlap`. Pengujian `signal` dan `focus` memakai campuran terkontrol. Untuk hanya menguji satu presisi, tambahkan `--precision int8` atau `--precision fp32` pada setiap perintah `score_tse.py`. Setelah melengkapi acuan pada manifest lokal, gunakan `native --rescore`, `selective --rescore` atau `focus --rescore` untuk menghitung ulang WER tanpa memuat model. Data yang berubah diperiksa menggunakan SHA-256 sampel PCM dan batas interval.

Laporan JSON, teks lengkap, model dan audio disimpan di `storage/experiments/overlap_validation/` yang diabaikan Git. Di dalam direktori tiap kasus, `review_int8.wav` dan `review_fp32.wav` memutar audio asli, jeda 750 ms dan hasil ekstraksi dengan volume RMS disetarakan. Gunakan file ini untuk pemeriksaan dengar. Pengukuran memakai keluaran asli model.
