# Pemilihan transkrip adaptif dan integrasi Fokus Streamer

Lihat juga [uji lanjutan dengan batas kata dan satu kali dekode](SINGLE_PASS_FOCUS.md). Pengujian itu memakai kasus di halaman ini sebagai data pengembangan.

**14 Desember 2026** — mode evaluasi tersedia di worker aplikasi dan dinonaktifkan secara default. Belum layak mengganti teks pengguna secara otomatis. Versi kedua menghemat 14,6% waktu CPU dibandingkan versi pertama pada sepuluh rekaman baru, dengan satu kesalahan tambahan. Empat campuran gameplay tidak menunjukkan manfaat terhadap audio asli.

## Validasi independen

Sumber berupa sepuluh rekaman Indonesia dan empat rekaman Inggris dari [Google FLEURS](https://huggingface.co/datasets/google/fleurs), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). ID kalimat tidak beririsan dengan eksperimen terdahulu. Identitas semua penutur tidak diketahui. Dua rekaman Indonesia dibiarkan bersih, empat dicampur dengan suara bahasa Inggris dan empat dengan potongan [gameplay beserta atribusi dan lisensinya](OVERLAP_SEPARATION.md#hasil-campuran-terkontrol). Empat latar berasal dari video yang pernah digunakan. Waktu mulai latar berturut-turut 40, 16, 62 dan 48 detik. Kalimat, rekaman target dan kombinasi campuran merupakan data baru.

Tiga detik pertama dibiarkan bersih sebagai contoh suara. Bagian itu ikut dinilai dalam WER satu kalimat. Rasio level target dan pengganggu −3, 0 atau +3 dB. Ada 91,62 detik audio dan 151 kata acuan. Ambang dipilih dari data pengembangan sebelum menilai rekaman baru. Laporan memeriksa sidik jari sinyal dan mengulang keputusan pada pasangan hasil Whisper yang identik sebelum membuka acuan.

| Metrik | Audio asli | Ekstraksi selektif | Adaptif v1 | Adaptif v2 |
|---|---:|---:|---:|---:|
| Kesalahan / 151 kata | 67 | 47 | 52 | 53 |
| WER total | 44,37% | 31,13% | 34,44% | 35,10% |
| WER bersih, 27 kata | 3,70% | 3,70% | 3,70% | 3,70% |
| WER dengan suara Inggris, 61 kata | 60,66% | 34,43% | 36,07% | 37,70% |
| WER dengan gameplay, 63 kata | 46,03% | 39,68% | 46,03% | 46,03% |
| Kata terhapus | 16 | 6 | 15 | 15 |
| Estimasi waktu proses (detik) | 117,86 | 221,01 | 293,49 | 251,04 |
| Estimasi waktu CPU (detik) | 213,61 | 381,50 | 521,19 | 445,17 |

WER adalah jumlah substitusi, penghapusan dan sisipan dibagi jumlah kata acuan. Hasil v2 mengurangi 14 kesalahan dibandingkan audio asli, semuanya pada campuran dengan suara Inggris. CPU v2 masih 2,08 kali audio asli. Bila tanda hubung dipisah sebagai spasi, urutan metode berdasarkan jumlah kesalahan tetap sama (69, 49, 55, 56).

- V1 meminta delapan ekstraksi dan memilih tiga. V2 meminta enam dan memilih dua. Keduanya melewati dua cuplikan bersih.
- Pada baris 231, v2 melewatkan perbaikan satu kata karena keyakinan lokal tinggi. Pada baris 201, perlindungan kata di luar tumpang tindih menolak hasil yang sebenarnya menurunkan kesalahan dari 10 menjadi 4. Pada baris 236, mempertahankan audio asli mencegah tiga kesalahan tambahan.
- Semua metode memakai faster-whisper small berbahasa Indonesia, INT8, dua thread CPU dan beam 1. Jalur selektif menggunakan audio hasil ekstraksi di rentang tumpang tindih setiap kali terdeteksi. Biaya merupakan penjumlahan pengukuran tunggal tahapan yang diperlukan, tanpa pemuatan model dan I/O. Pembanding selektif dibebani ekstraksi semua cuplikan seperti eksperimen pertama. Pengamatan aktual di worker memakai kembali diarization dan konteks berbeda. Tabel tidak mengukur latensi layanan API.

## Data pengembangan dan gameplay asli

Pada delapan kasus [eksperimen sebelumnya](ADAPTIVE_TRANSCRIPT_SELECTION.md), jumlah kesalahan turun dari 34 menjadi 26 dari 97 kata dan CPU dari 366,05 menjadi 335,72 detik. Kasus tersebut dipakai untuk mengembangkan aturan. Keunggulan akurasi terhadap v1 tidak terulang pada set independen.

Pada [video QQV-0OUGxGs](https://youtu.be/QQV-0OUGxGs?t=25), trek Indonesia detik 25–45, dua cuplikan sepuluh detik dinilai bersama. Teks yang diberikan setelah prediksi berisi dialog beberapa orang dengan salinan takarir ganda dan waktu kasar. Acuan 70 kata mengikuti pertanyaan tentang ibu di awal hingga kalimat tentang Big Mac. Duplikat takarir dihapus, pengulangan di dalam satu ucapan dipertahankan. Ejaan serta penulisan nominal uang tetap memengaruhi WER. Angka berikut merupakan perkiraan untuk seluruh dialog dan tidak membuktikan akurasi satu pembicara.

| Metode | Kesalahan / 70 | WER | Waktu CPU (detik) |
|---|---:|---:|---:|
| Bilingual aplikasi | 21 | 30,00% | 90,81 |
| Audio asli, Indonesia | 21 | 30,00% | 46,67 |
| Ekstraksi selektif | 29 | 41,43% | 95,39 |
| Adaptif v1 | 21 | 30,00% | 142,06 |
| Adaptif v2 | 21 | 30,00% | 48,09 |

V2 melewati kedua ekstraksi karena keyakinan lokal. Jalur bilingual menggunakan VAD aplikasi pada 20 detik audio berurutan, beam 3 dan pemilihan bahasa Indonesia/Inggris per segmen. Waktu bilingual diukur langsung di luar pemuatan model. Perbedaan segmentasi dan parameter membatasi perbandingan.

Pada dua cuplikan Windah, v2 dan audio asli tetap 8 kesalahan dari 13 kata. Pada MrBeast sebelumnya keduanya 12 dari 42. Pengujian ini tidak memberikan bukti tambahan untuk mengaktifkan penggantian teks. Uji integrasi GTA memakai Whisper dan VoxLock asli pada 56,30–59,00 detik dengan contoh 0,20–4,20 detik. Saat menggunakan kembali giliran pembicara tersimpan, satu dekode tambahan menghabiskan 15,09 detik waktu proses dan 26,53 detik CPU termasuk pemuatan VoxLock. Kandidat ditolak. Teks dan waktu tampil identik dengan pengamatan dimatikan.

Uji kedua menghitung ulang giliran pembicara pada 59 detik pertama GTA. Teks dan waktu tetap identik. Satu saran ekstraksi kembali ditolak dengan tambahan waktu 14,10 detik dan CPU 25,63 detik. Angka tersebut hanya mencakup pengamatan. Memori seluruh proses sempat mencapai 2,1 GiB. Pyannote mengeluarkan peringatan statistik simpangan baku untuk jumlah sampel kecil. Proses selesai dengan keluaran valid dan pemeriksaan kesetaraan lulus.

**Keputusan rilis berikutnya** memerlukan bukti penurunan kesalahan pada video asli dengan acuan khusus streamer, termasuk ucapan sah yang berulang, serta biaya tambahan yang dapat diterima. Evaluasi ulang ketepatan perlindungan kata di sekitar batas deteksi dan bandingkan dengan ekstraksi selektif satu kali dekode. Gunakan rekaman lain setelah kalibrasi berikutnya.

## Mekanisme

- Pemilih memeriksa sedikitnya 200 ms tumpang tindih. Ia melewati ekstraksi bila skor keseluruhan minimal −0,20 atau bila skor minimal −0,90 dan rerata probabilitas kata dalam rentang bertumpuk dengan toleransi 150 ms minimal 0,72.
- Skor menggabungkan probabilitas log, keyakinan per kata, probabilitas tanpa ucapan dan rasio kompresi seperti [versi pertama](ADAPTIVE_TRANSCRIPT_SELECTION.md). Biasanya diperlukan kenaikan 0,05. Pada skor kandidat antara −1,25 dan −1, diperlukan kenaikan 0,10. Peluang tanpa ucapan ≥0,60, kompresi >2,4, skor di bawah −1,25 dan pengulangan ekstrem pada kandidat menggagalkan penggantian. Pemulihan transkrip kosong tetap memerlukan skor minimal −1.
- Enam pengulangan sebuah kata atau empat pengulangan frasa dua hingga empat kata memicu pemeriksaan tambahan. Tanda hubung ikut memisahkan kata. Bagian berulang dikecualikan dari pemeriksaan panjang ketika memulihkan transkrip dengan kenaikan skor minimal 0,05. Masih ada risiko salah mengenali seruan yang sengaja diulang. Pemilih tidak menghapus kata langsung dari transkrip.
- Tolak pemendekan lebih dari 20% kata atau 30% karakter pada bagian yang diperiksa. Pertahankan jumlah kemunculan kata berprobabilitas minimal 0,85 di luar tumpang tindih. Kasus tidak pasti tetap memakai audio asli.

## Integrasi tahap evaluasi

Mode ini berada di proses Fokus Streamer Indonesia. Konfigurasi awal `FOCUS_ADAPTIVE_SHADOW=0` mempertahankan jalur yang ada. Hanya nilai `1` yang mengaktifkan pengamatan. Fitur tidak diterapkan pada jalur bilingual. Tidak ada perubahan basis data, permintaan API, atau transkrip yang ditayangkan.

Worker memakai kembali giliran pembicara Community-1 yang sudah dihitung. Rentang dua penutur harus melibatkan penutur target dan dipetakan ke potongan audio gabungan tanpa jeda buatan. Contoh suara harus utuh 3–10 detik, memiliki sinyal dan bebas dari pembicara lain menurut diarization. Jika tidak memenuhi syarat, transkripsi utama tetap berjalan. Setiap jendela hingga 25 detik hanya boleh didekode ulang sekali. Batas tambahan tiga jendela per video dipilih untuk membatasi waktu tunggu. Hanya blok hingga 10 detik dengan tumpang tindih yang diproses VoxLock. Transisi tepi 20 ms.

Kolom tambahan `adaptive_evaluation` pada hasil Fokus Streamer merangkum jumlah permintaan ekstraksi, dekode tambahan, saran perubahan, alasan, waktu proses dan CPU selama pengamatan. Waktu ini mencakup pemuatan pertama VoxLock bila diperlukan. Teks alternatif dan cuplikan suara tidak dimasukkan ke metadata. Kegagalan model menghasilkan `shadow_error` dan menghentikan percobaan lanjutan. Kesalahan inisialisasi pengamat menghasilkan `initialization_failed`. Untuk kembali ke jalur semula, matikan variabel dan mulai ulang backend.

### Uji lokal

Dari folder `backend`, siapkan [lingkungan Fokus Streamer](STREAMER_FOCUS.md) dengan akses model lokal dan [wheel serta bobot VoxLock](TARGET_SPEAKER_EXTRACTION.md#menjalankan-ulang). Berikut perintah PowerShell untuk menguji dengan aset lokal tersebut. Variabel hanya berlaku bagi proses yang dijalankan dari sesi ini. Jangan menambahkan direktori unggahan pengguna ke jalur impor.

```powershell
$exp = "storage/experiments"
$app = ".venv312/Scripts/python.exe"
$focus = ".venv-diarization/Scripts/python.exe"
$env:FOCUS_VOXLOCK_DIR = (Resolve-Path "$exp/overlap_validation/tse").Path
$wheel = "$env:FOCUS_VOXLOCK_DIR/voxlock-1.3.1-py3-none-any.whl"
if ((Get-FileHash -Algorithm SHA256 $wheel).Hash -ne "1BBC2E285E9D6D8B84844F631DB9E2995545C612B998234347129D34E6523D2A") { throw "Periksa wheel" }
$env:PYTHONPATH = $wheel
& $app -m unittest discover -s tests -q
& $app "$exp/test_focus_validation.py"
& $focus "$exp/smoke_focus_shadow.py"
```

Uji GTA memerlukan `gta.wav` dan `gta_turns.json` lokal dari pengujian sebelumnya. Opsi `--live` menghitung ulang giliran pembicara. Deteksi ulang bisa menghasilkan rentang berbeda. Untuk uji aplikasi pada lingkungan terpisah, pasang wheel tepercaya ke `.venv-diarization`, tetapkan direktori absolut bobot melalui `FOCUS_VOXLOCK_DIR` dan aktifkan `FOCUS_ADAPTIVE_SHADOW=1` sebelum memulai backend. Proses memeriksa SHA-256 kedua bobot ONNX. Tidak ada unduhan otomatis saat inferensi.

### Mengulang pengujian independen

Siapkan empat berkas gameplay lewat [petunjuk pemisahan suara](OVERLAP_SEPARATION.md#mengulang-eksperimen). Gunakan variabel PowerShell di atas.

```powershell
$root = "$exp/adaptive_validation"
$base = "$root/validation2"
& $app "$exp/prepare_focus_validation.py" --fetch
& $focus "$exp/detect_adaptive.py" --base $base
& $app "$exp/run_adaptive.py" extract --base $base
& $app "$exp/run_adaptive.py" transcribe --base $base
& $app "$exp/report_focus_validation.py" --base $base
```

Untuk hasil terdahulu, siapkan ulang berkas berpasangan melalui [prosedur versi pertama](ADAPTIVE_TRANSCRIPT_SELECTION.md#mengulang-eksperimen) dan jalankan perintah berikut. Simpan acuan dialog di `$root/qqv/answers.json` pada properti `combined_reference`. Perintah terakhir memerlukan acuan tersebut.

```powershell
& $app "$exp/report_focus_validation.py" --base $root "$root/qqv" "$root/windah" "$root/beast"
& $app "$exp/benchmark_dialogue.py" --base "$root/qqv"
```

Laporan lokal `relative_report.json` memuat urutan metode `original`, `extracted`, `adaptive` (versi pertama) dan `relative` (versi kedua). Media, acuan percakapan, bobot dan hasil per kata tetap lokal.
