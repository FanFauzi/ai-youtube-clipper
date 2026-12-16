# Perbandingan langsung dengan aplikasi bilingual

Pengujian lanjutan pada 16 Desember membandingkan [pemilihan bahasa adaptif dan dekode dua bahasa](ADAPTIVE_LANGUAGE.md) dengan acuan kedua penutur untuk kasus bergantian.

Pengukuran 13 Desember 2026 pada CPU lokal, satu pengulangan per kasus dan metode. Pengujian ini menilai keluaran transkripsi. Belum ada perubahan pada API.

## Data

Sembilan rekaman [Google FLEURS](https://huggingface.co/datasets/google/fleurs) dari subset validasi, berlisensi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Sumber penelitian [Conneau dkk., FLEURS](https://arxiv.org/abs/2205.12446). Skrip memakai kolom `transcription` sebagai acuan. Setiap berkas sumber dipakai dalam satu kasus saja dan sembilan ID kalimat berbeda. Identitas pembaca tidak diverifikasi, sehingga jumlah pembicara unik tidak diketahui.

| Kasus | ID kalimat | Persiapan |
|---|---|---|
| Indonesia | 1515, 1537, 1598 | Tiga rekaman tunggal |
| Inggris | 1548, 1510 | Dua rekaman tunggal |
| Bergantian | 1561, 1578 | Indonesia lalu Inggris, jeda 0,5 detik |
| Tumpang tindih | 1531, 1652 | Berkas Inggris mulai 3 detik sebelum akhir berkas Indonesia |
| Game | Referensi lokal 13 kata | Rekaman proyek sebelumnya, dinilai terpisah |

Dua campuran dibuat secara digital. Level RMS tiap sumber disamakan dan puncak campuran disetel ke 0,9. Tiga detik adalah irisan waktu berkas, termasuk jeda bicara di dalamnya. Kelima rekaman tunggal tetap pada level aslinya. Semua jalur membaca WAV mono PCM 16-bit 16 kHz yang sama. Skrip ringkasan memeriksa SHA-256 masukan, pasangan referensi dan kesamaan setiap sampel hasil dekode PyAV dan SoundFile.

## Yang dibandingkan

- **Aplikasi lokal** menjalankan `transcription_service.transcribe_project` dari VS Code. Versi ini menggabungkan kedua kandidat di tingkat segmen dan menyaring duplikat berdasarkan waktu serta kemiripan teks. SHA-256 berkas saat pengujian adalah `bebbdaff835066acdcc8501fd6fdb13a34bbb59e9b61f4bc869cc5bd26133660`. Perubahan layanan lokal tersebut belum di-commit.
- **Aplikasi Git** menjalankan fungsi yang sama dari commit [9cd3ad8](https://github.com/FanFauzi/ai-youtube-clipper/blob/9cd3ad8/backend/transcription_service.py). Kode ini memilih satu kandidat bahasa per potongan 20 detik. Model ditetapkan ke `small` agar sama dengan metode lain. Default kode Git adalah `base`.
- **Satu bahasa** memakai beam 1, temperature 0, tanpa VAD. Bahasa target diberikan sebelumnya, Inggris untuk rekaman Inggris tunggal dan Indonesia untuk lainnya.
- **Pyannote** memakai konfigurasi satu bahasa setelah seleksi giliran bicara eksklusif, dengan jeda 250 ms. Label dipilih dari durasi bicara terpanjang dalam empat detik awal saat target tampil sendiri. Pada video game, patokan adalah rentang terverifikasi 2,24–4,05 detik. Jika patokan kosong, hipotesis kosong dihitung sebagai penghapusan. Label tidak dipilih berdasarkan skor WER.

Kedua versi aplikasi memproses kandidat Indonesia dan Inggris memakai beam 3 dan VAD. Keduanya memakai objek pengganti database dan model yang dimuat satu kali per proses. Proses pemilihan kandidat dan penulisan transkrip tetap dijalankan oleh kode aplikasi. Kontrol satu bahasa dan Pyannote mendapat petunjuk tambahan. Perbedaan skor antarjalur mencakup perbedaan pengaturan inferensi selain seleksi speaker.

## Hasil

WER memakai total kesalahan dibagi total kata acuan per kelompok. Nilai di atas 100% dapat muncul ketika banyak kata tambahan masuk ke transkrip. Untuk dua campuran, acuan utama hanya suara Indonesia. Rekaman game memakai acuan streamer yang kelengkapannya masih perlu ditinjau. Ucapan pembicara kedua yang ditranskripsikan dengan benar pun dapat menambah kesalahan jika acuannya hanya pembicara pertama.

| Target | Kata | Aplikasi lokal | Aplikasi Git | Satu bahasa | Pyannote |
|---|---:|---:|---:|---:|---:|
| Indonesia tunggal | 37 | 151,35% | 21,62% | 18,92% | 16,22% |
| Inggris tunggal | 35 | 37,14% | 0,00% | 0,00% | 2,86% |
| Gabungan lima rekaman tunggal | 72 | 95,83% | 11,11% | 9,72% | 9,72% |
| Bergantian, target Indonesia | 13 | 207,69% | 92,31% | 69,23% | 23,08% |
| Bergantian, kedua suara | 23 | 91,30% | 26,09% | 56,52% | 56,52% |
| Tumpang tindih, target Indonesia | 12 | 83,33% | 100,00% | 33,33% | 58,33% |
| Game, target streamer | 13 | 615,38% | 407,69% | 246,15% | 38,46% |

Untuk suara bergantian, baris kedua suara memakai gabungan acuan Indonesia lalu Inggris pada masukan yang sama. Untuk suara tumpang tindih, tidak ada acuan urutan kata antarpembicara. Pengukuran game kali ini memakai mono PCM16 yang seragam. Baseline menghasilkan 32 kesalahan, berbeda satu kata dari eksperimen sebelumnya yang merata-ratakan stereo ke float32.

| Biaya untuk delapan kasus (90,96 detik audio) | Aplikasi lokal | Aplikasi Git | Satu bahasa | Pyannote |
|---|---:|---:|---:|---:|
| Total proses | 164,11 dtk | 161,10 dtk | 64,73 dtk | 141,81 dtk |
| Puncak memori proses | 986 MiB | 996 MiB | 714 MiB | 2.495 MiB |

Waktu mencakup pembacaan WAV, inferensi, pemilihan keluaran, serta penulisan transkrip oleh layanan aplikasi. Pemuatan model, penyiapan input, perhitungan WER dan database riil tidak termasuk. Satu kali pengukuran per kasus belum cukup untuk menilai variasi waktu.

## Temuan dan keputusan

Pada empat dari lima rekaman tunggal, layanan lokal mempertahankan kandidat dua bahasa pada waktu yang sama. Dari 69 kesalahan, 61 berupa penyisipan. Ketika hanya segmen berlabel bahasa acuan dipertahankan untuk diagnosis, kesalahan turun menjadi 8. Pemilihan tersebut memakai bahasa yang diketahui sebelumnya dan belum menjadi kemampuan otomatis aplikasi.

Versi Git memilih satu bahasa per potongan. Pada suara bergantian, strategi itu menghasilkan 6 kesalahan dari 23 kata untuk kedua suara, sedangkan versi lokal menghasilkan 21. Pada campuran tumpang tindih, versi Git hanya mengeluarkan kandidat Inggris dan mencatat 12 kesalahan dari 12 kata target Indonesia.

Prioritaskan pengujian pemilihan kandidat per rentang pada layanan bilingual. Bandingkan dengan strategi Git yang memilih satu bahasa per potongan. Periksa secara khusus pergantian bahasa di tengah potongan dan pastikan dua suara yang memang bersamaan tidak ikut terhapus. Pertahankan Pyannote sebagai eksperimen karena skor target membaik saat pembicara bergantian tetapi memburuk pada campuran yang tumpang tindih dibandingkan kontrol satu bahasa. Perlu rekaman game independen tambahan dengan referensi lengkap sebelum menyimpulkan performa umum.

## Menjalankan ulang

Dari folder `backend` di PowerShell, pakai environment aplikasi `.venv312` (Faster-Whisper 1.2.1, PyAV 18.1.1, SoundFile 0.14.0, NumPy 2.5.5) dan [environment Pyannote](DIARIZATION_WER.md). Pada pengujian ini PyAV 19.0.2 tidak menerima argumen `metadata_errors` dari Faster-Whisper. Jalur Pyannote memakai SoundFile. Model harus sudah tersedia di cache.

```powershell
$app = ".\.venv312\Scripts\python.exe"
$diar = ".\.venv-diarization\Scripts\python.exe"
$exp = "storage/experiments"
& $app "$exp/test_bilingual.py"
& $app "$exp/test_wer.py"
& $app "$exp/prepare_fleurs.py"
& $app "$exp/compare_bilingual.py" bilingual
& $app "$exp/compare_bilingual.py" baseline
& $diar "$exp/compare_bilingual.py" diarized
& $app "$exp/summarize_bilingual.py"
```

Untuk menyertakan rekaman game lokal, tambahkan `--game` di setiap pemanggilan `compare_bilingual.py`. Skrip persiapan mengunduh sembilan berkas dan memeriksa ID kalimat. Inferensi berjalan offline. Data unduhan, masukan dan hipotesis tersimpan di `fleurs_validation/` dan `comparison_data/` di bawah folder eksperimen. Eksekusi ulang menimpa hasil metode terkait.

Untuk membandingkan dua versi, tempatkan salinan kode layanan tepercaya di folder terpisah. Contoh berikut memakai PowerShell 7 dan commit yang diukur.

```powershell
$alt = "$exp/service_9cd3ad8"
New-Item -ItemType Directory -Path $alt -Force
git show 9cd3ad8:backend/transcription_service.py | Set-Content -Encoding utf8 "$alt/transcription_service.py"
& $app "$exp/compare_bilingual.py" bilingual --service-dir $alt
& $app "$exp/summarize_bilingual.py" --alternate
```

Skrip memakai kode layanan aktif untuk kolom bilingual. Untuk mereproduksi kolom lokal lama diperlukan versi berkas VS Code dengan hash di atas.

## Seleksi per segmen

Delapan kasus di atas diuji ulang pada 13 Desember 2026 setelah layanan bilingual diperbarui. Ketiga kolom memakai Whisper `small`. Kolom lokal lama merujuk pada berkas VS Code sebelum perubahan. Kolom Git merujuk pada strategi satu bahasa per 20 detik di commit `9cd3ad8`. Skor di bawah berupa jumlah kesalahan dibagi jumlah kata acuan dan WER.

| Acuan | Lokal lama | Git 9cd3ad8 | Seleksi per segmen |
|---|---:|---:|---:|
| Indonesia tunggal | 56/37 (151,35%) | 8/37 (21,62%) | 7/37 (18,92%) |
| Inggris tunggal | 13/35 (37,14%) | 0/35 (0%) | 0/35 (0%) |
| Gabungan lima rekaman tunggal | 69/72 (95,83%) | 8/72 (11,11%) | 7/72 (9,72%) |
| Bergantian, kedua suara | 21/23 (91,30%) | 6/23 (26,09%) | 6/23 (26,09%) |
| Bergantian, hanya Indonesia | 27/13 (207,69%) | 12/13 (92,31%) | 12/13 (92,31%) |
| Tumpang tindih, hanya Indonesia | 10/12 (83,33%) | 12/12 (100%) | 10/12 (83,33%) |
| Game, hanya streamer | 80/13 (615,38%) | 53/13 (407,69%) | 37/13 (284,62%) |

Layanan menjalankan deteksi aktivitas suara sekali, memisahkan ujaran pada jeda sekitar 800 ms, dan membatasi rentang hingga sekitar 20 detik. Setiap rentang diproses dalam bahasa Indonesia dan Inggris dengan beam 3 dan temperature 0. Skor segmen memakai log probabilitas rata-rata dengan penalti pengulangan serta kemungkinan hening. Jika dua kandidat menutupi setidaknya 50% rentang yang lebih pendek, kandidat dengan skor lebih tinggi mendapat prioritas. Skor sama mengutamakan durasi lebih panjang, lalu waktu mulai lebih awal dan urutan bahasa yang tetap.

Pada campuran tumpang tindih, satu kandidat awalnya menutupi delapan detik meski teksnya hanya memuat frasa di bagian akhir. Jika ada satu kecocokan frasa minimal dua kata dalam batas waktu yang lebih sempit pada jalur bahasa lain, layanan memakai batas yang lebih sempit sebelum pemilihan. Ujaran awal kini tetap muncul. Batas tersebut merupakan perkiraan Whisper. Dua suara yang benar-benar bersamaan masih dapat saling menutupi.

- Penyisipan pada lima rekaman tunggal turun dari 61 menjadi 0 dibandingkan versi lokal lama. Versi Git sebelumnya juga mencatat 0 penyisipan.
- Pada campuran bergantian, label terpilih berurutan `id` lalu `en`. Uji tambahan menggabungkan ulang rekaman Inggris 1510 dan Indonesia 1537 dengan jeda 0,5 detik dalam urutan sebaliknya. Labelnya `en` lalu `id`, dengan 1 kesalahan dari 34 kata. Uji tambahan ini memakai ulang sumber yang sama dan tidak masuk total delapan kasus.
- Total waktu delapan kasus naik dari 164,11 menjadi 185,70 detik (sekitar 13,2%). Puncak memori proses tercatat 714 MiB. Angka ini berasal dari satu kali pengukuran per kasus, dengan pemuatan model di luar waktu proses.
- Perubahan batas VAD, temperature dan metode seleksi diuji bersama. Kasus yang sama dipakai untuk penyetelan dan verifikasi. Diperlukan pengujian pada rekaman lain untuk mengukur kemampuan generalisasi.

Untuk menguji layanan yang aktif, jalankan perintah pengujian bilingual di atas. Simpan hasil sebelumnya jika masih diperlukan. Dari folder `backend`, jalankan `.\.venv312\Scripts\python.exe -m unittest discover -s tests -v` untuk pengujian seleksi dan struktur JSON tanpa mengunduh model.
