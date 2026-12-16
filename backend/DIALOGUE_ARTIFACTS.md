# Audit pengulangan dan uji dua potongan audio

16 Desember 2026 • Fokus Streamer Indonesia • [Validasi sebelumnya](NATURAL_DIALOGUE.md)

**Keputusan.** Pertahankan pemeriksaan ini sebagai eksperimen offline. Audit membantu menemukan bagian yang perlu didengarkan. Pemotongan memperbaiki beberapa kata, tetapi masih menghasilkan pengulangan keliru dan memerlukan CPU lebih banyak pada keempat cuplikan. Tidak ada perubahan pada API, worker, kebijakan retry, atau teks pengguna.

## Bagian yang perlu didengarkan

Audit membaca kata yang tampil pada dekode pertama dan membandingkan waktunya dengan `local.decision.suspects`. Waktu dalam laporan JSON relatif terhadap awal cuplikan audio asli, termasuk saat beberapa bagian dikemas. Tabel memakai waktu relatif untuk DataHive dan waktu video untuk GTA dan Windia.

| Kondisi | Temuan | Penafsiran |
|---|---|---|
| GTA utuh 0–25 dtk | 39 kata sama, 11,46–24,98, tujuh batas suara lain | Dua peringatan lama sudah berada di dalam rentang ini. Sebagian seruan awal memang terdengar. Jangan hapus seluruh rangkaian. |
| GTA 25–32 dtk | Satu token 891 karakter, periode dua, 28,00–30,48 | Tawa terdengar. Panjang tulisan berlebihan meski hanya satu kata yang dinilai oleh WER. |
| GTA fokus 0–25 dtk | Enam kata sama, 18,407–20,095 | Melintasi satu sambungan potongan, tanpa batas pembicara lain di antara titik tengah kata. |
| Windia 0–25 dtk | 11 kata, 7,00–13,84, lima batas suara lain | Frasa berubah sedikit setiap kali diulang. |
| DataHive 6 | 11 kata, 4,74–12,74, tiga batas kanal lain | Pada dua kanal terdengar tawa dan dialog yang berganti. Frasa berulang dari Whisper tidak sesuai dengan audio. Peringatan hanya mencakup sebagian kesalahan. |
| DataHive 3 | Kosong dalam tiga putaran | Terdengar ucapan. Pemeriksa lama menandai `empty` dan `speech_gap`. Tidak bisa menilai pengulangan. |
| DataHive 4, 9 dan 10 | Tidak ada tanda baru | Pengulangan pendek pada percakapan tetap utuh. Kesalahan angka, bahasa dan kata hilang masih mungkin terjadi. |

Tiga temuan GTA akhir, GTA fokus dan Windia berasal dari kasus yang sudah diketahui. Pada empat cuplikan DataHive tambahan, aturan ditetapkan sebelum membaca kata hasil ASR. Peninjauan kanal DataHive 6 dilakukan setelah melihat lokasi peringatan. Sampel ini belum memberikan estimasi presisi atau sensitivitas independen.

### Cara membaca audit

- `long_token` menandai token minimal 64 karakter setelah normalisasi proyek. `period` menunjukkan unit terpendek 1–8 karakter yang berulang hingga akhir, termasuk salinan terakhir yang tidak lengkap. Nilai kosong berarti tidak ada pola pendek yang persis cocok.
- `boundary_repeat` menggunakan [ambang pengulangan lama](WHISPER_HALLUCINATIONS.md#aturan) pada kata yang tampil. Rangkaian harus melewati batas awal atau akhir suara lain atau awal potongan berikutnya. Jeda sumber lebih dari 650 ms memutus pencarian. Sambungan pendek hanya menjadi petunjuk untuk mendengarkan ulang.
- `compressed_phrase` memerlukan tanda kompresi lama, minimal dua batas suara lain dan tidak boleh melewati sambungan potongan. Dalam sepuluh kata berurutan harus ada dua atau tiga token berbeda, dua di antaranya masing-masing muncul minimal tiga kali, serta satu pasangan berurutan dengan dua token berbeda yang muncul minimal tiga kali. Gabungkan jendela yang beririsan. Lewati bagian yang seluruhnya sudah tercakup pengulangan persis.
- `overlaps_previous` berarti ada irisan dengan dugaan lama. `stable_audit` hanya membandingkan hasil pemeriksaan antarputaran. JSON audit tidak menyertakan teks.

Semua sembilan kondisi menghasilkan audit yang sama dalam tiga putaran. Median **22,03 ms CPU** per audit lengkap 27 hasil tersimpan, lima kelompok masing-masing 100 pengulangan setelah pemanasan. Pengukuran hanya mencakup fungsi `audit`, tanpa pembacaan JSON, VAD atau Whisper.

## Apakah dua potongan membantu?

Uji berpasangan menggunakan audio mono 25 detik yang sama, tanpa pengemasan. Skrip memeriksa SHA-256 terhadap hasil awal dan acuan. Fungsi `quiet_cut` mencari jeda berenergi rendah pada 10,5–14,5 detik, dengan batas cadangan 14,5 detik. Whisper mendekode kedua sisi terpisah tanpa membuang atau menggandakan sampel. Waktu kata dipetakan kembali sebelum penilaian.

| Cuplikan | Potong (dtk) | Kesalahan solo / kata, utuh → dua | Kecocokan frasa / kata, utuh → dua | Median CPU (dtk), utuh → dua |
|---|---:|---:|---:|---:|
| DataHive 3 | 14,50 | 9/9 → 9/9 | 0/4 → 1/4 | 17,41 → 38,61 |
| DataHive 6 | 12,83 | — | 0/11 → 4/11 | 40,47 → 64,86 |
| Windia | 12,11 | 5/5 → 3/5 | 0/8 → 1/8 | 28,66 → 34,31 |
| DataHive 10 | 14,50 | 10/13 → 10/13 | 0/2 → 0/2 | 34,00 → 35,66 |

Pada DataHive 3 muncul 15 kata tetapi semua sembilan kata acuan solo tetap hilang. Pada DataHive 6 bagian pertama masih berulang dan 39 dari 53 kata yang tampil di luar acuan. Pada DataHive 10 jumlah kesalahan solo tetap sama meski penghapusan naik dari empat menjadi delapan. Kemunculan lebih banyak kata atau skor agregat yang sama bisa menyembunyikan kegagalan.

Acuan Windia dan DataHive 10 memakai [interval sebelumnya](NATURAL_DIALOGUE.md#acuan-per-pembicara). Acuan parsial DataHive 3 dan 6 dibuat lewat peninjauan audio setelah hasil awal diketahui dan sebelum melihat hasil pemotongan. Jenis `solo` menghitung kesalahan kata. Untuk frasa parsial atau bertumpuk gunakan `mixed` untuk menghitung kecocokan berurutan saja. Ukuran ini mengabaikan sisipan. Angka dan ejaan lisan tidak disetarakan. Batas waktu dan ejaan bahasa daerah bersifat perkiraan.

Faster-Whisper small INT8, dua thread CPU, bahasa Indonesia, beam 1, suhu 0. Tiga putaran per kondisi menghasilkan skor yang sama. Biaya utuh memakai waktu dekode pertama tersimpan. Biaya dua potongan mencakup pencarian batas, dua dekode baru dan pemetaan kata. Model dimuat di luar pengukuran. Apabila dijalankan sesudah hasil awal, biaya kedua metode harus dijumlahkan. Pengujian berlangsung pada waktu berbeda dengan beban mesin bervariasi. Satu putaran DataHive 10 mencatat 377,77 detik waktu nyata dengan 35,66 detik CPU. Angka waktu nyata kurang cocok untuk menaksir latensi.

## Reproduksi lokal

Gunakan berkas yang berhak diproses. Ikuti [penyiapan data dialog](NATURAL_DIALOGUE.md#reproduksi-lokal) untuk lima kondisi lama. Untuk [DataHive Indonesian Conversations Sample](https://huggingface.co/datasets/datahiveai/indonesian-conversations-sample) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)), gunakan `preview/id_000003.mp3`, 4, 6, 9, dan 10 dengan pola nama yang sama. Rentang sumber berturut-turut 15–40, 375–400, 25–50, 15–40 dan 15–40 detik. Resample stereo 16 kHz float32 dengan PyAV. Jalankan `focus_diagnostics.speech_regions` pada setiap kanal sejak awal rekaman sebelum memotong interval, lalu kurangi waktu awal cuplikan dan bulatkan ke milidetik. Urutkan gabungan interval kedua kanal. Simpan rata-rata kanal cuplikan sebagai NPY mono. Nomor kanal tidak menetapkan identitas streamer.

Buat acuan JSON lokal sesuai format sebelumnya. Gunakan waktu relatif berikut untuk peninjauan ulang DataHive 3 dan 6. Pada 3, kanal 0 mencakup frasa 4,40–7,30 dan solo 16,80–19,70, kanal 1 solo 21,90–23,60. Pada 6, kanal 1 mencakup frasa 13,60–15,30, 15,35–16,45, 20,50–22,30 dan 22,60–24,50, kanal 0 frasa 18,30–20,00. Audio, teks acuan dan hasil mentah tetap lokal. Anotasi baru dapat menghasilkan skor berbeda.

Jalankan dari `backend/storage/experiments/adaptive_validation` dengan cache model lokal.

```powershell
$asr = '../../../.venv312/Scripts/python.exe'
foreach ($n in 3,4,6,9) {
    & $asr ../benchmark_natural_dialogue.py "natural_id$n.npy" "natural_id${n}_turns.json" "dh${n}_artifact_run.json"
}
& $asr ../audit_dialogue_artifacts.py gta_natural_run.json gta_tail_run.json gta_packed_run.json windia25_run.json dh10_run.json dh3_artifact_run.json dh4_artifact_run.json dh6_artifact_run.json dh9_artifact_run.json
& $asr ../benchmark_split_dialogue.py natural_id3.npy dh3_artifact_run.json dh3_audit.json dh3_split_check.json
& $asr ../benchmark_split_dialogue.py natural_id6.npy dh6_artifact_run.json dh6_audit.json dh6_split_check.json
& $asr ../benchmark_split_dialogue.py windia_ct.npy windia25_run.json windia25_audit.json windia25_split_check.json
& $asr ../benchmark_split_dialogue.py natural_id10.npy dh10_run.json dh10_audit.json dh10_split_check.json
& $asr ../test_dialogue_artifacts.py
```

Langkah berikutnya adalah membandingkan dekode hanya pada rentang ucapan yang hilang dengan pemotongan seluruh jendela. Nilai jumlah penghapusan dan frasa yang sudah benar pada rekaman lain dengan acuan yang dibuat sebelum melihat ASR.
