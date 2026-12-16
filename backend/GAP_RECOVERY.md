# Pemulihan ucapan yang hilang di Fokus Streamer

16 Desember 2026 • [Audit dialog sebelumnya](DIALOGUE_ARTIFACTS.md) • [Pemeriksaan transkrip](SMART_RETRY.md)

**Fitur uji coba, nonaktif secara bawaan.** Pada satu cuplikan DataHive 3, sistem memulihkan dua dari sembilan kata acuan solo dengan biaya CPU lebih rendah dibandingkan mengulang seluruh jendela. Pada sepuluh cuplikan tambahan, tidak ada sisipan yang lolos. Manfaat pada video lain masih perlu diuji.

Jika usulan otomatis ditolak atau ada kata yang salah, [Pulihkan dialog](DIALOGUE_REVIEW.md) menyediakan pemilihan waktu, audio dan draf yang bisa ditinjau sendiri.

## Penggunaan

Siapkan [Fokus Streamer](STREAMER_FOCUS.md) dan model Faster-Whisper `base` di cache lokal akun worker. Model utama tetap `small`. Jika perlu, unduh model tambahan sekali dari folder `backend` di lingkungan diarization.

```powershell
& ./.venv-diarization/Scripts/python.exe -c "from faster_whisper import WhisperModel; WhisperModel('base', device='cpu', compute_type='int8', cpu_threads=2)"
```

Tambahkan `FOCUS_GAP_RECOVERY=1` ke `backend/.env`, mulai ulang backend lalu jalankan **Transkripsi fokus**. Opsi ini dapat dipakai sendiri. Kembalikan ke `0` untuk mematikannya. Transkripsi bilingual dan hasil lama tetap sama.

Lihat `transcription_checks.alerts` di `transcript_streamer.json`. Waktu dalam detik mengacu pada video. Dengarkan kembali setiap bagian yang ditambahkan.

- `gaps` berisi interval ucapan terdeteksi tanpa kata. `retry=gaps` berarti worker mencoba mendekode potongan yang terpilih. `retry_seconds` termasuk konteks dan jeda buatan.
- `gap_recovered` mencatat `insertions` dan `inserted_words`. Kata lama dipertahankan meski satu kelompok subtitle dapat dibagi agar sisipan tampil sesuai waktu.
- `no_eligible_gap`, `budget`, `weak_gap` dan `bad_timing` mempertahankan teks lama. `gap_model_unavailable` berarti inisialisasi model tambahan gagal. Worker tidak mengunduh model maupun mencoba memuatnya berulang kali.
- Saat `FOCUS_SMART_RETRY=1`, mode ini menggantikan pengulangan seluruh jendela untuk celah ucapan. Koreksi pengulangan lokal yang diaktifkan tetap didahulukan jika ada bagian yang dicurigai. Batas bersama adalah satu percobaan per menit audio target, dibulatkan ke atas, maksimal tiga per proyek dalam satu proses.

## Cara kerja

1. Periksa jeda minimal 1,5 detik dalam setiap potongan audio asli. Ambil irisan minimal satu detik dengan deteksi aktivitas suara (VAD). Lewati percobaan jika total ucapan terpilih kurang dari dua detik.
2. Utamakan rentang panjang. Tambahkan konteks maksimal 200 ms di kedua sisi tanpa mengambil kata lama atau melintasi batas potongan. Susun secara kronologis dengan hening 250 ms di antara potongan. Batasi sekali dekode hingga 12 detik termasuk konteks. Untuk satu interval yang terlalu panjang, ambil bagian awal dan sisakan konteks di ujung.
3. Muat `base` INT8 dua thread hanya saat diperlukan dan pakai kembali selama proyek berjalan. Dekode bahasa Indonesia dengan beam 1 dan pembatas pengulangan. Tolak waktu rusak, kemungkinan hening ≥0,4, rasio kompresi >2,4 atau pengulangan ekstrem.
4. Hanya sisipkan rangkaian minimal dua kata berurutan yang mencakup dua token berbeda. Probabilitas setiap kata minimal 0,7. Semua kata harus berada sepenuhnya di dalam ucapan yang hilang. Tolak pengulangan kata tetangga di batas terdekat. Suara bersamaan, salah dengar dan pecahan kalimat tetap mungkin terjadi.

## Hasil uji

### Perbandingan berpasangan pada DataHive 3

Audio 15–40 detik dari [DataHive Indonesian Conversations Sample](https://huggingface.co/datasets/datahiveai/indonesian-conversations-sample) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Tiga putaran di `.venv-diarization`. Setiap putaran mendekode ulang 25 detik dengan `small` dan memakai hasil awal yang sama untuk kedua metode. Urutan dibalik pada putaran kedua. Audio mono tanpa pengemasan pembicara. Acuan parsial dan ejaan mengikuti [uji pemotongan](DIALOGUE_ARTIFACTS.md). Cuplikan ini sudah dipakai saat pengembangan.

| Ukuran | Ulang seluruh jendela, small beam 3 | Ulang lima celah, base beam 1 |
|---|---:|---:|
| Audio dekode ulang | 25,00 dtk | 11,736 dtk |
| Median CPU pemeriksaan dan dekode ulang | 29,80 dtk | 10,88 dtk |
| Median CPU termasuk dekode awal | 52,44 dtk | 32,89 dtk |
| Kata acuan solo hilang | 9/9 | 7/9 |
| Kecocokan frasa parsial | 0/4 | 0/4 |

Median CPU percobaan ulang turun 63,5% dan median CPU total turun 37,3%. Total dihitung per putaran sebelum mengambil median. Biaya selektif mencakup pemuatan `base` setiap putaran. Pemuatan awal `small`, diarization, penilaian dan I/O di luar angka ini. Tanpa percobaan ulang median dekode awal hanya 22,02 detik CPU. Perbandingan ini mengubah ukuran model dan beam sekaligus dengan panjang audio.

Hasil awal kosong. Ketiga putaran selektif memulihkan dua kata yang sama pada 18,676–19,196 detik relatif terhadap cuplikan. Seluruh percobaan ulang jendela penuh ditolak. Dua kata yang sesuai acuan belum cukup untuk memulihkan kalimat lengkap.

### Pemeriksaan tambahan

- Pada empat cuplikan [uji sebelumnya](DIALOGUE_ARTIFACTS.md), pemutaran ulang hasil awal memberi 22 kesalahan dari 27 kata solo, dibandingkan 24 sebelum pemulihan. Hanya DataHive 3 menerima sisipan. Pada DataHive 6 dan Windia durasi ucapan yang terlewat terlalu pendek. DataHive 10 tidak memiliki celah yang memenuhi syarat. Metode dua potongan sebelumnya juga menghasilkan 22 kesalahan solo dan memulihkan lebih banyak kata frasa parsial (6/25 dibandingkan 0/25). Metrik frasa tidak menilai sisipan.
- Sepuluh jendela tambahan dari rekaman DataHive 3, 4, 6, 9 dan 10, masing-masing 25 detik. Kelompok pertama dimulai pada detik 75. Kelompok kedua pada detik 375, 175, 250, 200 dan 225, dipilih berdasarkan jarangnya ucapan menurut VAD. Satu putaran per jendela. Tujuh dilewati, tiga dengan hasil awal kosong tetap kosong karena usulan lemah. Ini pengujian cuplikan baru dari sumber yang sama.
- Kontrol [Google FLEURS](https://huggingface.co/datasets/google/fleurs) bahasa Indonesia ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), lima kalimat validasi dengan hasil awal sengaja dikosongkan. Tiga putaran per kalimat. Dari 62 kata acuan, 24 cocok, empat substitusi, 34 penghapusan, nol sisipan menurut WER. Hasil ini hanya menguji pemulihan saat kata dihilangkan secara terkontrol.

## Reproduksi

Gunakan data lokal berizin dan [format acuan per interval](NATURAL_DIALOGUE.md#reproduksi-lokal). Dari `backend/storage/experiments/adaptive_validation`, gunakan nama keluaran baru setiap kali. Hasil pemutaran ulang dapat memuat kata mentah dan tetap disimpan lokal.

```powershell
$worker = '../../../.venv-diarization/Scripts/python.exe'
& $worker ../benchmark_gap_recovery.py paired.json --paired natural_id3.npy dh3_audit.json
$asr = '../../../.venv312/Scripts/python.exe'
& $asr ../benchmark_gap_recovery.py replay.json --case natural_id3.npy dh3_artifact_run.json dh3_audit.json --case natural_id6.npy dh6_artifact_run.json dh6_audit.json --case windia_ct.npy windia25_run.json windia25_audit.json --case natural_id10.npy dh10_run.json dh10_audit.json --fleurs ../fleurs_validation
```

`--paired` menjalankan kebijakan worker pada satu NPY mono float32 16 kHz maksimal 25 detik. `--case` memeriksa SHA-256 terhadap jendela awal tersimpan, menghitung ulang VAD dari audio dan mempertahankan semua kata yang tampil. Gunakan `-` sebagai pengganti acuan untuk menguji tanpa skor. Pada mode ini model hanya dimuat sekali dan biayanya ada di `load`. Hasil pemutaran ulang tidak mengukur biaya seluruh worker.
