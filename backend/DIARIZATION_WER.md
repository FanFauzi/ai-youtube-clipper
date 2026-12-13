# Evaluasi transkripsi streamer

Eksperimen ini berjalan terpisah dari API. Gunakan rekaman yang Anda miliki atau berhak proses. Skrip membandingkan dua masukan Faster-Whisper untuk referensi dan rentang waktu yang sama.

- Baseline memakai seluruh sinyal mono dalam rentang tersebut.
- Diarization memakai irisan rentang tersebut dengan giliran bicara eksklusif target dari Pyannote. Suara game yang tumpang tindih masih bisa terdengar.

## Menjalankan ulang

Gunakan Python 3.12 di folder `backend` dan environment tersendiri. Lewati pembuatan environment dan instalasi jika `.venv-diarization` sudah siap.

```powershell
python -m venv .venv-diarization
.\.venv-diarization\Scripts\python.exe -m pip install -r requirements-diarization.txt
$python = ".\.venv-diarization\Scripts\python.exe"
& $python storage/experiments/test_wer.py -v
& $python storage/experiments/evaluate_diarization_wer.py --mode both
```

Secara default, model diambil dari cache lokal. Untuk unduhan pertama, dapatkan akses ke `pyannote/speaker-diarization-community-1`, siapkan `HF_TOKEN` lewat environment terminal dan tambahkan `--allow-download`. Simpan token di luar Git. Audio tetap diproses di CPU.

- File bawaan adalah `storage/experiments/sample_stereo_original_30s.wav` (16 kHz) dan `storage/experiments/reference.example.json`. Audio tidak disertakan di Git.
- Untuk rekaman lain, salin contoh ke `storage/experiments/reference.local.json`. Masukkan label speaker yang sudah diperiksa untuk rekaman itu dan transkrip manual target per rentang dalam detik. Rentang harus berurutan, tidak tumpang tindih, dan berada di dalam rekaman. Label dapat berubah antarrekaman.
- Pilih `--mode samples` (default) untuk menilai tiap rentang terpisah. Gunakan `--mode full` atau skrip `evaluate_full_audio_diarization.py` hanya jika gabungan teks mencakup seluruh ucapan target. Mode `both` menjalankan keduanya dengan satu kali diarization. Mode penuh menyisipkan hening 250 ms di antara giliran target.
- Tambahkan `--save-audio` pada mode penuh untuk memeriksa hasil pilihan di `wer_selected.wav`. Laporan lokal `wer_samples.json`, `wer_full.json`, atau `wer_both.json` berisi batas eksklusif, hipotesis, kesamaan input, durasi dan kesalahan tiap sampel. Eksekusi ulang menimpa laporan untuk mode yang sama.

```powershell
& $python storage/experiments/evaluate_diarization_wer.py --audio storage/experiments/rekaman.wav --reference storage/experiments/reference.local.json --mode both --save-audio
```

## Membaca hasil

Teks dinormalisasi dengan Unicode NFKC, huruf kecil dan penghapusan tanda baca. WER dihitung dari jumlah substitusi (S), penghapusan (D) dan penyisipan (I) dibagi jumlah kata referensi di seluruh sampel. WER dapat melebihi 100% ketika banyak kata tambahan muncul. Jika beberapa jalur edit sama pendeknya, perhitungan mendahulukan substitusi, lalu penghapusan, lalu penyisipan. Jika target tidak aktif dalam suatu sampel, semua kata referensinya dihitung sebagai penghapusan.

Nilai `improvement_pp` adalah WER baseline dikurangi WER setelah seleksi dalam poin persentase. Waktu inferensi seleksi memasukkan satu kali diarization atas rekaman utuh per skenario. Waktu pemuatan model dan pembacaan file dikecualikan. Kedua skenario memakai ulang hasil diarization yang sama.

## Pengukuran 13 Desember 2026

Satu rekaman stereo 29,983 detik, 16 kHz, dengan tiga ujaran dan 13 kata referensi. Label `SPEAKER_01` berasal dari verifikasi pendengaran sebelumnya pada rekaman ini. Pyannote Community-1 memberikan dua giliran eksklusif sekitar 2,242–4,047 dan 5,701–10,679 detik. Versi dependensi yang dipakai ada di `requirements-diarization.txt`. Pengujian dilakukan pada Python 3.12.10 di Windows, CPU dua thread, Faster-Whisper `small` int8, satu worker, bahasa Indonesia, beam size dan best of 1, tanpa VAD dan tanpa konteks sebelumnya.

### Kontrol variasi keluaran

Pengujian awal dengan pengaturan temperature bawaan Faster-Whisper menghasilkan WER 46,15% untuk baseline dan 38,46% untuk seleksi pada tiga potongan. Selisih satu kesalahan berasal dari potongan ketiga. Hasil seleksi sama persis dengan audio asli setelah 15 sampel terakhir (0,9375 ms) dipangkas. Saat transkripsi diulang pada sinyal itu, jumlah kesalahan berubah dari 4 ke 5. Konfigurasi bawaan memungkinkan percobaan ulang pada temperature yang lebih tinggi. Karena itu, skrip menetapkan `temperature=0.0` untuk kedua metode pada pengukuran berikut.

### Perbandingan pada temperature tetap

| Skenario | S/D/I baseline | S/D/I seleksi | WER baseline | WER seleksi | Inferensi baseline | Inferensi seleksi |
|---|---|---|---:|---:|---:|---:|
| 2,24–4,05 dtk | 0/0/0 | 0/0/0 | 0% | 0% | | |
| 5,70–6,50 dtk | 0/1/0 | 0/1/0 | 33,33% | 33,33% | | |
| 7,16–10,68 dtk | 3/0/2 | 3/0/4 | 125% | 175% | | |
| Tiga potongan | 3/1/2 | 3/1/4 | 46,15% | 61,54% | 22,21 dtk | 82,97 dtk |
| Rekaman penuh | 13/0/20 | 1/0/4 | 253,85% | 38,46% | 17,06 dtk | 69,67 dtk |

Pyannote memerlukan 61,33 detik. Seluruh pengukuran kedua skenario dalam satu proses memerlukan 180,34 detik termasuk pemuatan model. Puncak memori fisik proses Python yang teramati di Windows sekitar 2,09 GiB. PyTorch menampilkan peringatan derajat kebebasan pada perhitungan standar deviasi, tetapi inferensi selesai.

Pada tiga potongan, pemangkasan hanya menghilangkan sekitar 4,38 ms, 0,94 ms, dan 0,94 ms. Kedua metode kehilangan kata pertama pada potongan kedua. Perbedaan skor berasal dari dua penyisipan tambahan pada potongan ketiga. Saat potongan ketiga diuji ulang dengan temperature tetap dan pemotongan manual yang sama, kedua hipotesis cocok dengan hasil masing-masing.

Untuk rekaman penuh, Whisper menerima 29,98 detik pada baseline dan 7,03 detik setelah seleksi termasuk jeda. Referensi hanya berisi ucapan streamer. Kata tambahan dari suara game ikut dihitung sebagai kesalahan. Angka ini mengukur kecocokan dengan target pada satu rekaman dan bergantung pada kelengkapan referensi manual. Verifikasi kembali akhir ujaran ketiga dan kelengkapan seluruh ucapan streamer sebelum memakai skor ini untuk keputusan produk.

**Keputusan sementara** — Pertahankan pipeline produksi. Uji lagi dengan beberapa rekaman berizin, termasuk ujaran bersih, pergantian speaker dan suara yang bertumpang tindih. Verifikasi label per rekaman, gunakan transkrip target lengkap dan laporkan WER serta waktu per kondisi.
