# Konteks panjang dan kosakata gaming Indonesia

**15 Desember 2026.** Audio asli tetap menjadi sumber transkrip. Fitur baru tersedia sebagai opsi pada Fokus Streamer. Pengaturan bawaan dan transkripsi bilingual tetap sama. Ekstraksi suara hanya menghasilkan saran pada mode pengamatan.

## Keputusan

Belum ada alasan untuk menyalakan opsi baru secara umum. Pada rekaman pengembangan Windah, pemilihan jeda mencegah hilangnya bagian panjang ucapan. Pada dua bagian video yang disisihkan untuk penilaian akhir, WER tetap pada Windah dan memburuk satu kata pada MrBeast. Percobaan dengan kosakata tambahan menghabiskan CPU meskipun akhirnya tidak ada usulan koreksi yang dipakai.

## Cara menggunakan

Di `backend/.env`, opsi berikut dapat dicoba satu per satu. Mulai ulang backend setelah mengubah variabel. Nilai awal semuanya `0`. Untuk kembali ke perilaku standar, ubah kembali menjadi `0` dan mulai ulang.

```dotenv
FOCUS_LONG_CONTEXT=1
FOCUS_GAMING_HINTS=1
FOCUS_GAMING_TERMS=Free Fire,Mobile Legends,mabar
FOCUS_ADAPTIVE_SHADOW=0
```

- `FOCUS_LONG_CONTEXT` mengatur pemotongan giliran bicara panjang. Batas atas tetap 25 detik. Bila tersisa kurang dari delapan detik, algoritme memajukan batas agar sisa cukup panjang. Jika energi sekitar batas lebih rendah dari rerata jendela, batas dipertahankan. Jika tinggi, algoritme mencari jeda pada empat detik terakhir dengan bingkai 20 ms dan perataan 100 ms. Jeda harus memiliki energi kurang dari seperempat median. Seluruh sampel dipertahankan dan waktu kata dipetakan kembali ke video.
- `FOCUS_GAMING_HINTS` mengizinkan satu dekode ulang pada **audio asli**. Whisper selalu mulai tanpa petunjuk. Percobaan dipicu oleh kode campuran huruf dan angka yang meragukan atau beberapa kata berkeyakinan rendah yang mirip istilah kamus. Terdapat 22 istilah bawaan, termasuk GTA 6, NPC, jet, respawn, mabar, gua, nggak, dapet dan gimana.
- `FOCUS_GAMING_TERMS` menambah istilah yang dipisahkan koma dan diprioritaskan sebelum daftar bawaan. Maksimum tiga kata per istilah, 30 entri dan 210 karakter untuk seluruh petunjuk. Nama atau kalimat acuan tidak diambil otomatis dari takarir.
- Hasil tambahan diperiksa terhadap durasi, pengulangan, penyalinan petunjuk, perubahan panjang, kehilangan kata dan skor Whisper. Hanya kecocokan lokal dengan waktu beririsan dan bukti ejaan atau pengulangan istilah yang dapat mengganti kata. Misalnya, kode yang meragukan bisa dikenali kembali sebagai “GTA 6”. Kata lain dan waktu tampil asli dipertahankan. Mengganti seluruh teks dengan kandidat kedua pernah menyisakan dua kata pada cuplikan yang berisi puluhan kata.
- `FOCUS_ADAPTIVE_SHADOW` mengikuti [persiapan VoxLock](FOCUS_ADAPTIVE_VALIDATION.md#uji-lokal). Mode ini memakai giliran bicara yang sudah dihitung. Jika ada percobaan kosakata, ekstraksi dilewati pada jendela yang sama. Total paling banyak satu dekode tambahan per jendela. Batas tiga percobaan ekstraksi per video tetap berlaku. Kegagalan kandidat opsional mempertahankan hasil awal.
- Metadata `context` menyimpan status fitur, jumlah percobaan, jendela yang mendapat koreksi dan alasan keputusan. Metadata `adaptive_evaluation` tetap khusus pengamatan. Nilai istilah tambahan dan teks kandidat tidak disimpan di metadata.

## Risiko kehilangan kata

Pemilihan ekstraksi memakai rentang minimal 400 ms dengan bukti dua pembicara. Hanya rentang tanpa kata bertanda waktu, jeda tanpa cakupan kata minimal 450 ms, probabilitas kata lokal rata-rata di bawah 0,55 atau pengulangan ekstrem yang diproses. Pemisah bekerja pada potongan berbatas menggunakan [transisi dan pembatasan puncak sinyal](SINGLE_PASS_FOCUS.md). Whisper menerima kembali jendela dengan konteks lengkap. Ketika membandingkan hasil, pemeriksaan lokal menolak pengurangan kata atau hilangnya kata berkeyakinan tinggi di tengah rentang meskipun ada sisipan di tempat lain. Pengecualian pengulangan ekstrem serta pemeriksaan waktu dan urutan tetap berlaku.

Pada sepuluh campuran dan kontrol [data pengembangan sebelumnya](FOCUS_ADAPTIVE_VALIDATION.md), enam jendela meminta pemisahan dan dekode tambahan. Saran pengamatan menurunkan jumlah kesalahan dari 67 menjadi 45 pada 151 kata (44,37% menjadi 29,80%). Penghapusan turun dari 16 menjadi 8. Waktu CPU tambahan terukur 226,30 detik di luar 213,61 detik dekode asli yang dipakai ulang. Biaya deteksi dan pemuatan Whisper tidak dihitung. Angka ini mengukur usulan pada data yang telah dikenal dan tidak menggambarkan transkrip aktif atau akurasi gameplay baru.

## Evaluasi audio asli

Uji memakai faster-whisper small INT8, dua thread CPU, beam 1, bahasa Indonesia, waktu per kata dan audio mono 16 kHz. Untuk membandingkan pemotongan secara langsung, setiap rekaman diperlakukan sebagai satu rentang audio utuh. Jalur aplikasi pada video lengkap juga bergantung pada hasil diarization. Penilaian jendela panjang memakai teks setelah pemetaan kata ke video. WER dihitung dari seluruh substitusi, penghapusan dan sisipan dibagi jumlah kata acuan. Waktu CPU adalah jumlah biaya dekode yang dipakai setiap jalur. Pengukuran dilakukan satu kali, di luar pemuatan model. Dekode untuk audio identik dipakai ulang.

### Bagian baru setelah penyetelan

| Video dan cakupan | Kata | Tetap 25 detik | Jeda adaptif | Jeda dan koreksi lokal | CPU awal → dengan kedua opsi |
|---|---:|---:|---:|---:|---:|
| [Windah GTA 01:17–01:59](https://youtu.be/UtxufCJJJX4?t=77), target | 71 | 41 (57,75%) | 41 | 41 (57,75%) | 57,22 → 113,77 dtk |
| [MrBeast 03:06–03:44](https://youtu.be/QQV-0OUGxGs?t=186), dialog | 142 | 42 (29,58%) | 43 | 43 (30,28%) | 59,41 → 132,44 dtk |

Kedua bagian berasal dari video yang sudah diketahui, dengan interval berbeda dari pengembangan. Waktu takarir pengguna bersifat perkiraan. Duplikasi baris takarir dihilangkan, pengulangan dalam ucapan dipertahankan. Audio MrBeast memuat beberapa pembicara. Berkas WebM yang dipotong memiliki kelebihan durasi sekitar tujuh dan enam detik. Pengujian mengasumsikan kelebihan berada di awal dan mengambil 42 serta 38 detik terakhir. Frasa awal dan akhir diperiksa terhadap acuan, tanpa penandaan waktu per kata secara manual.

Pada Windah, batas tetap sama dan petunjuk gagal melewati pemeriksaan kata serta keandalan. Pada MrBeast, penghapusan turun dari 16 ke 13 tetapi substitusi dan sisipan bertambah. Tidak ada koreksi lokal yang lolos pada kedua cuplikan. Hasil ini belum mendukung aktivasi otomatis.

### Pengembangan

| Video | Kata | Tetap | Jeda adaptif | Jeda dan koreksi lokal | CPU awal → dengan kedua opsi |
|---|---:|---:|---:|---:|---:|
| Windah GTA 00:00–00:59 | 104 | 57 (54,81%) | 30 | 28 (26,92%) | 67,02 → 106,38 dtk |
| MrBeast QQV 00:25–01:01 | 101 | 25 (24,75%) | 25 | 25 (24,75%) | 57,77 → 57,77 dtk |

Pada Windah, pemotongan dekat jeda menurunkan penghapusan dari 49 ke 3. Koreksi lokal mempertahankan tiga penghapusan. Penggantian seluruh kandidat menghasilkan tujuh penghapusan. Pada MrBeast, versi awal yang menggeser batas meski audio sudah tenang menghasilkan 30 kesalahan. Sesudah pemeriksaan energi ditambahkan, batas 25 detik tetap digunakan. Kedua kasus ini dipakai untuk memilih aturan dan tidak dihitung sebagai validasi baru.

Pada uji tambahan dengan sembilan cuplikan yang batasnya sudah ditentukan, perbandingan memakai teks mentah Whisper. Tiga cuplikan GTA turun dari 32 menjadi 30 kesalahan pada 104 kata. Jumlah kemunculan istilah kamus yang cocok naik dari 12 menjadi 14 dari 19 kemunculan acuan. Empat cuplikan dialog MrBeast tetap 58 kesalahan pada 178 kata. Dua kontrol bersih [Google FLEURS](https://huggingface.co/datasets/google/fleurs) berlisensi [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) tetap satu kesalahan pada 27 kata. Pencocokan istilah menghitung frekuensi kemunculan dalam setiap cuplikan dan menerima akhiran “nya”. Ini tidak menguji ketepatan waktu tiap kata.

## Reproduksi

Siapkan aset lokal [pengujian satu dekode](SINGLE_PASS_FOCUS.md#reproduksi-lokal) dan [validasi sebelumnya](FOCUS_ADAPTIVE_VALIDATION.md#mengulang-pengujian-independen). Jalankan dari `backend` memakai variabel `$app`, `$exp`, `FOCUS_VOXLOCK_DIR` serta `PYTHONPATH` untuk wheel yang telah diperiksa. Semua inferensi menggunakan model lokal.

```powershell
& $app -m unittest discover -s tests -q
& $app "$exp/benchmark_gaming_context.py"
& $app "$exp/benchmark_long_context.py"
& $app "$exp/benchmark_long_context.py" --fresh
& $app "$exp/benchmark_loss_risk.py"
& $app "$exp/report_gaming_context.py"
& $app "$exp/report_gaming_context.py" --long
& $app "$exp/report_gaming_context.py" --fresh
```

Simpan bahan tambahan berizin di `storage/experiments/adaptive_validation/gaming_context` sebelum menjalankan skrip terkait.

- `answers.json` berisi objek dengan kunci `gta0` dan `gta18` untuk teks detik 0–18 dan 18–41. Acuan lainnya diambil dari pengujian sebelumnya.
- `gta_fresh.webm`, `qqv_fresh.webm` dan `fresh_answers.json` memuat kedua cuplikan baru dan objek acuan dengan kunci `gta_fresh`, `qqv_fresh`.
- Laporan memeriksa sidik jari audio, konfigurasi istilah dan urutan jendela. Metode `forced` memakai petunjuk tanpa syarat. `guarded` memilih kandidat penuh untuk pembanding. `local` menerapkan koreksi per kata. Hasil lokal dan media tetap di luar Git.
