# Fokus streamer

Mode uji coba ini menargetkan satu streamer berbahasa Indonesia. Pilih transkripsi bilingual jika Anda memerlukan dialog game atau streamer sering berganti bahasa. Model masih dapat salah mengenali pembicara atau ikut menuliskan suara game yang terdengar bersamaan.

## Penggunaan

Backend dapat [memilih jeda pada giliran panjang, memberi petunjuk kosakata gaming dan menilai risiko kata hilang](GAMING_CONTEXT.md#cara-menggunakan). Opsi ini dapat diuji terpisah. Pengamatan ekstraksi tidak mengganti teks pengguna.

Saat mode pengamatan aktif, [pemeriksaan kata di batas tumpang tindih](SINGLE_PASS_FOCUS.md) memperhitungkan urutan dan waktu kata. Percobaan satu kali dekode berjalan terpisah dari transkrip yang diterima pengguna.

Mode standar tetap berjalan seperti biasa. [Mode evaluasi adaptif](FOCUS_ADAPTIVE_VALIDATION.md#integrasi-tahap-evaluasi) dapat diaktifkan oleh pengelola backend untuk mengukur biaya ekstraksi tambahan tanpa mengubah teks. Gunakan contoh solo utuh 3–10 detik untuk evaluasi tersebut.

1. Siapkan model lokal sekali saja. Unggah video yang Anda berhak proses.
2. Buka **Fokus streamer** pada kartu proyek. Tentukan rentang sekitar 2–4 detik ketika hanya streamer yang berbicara. Gunakan detik sejak awal video. Misalnya, 1 menit 3 detik ditulis sebagai `63`.
3. Klik **Transkripsi fokus**. Gunakan **Refresh** untuk mengecek status, lalu **Lihat transkrip**. Jika contoh ambigu atau hening, pilih rentang lain.

API menerima `POST /api/v1/projects/{project_id}/transcribe` dengan JSON `{"start":2.24,"end":4.05}`. Tanpa isi permintaan, layanan tetap menjalankan transkripsi bilingual. Hasil sukses terakhir menjadi transkrip aktif di `GET /api/v1/projects/{project_id}/transcript`. Setiap mode menimpa berkasnya sendiri, yaitu `transcript_streamer.json` atau `transcript.json`. Penggantian video menghapus keduanya.

## Menyiapkan model

Jalankan dari `backend` di Windows dengan Python 3.12. Untuk unduhan pertama, dapatkan akses ke [Pyannote Community-1](https://huggingface.co/pyannote/speaker-diarization-community-1) dan sediakan `HF_TOKEN` melalui environment terminal. Simpan token di luar Git. Lewati instalasi dan unduhan yang sudah selesai.

```powershell
py -3.12 -m venv .venv-diarization
$focus = ".\.venv-diarization\Scripts\python.exe"
& $focus -m pip install -r requirements-diarization.txt
& $focus -c "import os; from pyannote.audio import Pipeline; Pipeline.from_pretrained('pyannote/speaker-diarization-community-1', token=os.environ['HF_TOKEN'])"
& $focus -c "from faster_whisper import WhisperModel; WhisperModel('small', device='cpu', compute_type='int8', cpu_threads=2)"
```

Jalankan API dengan environment aplikasi seperti biasa. Pastikan akun yang menjalankan API dapat membaca cache model. Mode fokus menggunakan proses terpisah secara offline dan selalu memakai Whisper `small` CPU int8, dua thread dan satu worker. Kedua mode berbagi antrean transkripsi dalam satu proses API.

## Cara kerja

Pyannote menandai giliran bicara dan dapat memberi label pada beberapa pembicara sekaligus. Pembicara pilihan harus mencakup lebih dari setengah total durasi label yang memotong contoh suara. Rentang tanpa suara atau tanpa mayoritas ditolak.

Layanan mempertahankan giliran pembicara itu, termasuk saat orang lain bicara bersamaan. Layanan menambah 150 ms di kedua sisi, menggabungkan rentang yang bersentuhan dan menyusun audio hingga 25 detik dengan jeda buatan 250 ms antarrentang. Whisper mengenali ucapan dalam bahasa Indonesia. Penanda waktu kata dipetakan kembali ke waktu video dan teks dipisah di batas potongan. Metode ini memilih waktu bicara. Audio game yang ada dalam rentang tersebut tetap terdengar.

## Hasil pengujian

Enam campuran memakai 12 rekaman baru dari bagian validasi [Google FLEURS](https://huggingface.co/datasets/google/fleurs) ([Conneau dkk.](https://arxiv.org/abs/2205.12446), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). ID kalimat berbeda dari [uji sebelumnya](BILINGUAL_COMPARISON.md). Identitas pembicara lintas rekaman belum diverifikasi. Satu rekaman Indonesia berperan sebagai streamer, satu rekaman Inggris sebagai dialog game. Kedua sinyal disesuaikan menurut RMS, digeser, dijumlahkan dan dinormalisasi. Durasi tumpang tindih adalah durasi berkas yang berimpit, termasuk jeda alami. Mode fokus mendapat contoh tunggal 2,5 detik di awal atau akhir campuran.

Acuan hanya mencakup 79 kata pembicara Indonesia. WER adalah jumlah penggantian, penghapusan dan penyisipan dibagi jumlah kata acuan. Dialog game yang benar bisa dihitung sebagai penyisipan sehingga WER dapat melampaui 100%. Angka ini mengukur kemampuan mengambil ucapan target di seluruh campuran, termasuk bagian saat target berbicara sendiri. Akurasi khusus kata yang diucapkan bersamaan belum diukur.

| Metode | Kesalahan | WER | Waktu total | Memori puncak |
|---|---:|---:|---:|---:|
| Bilingual aplikasi | 82 | 103,80% | 93,24 dtk | 708 MiB |
| Bilingual, ambil segmen berlabel ID saja | 72 | 91,14% | Hasil yang sama disaring | 708 MiB |
| Whisper ID tanpa seleksi pembicara | 116 | 146,84% | 49,14 dtk | 708 MiB |
| Fokus streamer | 39 | 49,37% | 98,09 dtk | 1.485 MiB |

Jumlah kesalahan per campuran dengan level relatif suara target terhadap suara Inggris

| Campuran | Target mulai | Berimpit | Level | Bilingual | Filter ID | Whisper ID | Fokus |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Pertama | 2 dtk | 0 dB | 15 | 15 | 16 | 3 |
| 2 | Kedua | 2 dtk | +3 dB | 14 | 14 | 14 | 13 |
| 3 | Pertama | 3 dtk | −3 dB | 13 | 13 | 19 | 7 |
| 4 | Kedua | 3 dtk | 0 dB | 16 | 16 | 49 | 1 |
| 5 | Pertama | 4 dtk | +3 dB | 4 | 4 | 4 | 14 |
| 6 | Kedua | 4 dtk | −3 dB | 20 | 10 | 14 | 1 |

Fokus membaik pada lima kasus. Pada campuran 5, rentang terpilih turut memuat dialog kedua. Secara keseluruhan masih ada 14 penggantian dan 25 penyisipan. Waktu diukur sekali per metode setelah model dimuat pada enam masukan yang sama. Memori puncak berlaku per proses pengujian. Saat dipakai dari API, mode fokus juga memerlukan memori server dan waktu memuat proses serta model setiap kali dijalankan.

### Video gameplay

Salinan lokal [video yang diberikan](https://youtu.be/hsROEAYZGz0) memiliki bagian awal yang sama dengan sampel proyek. Kedua cuplikan berikut berasal dari satu video.

- Pada sekitar 30 detik awal, acuan proyek hanya berisi 13 kata. Bilingual menghasilkan 37 kesalahan, filter ID 13 dan fokus 5 (WER 38,46%). Contoh suara berada pada 2,24–4,05 detik. Kelengkapan acuan perlu diperiksa. Uji API terpisah berhasil dari unggah hingga pembacaan empat segmen hasil fokus.
- Pada cuplikan baru 01:00–01:20, aplikasi memilih bahasa Inggris untuk keenam segmen. Mode fokus memilih tiga rentang dan menghasilkan dua segmen bahasa Indonesia sekitar 01:04–01:06 dan 01:14–01:15. Untuk uji ini saja, potongan 2,24–4,05 dan 5,70–8,90 detik ditambahkan di depan cuplikan sebagai contoh suara, dikecualikan dari transkripsi dan waktunya dikoreksi. Mode fokus memaksa bahasa Indonesia. Tanpa transkrip manual, jumlah segmen dan label bahasa tidak membuktikan kebenaran kata.

Sebelum menjadikan fitur ini pilihan standar, uji video gameplay lain dengan streamer dan game berbeda, transkrip lengkap bertanda waktu serta penanda saat kedua suara berimpit. Bandingkan WER khusus bagian itu dan waktu proses dari unggah hingga hasil siap.

## Mengulang uji campuran

Gunakan environment aplikasi yang sudah berisi dependensi backend. Sesuaikan nama `.venv312` bila berbeda. Skrip persiapan memerlukan internet. Proses berikutnya memakai cache lokal. Jalankan satu per satu dari `backend`.

```powershell
$app = ".\.venv312\Scripts\python.exe"
$focus = ".\.venv-diarization\Scripts\python.exe"
& $app -m pip install soundfile
& $app storage/experiments/prepare_streamer.py
& $app storage/experiments/benchmark_streamer.py app
& $app storage/experiments/benchmark_streamer.py id
& $focus storage/experiments/benchmark_streamer.py focus
& $app storage/experiments/benchmark_streamer.py compare
```

Skrip `app` memanggil layanan aplikasi dengan sesi basis data tiruan dan model yang sudah dimuat. Perintah `compare` memeriksa pasangan kasus, SHA-256 audio dan hitungan kesalahan tiap metode. Masukan, acuan dan keluaran berada di `storage/experiments/streamer_validation/` yang diabaikan Git. Menjalankan ulang metode akan menimpa laporan lokal metode tersebut.
