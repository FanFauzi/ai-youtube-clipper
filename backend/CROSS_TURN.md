# Pemilihan konteks untuk koreksi lokal

15 Desember 2026 • Fokus Streamer Indonesia • Eksperimen

Lihat [validasi dialog alami dengan acuan per pembicara dan pengukuran CPU berulang](NATURAL_DIALOGUE.md).

**Koreksi lokal menjadi pilihan utama dalam pilot.** Pemilih baru hanya dapat memperpendek konteks. [Eksperimen sebelumnya](https://github.com/FanFauzi/ai-youtube-clipper/blob/ff8e72eb0db1282c79f485087d12c187b9d230da/backend/CROSS_TURN.md) yang menambah suara dari giliran tetangga menghasilkan lebih banyak kesalahan. Kode untuk memperluas jendela itu sudah dilepas. Mode standar tetap `off` dan transkripsi bilingual tetap sama.

## Aturan pemilihan

1. Jalankan [perencanaan koreksi lokal](LOCAL_REPAIR.md). Pertahankan batas kata yang boleh diganti, satu potongan audio dan durasi dekode ulang maksimal 15 detik.
2. Pakai label target Pyannote yang terpilih berdasarkan contoh suara streamer. Cocokkan waktu sumber dengan waktu audio yang dikemas. Harus ada satu rentang target yang mencakup seluruh bagian rusak. Jika label tidak tersedia, cakupannya tidak lengkap atau ada suara lain di dalam bagian rusak, gunakan rencana lokal. Label berlaku dalam satu rekaman dan bisa salah saat suara bertumpuk.
3. Jika konteks lokal sudah berada dalam giliran target tanpa suara lain, biarkan utuh. Jika sisinya melewati batas, periksa kata asli dari tepi bagian rusak ke arah luar. Pertahankan kata utuh di dalam giliran target, tanpa tumpang tindih, dengan probabilitas Whisper minimal 0,80, jeda maksimal 400 ms dan setidaknya satu token di luar pola pengulangan. Berhenti pada kata pertama yang gagal. Nilai ini merupakan pilihan eksperimen.
4. Setiap sisi yang akan dipangkas memerlukan setidaknya satu kata yang lolos. Jika salah satu sisi gagal, pakai rencana lokal semula. Akibatnya suara lain yang sudah ada di dalam konteks lokal masih mungkin terdengar. Pemilih tidak dapat mengambil sampel baru dari luar potongan, contoh suara atau potongan lain.
5. Dekode satu kali sesuai rencana yang terpilih. Tetap terapkan pemeriksaan ucapan, kualitas, duplikasi dan waktu kata. Kandidat gagal mempertahankan transkripsi pertama tanpa dekode ketiga. Kata di luar bagian rusak tidak diganti.

## Pengaturan

- `FOCUS_CROSS_TURN=off` mempertahankan perilaku semula. `FOCUS_LOCAL_REPAIR=1` tetap dapat mengaktifkan koreksi lokal secara terpisah.
- `FOCUS_CROSS_TURN=shadow` mengamati usulan tanpa mengubah teks. Bila lokal sudah cukup, hasilnya `local_preferred` tanpa dekode tambahan. Untuk menjaga anggaran percobaan yang sudah ada, observasi dilewati bila `FOCUS_LOCAL_REPAIR`, `FOCUS_SMART_RETRY`, `FOCUS_GAMING_HINTS` atau `FOCUS_ADAPTIVE_SHADOW` aktif.
- `FOCUS_CROSS_TURN=pilot` hanya berlaku untuk ID proyek yang cocok persis di `FOCUS_CROSS_TURN_PROJECTS`, dipisahkan koma. Daftar kosong berarti tidak ada peserta. **Pilot kini mencakup koreksi lokal walaupun `FOCUS_LOCAL_REPAIR=0`**. Jika koreksi lokal diaktifkan secara global, proyek di luar pilot tetap mendapat koreksi lokal biasa.
- Mulai ulang backend setelah mengubah konfigurasi. Kembalikan mode ke `off` untuk menghentikan pilot pada pekerjaan berikutnya. Berkas yang sudah dihasilkan tetap sama.

Di `transcript_streamer.json`, lihat `transcription_checks.alerts`. `context_reason` menerangkan keputusan. `retry` berisi `local` atau `speaker_context` untuk audio yang dipangkas. Bandingkan `local_seconds` dengan `retry_seconds`. `context_start` memakai waktu sumber. Mode observasi menghitung `suggestions` dan mencatat `would_repair` tanpa menyimpan teks kandidat.

## Hasil evaluasi

Faster-Whisper small INT8, dua thread CPU. WER menghitung substitusi, penghapusan dan sisipan dibagi jumlah kata acuan. Biaya mencakup pemeriksaan dan dekode ulang di luar pemuatan model, diarization dan dekode awal. Waktu CPU diukur sekali untuk setiap metode dan bisa berubah mengikuti beban komputer.

### Uji regresi

- Pada tujuh jendela dialog alami, tidak ada pengulangan yang memenuhi syarat koreksi. Hasil [podcast](https://youtu.be/TNYAYFanlF8) 0–65 detik sama pada kedua metode, 42 kesalahan dari 143 kata acuan pengguna. [Teguh](https://youtu.be/5wZ9xu61PRw) dan [Windia](https://youtu.be/pqPBvT6OF0s) masing-masing 0–35 detik memiliki 18/71 dan 29/32 ketidaksesuaian terhadap takarir otomatis. Pengukuran seluruh dialog ini tidak memastikan akurasi per pembicara.
- Pada podcast dengan pengulangan buatan, label target tidak mencakup seluruh bagian rusak dalam satu giliran. Kedua metode memakai dekode lokal 9,8 detik dan menurunkan kesalahan dari 64 menjadi 42.
- Pada empat simulasi cepat lama, seluruh ujaran tengah ditimpa pengulangan buatan. Pemilih kembali memakai konteks lokal pada keempat kasus. Hasil lokal dan pilot sama, 5/52 kesalahan (WER 9,62%). Versi lama yang memperluas konteks mencatat 33/52 (63,46%). CPU lokal 115,92 detik dan pilot 118,73 detik, empat dekode ulang masing-masing.

### Uji baru di dekat batas

Empat rekaman [FLEURS Indonesia](https://huggingface.co/datasets/google/fleurs) yang berbeda disusun menjadi dua pasang. VAD menyisakan margin 150 ms. Untuk setiap pasangan, dua percobaan terpisah mengganggu sisi kiri lalu sisi kanan batas. Kata utuh terdekat tetap memakai teks, waktu dan probabilitas asli dari Whisper. Sekitar empat detik kata di sebelahnya diganti dengan 24 salinan kata yang sama. Pemilihan rentang tidak membaca acuan atau probabilitas. Identitas dalam simulasi mengikuti asal rekaman, sehingga tidak membuktikan bahwa penuturnya berbeda.

Skor setiap percobaan memakai seluruh dialog pasangan. Dua percobaan pada pasangan yang sama berbagi acuan. Hasil ini tidak setara dengan empat percakapan independen.

| Baris target | Probabilitas kata tepi | Durasi lokal → pilot | Kesalahan lokal → pilot | Kata acuan |
|---|---:|---:|---:|---:|
| 195 | 0,624 | 6,70 → 6,70 dtk | 31 → 31 | 44 |
| 196 | 0,337 | 6,26 → 6,26 dtk | 32 → 32 | 44 |
| 197 | 0,994 | 6,74 → 6,04 dtk | 25 → 2 | 34 |
| 204 | 0,943 | 6,38 → 5,44 dtk | 25 → 1 | 34 |

Kandidat lokal gagal pemeriksaan kualitas pada keempat percobaan. Dua kata acuan lemah pada pasangan pertama membuat pilot tetap menggunakan lokal sehingga pengulangan buatan bertahan. Pada pasangan kedua, kedua kata tepi lolos dan pemangkasan menghasilkan dua koreksi yang diterima. Satu penghapusan kata masih terjadi pada baris 197. Pemeriksaan identitas, teks dan waktu kata berdurasi positif di luar rentang lulus.

Dengan menghitung setiap percobaan, jumlah kesalahan turun dari 113/156 (72,44%) menjadi 66/156 (42,31%). Waktu CPU total 140,86 detik pada lokal dan 135,97 detik pada pilot. Keuntungan akurasi seluruhnya berasal dari satu pasangan. Perbedaan waktu CPU pada dua percobaan yang dipangkas hanya sekitar 0,48 detik secara total, dengan pilot sedikit lebih lambat. Belum ada bukti penghematan CPU yang konsisten.

**Keputusan produksi tetap ditunda.** Sebelum aktivasi diperlukan kasus alami baru yang benar-benar memicu koreksi, teks terverifikasi per pembicara dan pengukuran berulang. Kesalahan yang melintasi beberapa giliran pendek masih dapat lolos dari deteksi.

## Reproduksi

Gunakan folder kerja lokal `backend/storage/experiments/adaptive_validation`. Simpan setiap cuplikan sebagai `KEY_ct.npy` mono float32 16 kHz, dimulai dari sampel nol, dan teks acuan terpisah. Contoh untuk podcast di PowerShell dengan interpreter sesuai lingkungan proyek.

```powershell
$asr = '..\..\..\.venv312\Scripts\python.exe'
$dia = '..\..\..\.venv-diarization\Scripts\python.exe'
& $asr ../benchmark_hallucinations.py podcast_ct.npy 0 65 podcast_words.json --capture
& $dia ../benchmark_hallucinations.py podcast_ct.npy 0 65 podcast_words.json --diarize --save-turns podcast_ct_turns.json
& $asr ../benchmark_cross_turn.py results.json --dialogue podcast podcast_ct_reference.txt
& $asr ../benchmark_cross_turn.py joined.json --joined ct_anchor.json --indices 195 196 197 204
& $asr ../benchmark_cross_turn.py rapid.json --controlled ct_fresh.json --indices 305 312 327 335 --rapid
```

Ulangi perintah audio dengan kunci `teguh` dan `windia`, akhir 35 detik dan acuan takarir `.id.json3`. Skrip memeriksa SHA-256 jendela dan kesamaan teks awal. Pembandingan menggunakan `local_repair=True` untuk kedua jalur dan hanya menambahkan `cross_turn="pilot"` untuk jalur kedua. Setiap dekode ulang dijalankan terpisah. Opsi `--joined` menyimpan hasil awal pasangan di `pair_<i>_<j>_words.json` dan memakainya kembali setelah pemeriksaan audio.

Gunakan FLEURS `id_id` bagian `validation` ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Simpan WAV sebagai `ct_ind_<idx>.wav` bersama manifes JSON berupa daftar objek dengan `idx` untuk indeks baris dan `text` dari `transcription`. Urutan ID kalimat pasangan baru adalah 1573, 1595, 1610, 1585. Untuk jeda pendek gunakan 1528, 1584, 1562, 1622. Rekaman, transkrip dan bobot model tetap lokal.
