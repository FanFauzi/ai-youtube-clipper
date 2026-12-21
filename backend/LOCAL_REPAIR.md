# Koreksi lokal pengulangan Whisper

15 Desember 2026 • Fokus Streamer Indonesia • Eksperimen

Lihat [evaluasi konteks lintas pergantian pembicara](CROSS_TURN.md) untuk opsi pengamatan dan uji terbatas per proyek.

## Aktivasi dan pemeriksaan

Atur `FOCUS_LOCAL_REPAIR=1` di `backend/.env`, mulai ulang backend dan jalankan transkripsi fokus baru. Opsi ini mengaktifkan [detektor pengulangan](WHISPER_HALLUCINATIONS.md) dan koreksi secara otomatis dalam satu proses. Untuk mengisolasi koreksi lokal, biarkan `FOCUS_SMART_RETRY`, `FOCUS_GAMING_HINTS` dan `FOCUS_ADAPTIVE_SHADOW` bernilai 0. Nilai bawaan `FOCUS_LOCAL_REPAIR=0` mempertahankan perilaku sebelumnya. Jalur bilingual standar tidak berubah.

Di `transcript_streamer.json`, periksa `transcription_checks.alerts`. Percobaan lokal ditandai dengan `retry="local"`. `retry_seconds` mencakup konteks audio. Jika `result="local_repair"`, batas aktual pada video ada di `changed_start` dan `changed_end`. `removed_words` mencakup kata mentah berdurasi nol. `inserted_words` menghitung kata pengganti. Alert tetap menjelaskan hasil sebelum koreksi agar pengguna bisa meninjau bagian terkait.

## Perlindungan teks asli

1. Pilih satu rangkaian pengulangan abnormal terpanjang yang memenuhi syarat per jendela. Sorakan berulang dengan waktu teratur dan kompresi normal tidak cukup untuk memicu penggantian. Teks yang dicurigai muncul pada audio hening tetap untuk ditinjau. Sistem tidak menghapusnya secara otomatis.
2. Tentukan indeks kata awal dan akhir secara langsung karena beberapa kata bisa mempunyai waktu yang sama. Potong ke arah dalam pada pergantian pembicara. Lindungi kata yang melintasi batas. Rentang harus berada dalam satu potongan sumber, sepanjang 1,2–14 detik dan beririsan dengan ucapan VAD minimal 0,4 detik.
3. Dekode audio asli sekali lagi dengan konteks hingga 1,4 detik di setiap sisi, maksimal 15 detik seluruhnya. Gunakan beam 3, penalti pengulangan 1,2, larangan pengulangan trigram dan batas token sesuai durasi. Percobaan ini berbagi [anggaran Whisper](SMART_RETRY.md) dan menggantikan percobaan lain di jendela yang sama.
4. Hanya kata yang sepenuhnya berada di dalam rentang sasaran boleh masuk. Jika suku kata awal kandidat masih rusak, pertahankan bagian awal asli dan persempit rentang yang diganti. Tolak kata yang waktunya bertumpuk, pengulangan baru, duplikasi kata di batas, skor rendah atau cakupan kurang dari separuh ucapan terdeteksi. Perlu sedikitnya dua kata dengan probabilitas minimal 0,7 dan rata-rata minimal 0,5.
5. Pertahankan objek kata di luar rentang beserta waktu aslinya. Pemisahan grup takarir di kedua batas dapat mengubah jumlah dan nomor segmen. Jika kandidat ditolak atau dekode opsional gagal, simpan hasil awal.

## Hasil pengembangan

Uji memakai Faster-Whisper small INT8 dengan dua thread CPU. Berkas kata dari [uji detektor](WHISPER_HALLUCINATIONS.md) diputar ulang dengan pemeriksaan sidik jari audio dan kesamaan teks awal. Hanya dekode perbaikan yang dijalankan ulang. Uji dasar mempertahankan seluruh dialog tanpa menyaring atau memisahkan pembicara.

Pada [dialog GTA 6](https://youtu.be/A3IZFzotUs8) 00:00–01:59, acuan pengguna memuat 250 kata dari beberapa pembicara. Waktu acuan bersifat perkiraan. WER menghitung substitusi, penghapusan dan sisipan dibagi jumlah kata acuan.

| Hasil | Substitusi | Penghapusan | Sisipan | Total | WER |
|---|---:|---:|---:|---:|---:|
| Fokus awal | 74 | 25 | 32 | 131 | 52,4% |
| Fokus dengan koreksi lokal | 63 | 27 | 15 | 105 | 42,0% |

Whisper mendekode ulang 14,94 detik. Sistem mengganti kata pada 00:14,12–00:24,98 dan memulihkan sebagian dialog. Pengulangan yang terlihat berkurang dari 39 menjadi tujuh. Dua penghapusan tambahan dan sebagian pengulangan masih tersisa. Cuplikan ini dipakai untuk memilih parameter sehingga hasilnya belum membuktikan peningkatan pada rekaman independen.

Pada 15 jendela dengan total 325 detik audio, terdapat dua percobaan dan satu koreksi. Biaya tambahan pemeriksaan dan percobaan lokal sekitar 59,3 detik CPU dalam satu pengukuran, di luar pemuatan model, Whisper awal, pembacaan media dan diarization. Kandidat 6,08 detik pada GTA 05:30–05:55 ditolak karena lemah. Teks GTA 02:00–02:25, [MrBeast Gaming](https://youtu.be/QQV-0OUGxGs) 00:25–01:01, [Jess No Limit](https://youtu.be/QQFBGNm7fXU) dan [Frost Diamond](https://youtu.be/_xtDNPfTOjE) masing-masing pada menit pertama tetap sama.

### Dengan batas pembicara

Pyannote Community-1 dijalankan terpisah pada 25 detik pertama GTA, menghasilkan dua label dan 20 batas untuk pembicara selain yang paling lama berbicara. Pyannote memberi peringatan statistik pada sampel pendek. Batas ini diterapkan pada hasil awal yang sama untuk mengisolasi pengaruh pergantian pembicara. Setelah melindungi kata yang melintasi batas, satu dekode 6,12 detik ditolak karena kualitasnya lemah. Teks tetap sama. Biaya tambahan sekitar 53,3 detik CPU. Pengujian ini belum mencakup pengemasan ulang rentang target oleh aplikasi. **Manfaat pada jalur dengan pergantian pembicara belum terbukti.**

### Gangguan buatan

Pada empat cuplikan kontrol, skrip mengganti kata utuh sekitar detik keempat hingga kesepuluh jendela pertama dengan 24 kata identik dan menaikkan indikator kompresi. Audio tetap asli. Kandidat Jess, Frost dan MrBeast ditolak. Pada GTA 02:00–02:25, perbaikan diterima. Terhadap 57 kata acuan pengguna, hasil awal memiliki 24 kesalahan, sesudah gangguan 43 dan sesudah perbaikan 26. Uji ini hanya memeriksa mekanisme penggantian pada gangguan buatan.

## Reproduksi lokal

Gunakan direktori dan bahan lokal dari [petunjuk pengukuran detektor](WHISPER_HALLUCINATIONS.md#reproduksi). Siapkan teks dialog GTA tanpa kode waktu seperti dalam [pemeriksaan sebelumnya](SMART_RETRY.md#reproduksi). Tambahkan `--inject` hanya untuk simulasi. Hasil dan materi mentah berada di direktori yang diabaikan Git.

```powershell
$app = "..\..\..\.venv312\Scripts\python.exe"
$focus = "..\..\..\.venv-diarization\Scripts\python.exe"
$bench = "../benchmark_local_repair.py"
& $app $bench A3IZFzotUs8.m4a gibran_words.json gibran_local.json --reference gibran_reference.txt
& $app $bench A3IZFzotUs8_long.m4a benar_words.json benar_local.json
& $app $bench A3IZFzotUs8_long.m4a dialog_words.json dialog_injected.json --inject
& $focus -c "import sys,json,numpy as np; sys.path.insert(0,'..'); from benchmark_hallucinations import dialogue_boundaries; audio=np.load('A3IZFzotUs8.m4a.npy'); json.dump(dialogue_boundaries(audio,0,25*16000),open('repair_gta_turns.json','w'))"
& $app -c "import json; json.dump(json.load(open('gibran_words.json'))[:1],open('gibran_first.json','w'))"
& $app $bench A3IZFzotUs8.m4a gibran_first.json turns_local.json --boundaries repair_gta_turns.json
```
