# Koreksi lokal di batas pergantian pembicara

15 Desember 2026 • Fokus Streamer Indonesia • Eksperimen

**Keputusan produksi masih ditunda.** Mode bawaan `off`. Uji alami belum memperlihatkan perbaikan dan penambahan konteks bisa menurunkan akurasi. Jalur bilingual standar tetap sama.

## Kapan mengambil konteks

[Koreksi lokal](LOCAL_REPAIR.md) memilih satu rangkaian pengulangan abnormal dalam satu potongan sumber dan satu interval pembicara. Pemilihan konteks baru memakai batas awal dan akhir suara lain dari Pyannote. Batas itu dapat menandakan tumpang tindih. Label pembicara tidak menjamin identitas penutur kata tertentu.

- Pertahankan batas edit. Periksa kecocokan sampel asli dengan audio yang dikemas dan abaikan contoh suara yang disisipkan di depan rekaman.
- Periksa setiap sisi secara terpisah. Batas suara lain harus paling jauh 1,4 detik dari tepi edit. VAD harus menemukan ucapan dalam 400 ms di sisi dalam tepi tersebut. Lewati perluasan bila konteks lama sudah menjangkau setidaknya 400 ms melewati batas itu.
- Ambil audio asli hingga dua detik setelah melewati batas, dengan total maksimum 15 detik termasuk rentang edit. Bagikan ruang tersisa di kedua sisi. Satu dekode ulang memakai anggaran [SmartRetry](SMART_RETRY.md) yang sama. Kandidat yang gagal tidak memicu dekode ketiga.
- Kembalikan waktu kata ke koordinat audio yang dikemas. Hanya kata utuh dalam rentang yang boleh berubah. Pertahankan seluruh pemeriksaan kualitas, cakupan ucapan dan duplikasi di batas. Periksa kata dan waktu di luar rentang pada uji berpasangan.

## Tahapan dan pembatalan

Pengaturan berikut dibaca saat backend berjalan. Setelah mengubah konfigurasi, mulai ulang backend lalu jalankan transkripsi Fokus Streamer baru.

1. `FOCUS_CROSS_TURN=off` mempertahankan perilaku sebelumnya.
2. `FOCUS_CROSS_TURN=shadow` hanya mencatat evaluasi. Biarkan `FOCUS_LOCAL_REPAIR`, `FOCUS_SMART_RETRY`, `FOCUS_GAMING_HINTS`, dan `FOCUS_ADAPTIVE_SHADOW` bernilai 0. Bila salah satu aktif, worker melewati observasi lintas pembicara untuk menjaga perilaku dan anggaran yang ada. Di `transcript_streamer.json`, periksa `transcription_checks.suggestions`, `alerts[].retry` bernilai `cross_turn`, `context_start`, `retry_seconds` dan hasil `would_repair`. Waktu perubahan dalam mode ini bersifat usulan. Teks usulan tidak disimpan.
3. Setelah validasi memadai, `FOCUS_CROSS_TURN=pilot` dan `FOCUS_CROSS_TURN_PROJECTS` berisi ID proyek yang dipisahkan koma membatasi perubahan lintas pembicara ke ID yang cocok persis. Daftar kosong tidak mengaktifkan proyek mana pun. Jika `FOCUS_LOCAL_REPAIR=1`, koreksi lokal lama tetap berlaku secara global dan digunakan saat perluasan tak diperlukan. Jika bernilai 0, percobaan lintas pembicara saja yang dilakukan untuk fitur ini.
4. Kembalikan mode ke `off` untuk menghentikan percobaan berikutnya. Berkas yang sudah dihasilkan tidak berubah otomatis.

## Evaluasi

Faster-Whisper small INT8, dua thread CPU. WER dihitung dari jumlah substitusi, penghapusan dan sisipan dibagi jumlah kata acuan. Angka biaya memakai waktu CPU proses untuk pemeriksaan dan percobaan ulang, di luar pembacaan media, pemuatan model, diarization dan transkripsi awal. Pengukuran tunggal tidak cukup untuk menyimpulkan kecepatan.

### Dialog alami

Tiga rekaman baru menghasilkan tujuh jendela sepanjang total 135 detik. Pyannote Community-1 memberi peringatan statistik pada sampel pendek. Ambil label dengan total durasi terpanjang sebagai target, pertahankan semua audio dan terapkan batas suara lain pada hasil awal yang sama. Validasi ini mengukur seluruh dialog. Pengemasan audio target diuji terpisah dengan model tiruan.

| Sumber | Label | Acuan | Kesalahan awal, lokal dan lintas pembicara | WER |
|---|---:|---|---:|---:|
| [Raditya Dika dan dr. Tirta](https://youtu.be/TNYAYFanlF8), 0–65 dtk | 2 | Teks pengguna | 42/143 | 29,37% |
| [Teguh Sugianto](https://youtu.be/5wZ9xu61PRw), 0–35 dtk | 1 | Takarir otomatis | 18/71 | 25,35% |
| [Windia Nata](https://youtu.be/pqPBvT6OF0s), 0–35 dtk | 2 | Takarir otomatis | 29/32 | 90,63% |

Tidak ada percobaan ulang pada ketiga cuplikan alami. Dua nilai berbasis takarir otomatis hanya mengukur ketidaksesuaian terhadap takarir. Pada Windia, keluaran berulang melintasi beberapa batas suara, sehingga tidak ada satu rentang aman yang memenuhi syarat. Detektor masih bisa melewatkan kesalahan di sekitar percakapan yang bertumpuk.

### Pengembangan aturan pembatasan

Uji gangguan mengganti kata hasil transkripsi dengan 24 salinan kata yang sama dan menaikkan indikator kompresi. Teks acuan hanya dipakai saat menghitung skor. Ini simulasi kerusakan transkrip. Uji ini tidak mengukur frekuensi halusinasi alami.

- Pada podcast, rentang 7,18–14,18 detik dipilih dari waktu kata dan batas pembicara. Setelah gangguan terdapat 64 kesalahan. Koreksi lokal menghasilkan 42 kesalahan dan perluasan awal 43. Aturan akhir mengenali konteks yang sudah cukup, memakai kembali dekode lokal 9,8 detik dan menghasilkan 42 kesalahan. Jumlah kesalahan yang sama tidak menjamin susunan kata yang sama.
- Pada empat ujaran [Google FLEURS Indonesia](https://huggingface.co/datasets/google/fleurs) dengan jeda asli, perluasan awal menghasilkan 54 kesalahan dari 65 kata. Dua kandidat lemah ditolak sehingga pengulangan buatan tetap muncul. Aturan akhir melewati perluasan pada keempat ujaran dan hasilnya sama dengan lokal, 13 kesalahan. Karena kasus ini dipakai untuk menentukan aturan, hasil tersebut hanya uji regresi.
- Pada [GTA yang dipakai saat pengembangan](https://youtu.be/A3IZFzotUs8) dengan 20 batas pada 25 detik awal, percobaan awal sepanjang 7,797 detik ditolak akibat kata rusak. Dengan aturan akhir, audio lokal 6,12 detik tetap digunakan.

### Ujaran baru dengan jeda pendek

Empat rekaman FLEURS lain diuji setelah aturan di atas ditentukan. Untuk setiap ujaran, sisakan margin 150 ms di luar ucapan VAD, sambungkan tiga detik audio dari tetangga di kedua sisi, lalu rusak seluruh transkripsi tengah. Hanya ujaran tengah yang dinilai. Batas pergantian buatan diketahui. Identitas pembicara berbeda tidak dapat dipastikan. Pengujian ini sengaja berat dan tidak mewakili WER percakapan alami.

| Metode | Percobaan | Diterima | Kesalahan / kata | WER | CPU tambahan |
|---|---:|---:|---:|---:|---:|
| Lokal | 4 | 4 | 5/52 | 9,62% | 85,55 dtk |
| Lokal dengan konteks lintas pembicara | 4 | 3 | 33/52 | 63,46% | 89,98 dtk |

Pada baris 327 kandidat ditolak dengan `no_new_dialogue`, menyisakan 24 kesalahan. Ketiga kandidat lainnya juga menghasilkan lebih banyak kesalahan dibandingkan lokal, termasuk tiga penghapusan pada baris 335. CPU naik 5,2%. **Jangan aktifkan pilot produksi berdasarkan hasil ini.** Uji berikutnya perlu menilai kapan kata asli yang masih dapat dipercaya cukup untuk memvalidasi kandidat di bagian tengah. Sebelum aktivasi, bandingkan lagi dengan lokal pada kasus alami baru yang benar-benar memicu koreksi, dengan acuan per pembicara, waktu kata luar yang tetap dan pengukuran CPU berulang.

## Reproduksi

Gunakan folder kerja lokal `backend/storage/experiments/adaptive_validation`. Simpan setiap cuplikan sebagai `KEY_ct.npy` mono float32 16 kHz, dimulai dari sampel nol, dan teks acuan terpisah. Contoh untuk podcast di PowerShell dengan interpreter sesuai lingkungan proyek.

```powershell
$asr = '..\..\..\.venv312\Scripts\python.exe'
$dia = '..\..\..\.venv-diarization\Scripts\python.exe'
& $asr ../benchmark_hallucinations.py podcast_ct.npy 0 65 podcast_words.json --capture
& $dia ../benchmark_hallucinations.py podcast_ct.npy 0 65 podcast_words.json --diarize --save-turns podcast_ct_turns.json
& $asr ../benchmark_cross_turn.py results.json --dialogue podcast podcast_ct_reference.txt
& $asr ../benchmark_cross_turn.py controls.json --controlled ct_ind.json --indices 270 272 275 284
& $asr ../benchmark_cross_turn.py rapid.json --controlled ct_fresh.json --indices 305 312 327 335 --rapid
```

Ulangi perintah audio dengan kunci `teguh` dan `windia`, akhir 35 detik dan acuan takarir `.id.json3`. Skrip memeriksa SHA-256 jendela dan kesamaan teks awal. Pembandingan menggunakan `local_repair=True` untuk kedua jalur dan hanya menambahkan `cross_turn="pilot"` untuk jalur kedua. Bila tidak ada perluasan, kedua jalur dapat memakai dekode identik. Pemeriksaan ulang regresi berbagi dekode identik melalui `MeasuredModel`. Pengukuran CPU simulasi cepat menjalankan setiap dekode terpisah.

Gunakan FLEURS `id_id` bagian `validation` ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Simpan WAV sebagai `ct_ind_<idx>.wav` bersama manifes JSON berupa daftar objek dengan `idx` untuk indeks baris dan `text` dari `transcription`. Urutan ID kalimat uji jeda asli adalah 1640, 1592, 1631, 1560. Untuk jeda pendek gunakan 1528, 1584, 1562, 1622. Rekaman, transkrip dan bobot model tetap lokal.
