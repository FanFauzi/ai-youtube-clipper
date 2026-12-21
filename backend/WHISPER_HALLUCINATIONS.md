# Deteksi halusinasi Whisper dalam dialog cepat

15 Desember 2026 • Fokus Streamer Indonesia

## Membaca hasil

Untuk mencoba [koreksi otomatis pada rentang yang dicurigai](LOCAL_REPAIR.md), gunakan opsi terpisah `FOCUS_LOCAL_REPAIR=1`. Opsi tersebut dinonaktifkan secara bawaan.

Aktifkan [pemeriksaan fokus](SMART_RETRY.md#penggunaan) dengan `FOCUS_SMART_RETRY=1`. Buka hasil transkripsi fokus baru, lalu periksa `transcription_checks.alerts[].suspects`. Waktu mulai dan akhir dalam detik mengacu pada video sumber. Peringatan menandai bagian yang perlu didengarkan ulang. Detektor tidak memotong ucapan dan tidak menjalankan Whisper sendiri. Jalur bilingual standar tetap sama.

- `repetition` mencatat adanya pengulangan. Tanda ini saja tidak menaikkan prioritas atau memicu dekode ulang.
- `abnormal_repetition` menandai rangkaian dengan bukti tambahan. `unit_tokens` menunjukkan panjang frasa, `copies` jumlah salinan mentah dan `zero_duration` jumlah kata tanpa durasi. Waktu pada `unstable_tail` hanya mencakup akhir rangkaian. `prefix_words` menghitung kata awal yang dikecualikan.
- `unsupported_speech` menandai tiga kata atau lebih selama minimal 0,8 detik pada audio hampir hening. Pada audio lain diperlukan sedikitnya separuh kata berprobabilitas di bawah 0,5, indikasi hening tinggi atau skor log rendah, serta tidak ada irisan dengan ucapan menurut VAD. Tanpa bukti ucapan terlewat, kasus ini tidak memicu percobaan ulang.
- `high_risk` masih dapat aktif karena alasan lain, misalnya beberapa kata lemah. Teks yang lolos pemeriksaan awal untuk menggantikan hasil melalui beam 3 juga diperiksa terhadap dugaan halusinasi sebelum diterima.

## Aturan

Pisahkan rangkaian di potongan audio, jeda lebih dari 650 milidetik dan batas awal atau akhir giliran pembicara lain dari Pyannote. Satu kata ditempatkan menurut titik tengah waktunya. Pergantian segmen Whisper saja tidak memutus rangkaian. Batas pembicara yang keliru dapat membelah satu pengulangan atau menyatukan dua jawaban berbeda.

Cari semua rangkaian berurutan tanpa tumpang tindih. Ambang awal enam salinan untuk satu kata, empat untuk frasa 2–4 token dan tiga untuk frasa 5–8 token. Prioritaskan peninjauan bila setidaknya satu syarat terpenuhi.

- Minimal 12 salinan satu kata atau enam salinan frasa.
- Frasa panjang minimal lima token dan rasio kompresi jendela di atas 2,4.
- Minimal tiga kata berdurasi nol yang mencakup setidaknya sepertiga kata dalam rangkaian.
- Lebih dari sembilan token per detik disertai setidaknya separuh kata berkeyakinan rendah.
- Setelah sedikitnya tiga kata berwaktu positif, ada dua kata berdurasi nol berturut-turut, keyakinan lemah di sekitarnya, lalu sebuah kata berdurasi minimal 0,6 detik dan minimal tiga kali median durasi awal. Untuk kasus ini saja, tinjau ekor rangkaian satu kata.

## Validasi lokal

Uji 15 jendela, 325 detik audio, Faster-Whisper small INT8, dua thread CPU. Sebelas jendela dari uji sebelumnya didekode ulang. Teksnya identik dengan hasil pertama yang tersimpan. Empat jendela tambahan mencakup dua potongan baru GTA dan dua bagian dialog MrBeast Gaming. Pemeriksa hanya membaca waktu, hasil model dan audio. Teks acuan dipakai untuk peninjauan hasil.

| Rekaman | Temuan tanpa batas pembicara |
|---|---|
| [GTA 6 bersama Gibran](https://youtu.be/A3IZFzotUs8), 00:00–01:59 | 00:11,46–00:24,98 ditandai. Whisper mengeluarkan 223 salinan satu kata, termasuk 184 berdurasi nol. Tersisa 39 pada transkrip. Pengulangan alami di akhir cuplikan tidak ditandai sebagai halusinasi. |
| [GTA 6](https://youtu.be/A3IZFzotUs8?t=120), 02:00–02:25 | Tidak ada dugaan halusinasi pada percakapan dengan jawaban berulang. |
| [GTA 6](https://youtu.be/A3IZFzotUs8?t=330), 05:30–05:55 | Enam kata awal dalam rangkaian dipertahankan di luar peringatan. Hanya 05:43,18–05:46,46 ditandai. Ada 11 kata mentah, dua berdurasi nol, sembilan terlihat dan enam dalam acuan pengguna. |
| [MrBeast Gaming](https://youtu.be/QQV-0OUGxGs?t=25), 00:25–01:01, [Jess No Limit](https://youtu.be/QQFBGNm7fXU) dan [Frost Diamond](https://youtu.be/_xtDNPfTOjE) masing-masing 00:00–01:00 | Tidak ada dugaan halusinasi. Kesalahan kosakata dan penghilangan kata masih mungkin terjadi. |

### Pengaruh giliran pembicara

Uji terpisah menggunakan Pyannote Community-1 pada tiga bagian GTA dan cuplikan MrBeast Gaming. Untuk mengisolasi pengaruh batas pembicara, uji ini mempertahankan audio dan hasil Whisper yang sama, lalu memakai pembicara dengan durasi terpanjang sebagai target. Pada aplikasi, pengguna menentukan contoh suara dan worker mengemas rentang target sebelum dekode. Uji ini belum mengukur pemisahan satu pembicara dari awal sampai akhir.

| Cuplikan | Label pembicara | Waktu dugaan pengulangan abnormal pada video |
|---|---:|---|
| GTA 00:00–01:59 | 3 | 00:13,14–00:17,26, 00:18,32–00:19,32 dan 00:19,32–00:19,76 |
| GTA 02:00–02:25 | 2 | Tidak ada |
| GTA 05:30–05:55 | 2 | 05:43,18–05:46,46 |
| MrBeast Gaming 00:25–01:01 | 2 | Tidak ada |

Batas giliran membagi rangkaian panjang GTA menjadi beberapa bagian. Tiga bagian memenuhi ambang secara mandiri. Bagian lebih pendek di sekitarnya ikut luput dari peringatan. Pyannote mengeluarkan peringatan statistik untuk sampel pendek saat menghitung simpangan baku. Hasil giliran tetap tersedia dan belum dicocokkan dengan label pembicara manual.

Aturan lama sudah menandai dua jendela GTA yang sama sebagai pengulangan. Perubahan ini mempersempit bagian yang perlu ditinjau dan menjelaskan buktinya. Kedua kasus GTA digunakan untuk mengembangkan aturan, termasuk penentuan ekor yang tidak stabil. Tidak ada pengukuran presisi atau sensitivitas independen untuk halusinasi. Waktu acuan pengguna bersifat perkiraan dan tidak tersedia anotasi per kata untuk semua pembicara. Hasil ini tidak menunjukkan penurunan WER.

Pada pengukuran ulang dari data kata tersimpan, median tiga putaran setelah pemanasan adalah 1,30 detik CPU untuk seluruh pemeriksaan 15 jendela tanpa petunjuk kosakata. Biaya awal Whisper berjumlah 472,47 detik CPU. Pengukuran pemeriksa mencakup VAD bila diperlukan, tanpa waktu membaca berkas, diarization atau pemanggilan ulang. Tidak ada media atau teks acuan yang disertakan dalam Git.

## Reproduksi

Dari `backend/storage/experiments/adaptive_validation`, siapkan cuplikan lokal berizin dari awal video dengan trek Indonesia dan nama berikut. Untuk `qqv_id.wav`, gunakan aset [uji konteks](GAMING_CONTEXT.md#reproduksi). Perintah pertama menyimpan hasil mentah lokal. Perintah berikutnya memeriksa sidik jari setiap jendela dan menjalankan pemeriksa tanpa mendekode ulang.

```powershell
$app = "..\..\..\.venv312\Scripts\python.exe"
$focus = "..\..\..\.venv-diarization\Scripts\python.exe"
$script = "../benchmark_hallucinations.py"
$cases = @(
    @("A3IZFzotUs8.m4a", 0, 119, "gibran"),
    @("A3IZFzotUs8_long.m4a", 120, 145, "dialog"),
    @("A3IZFzotUs8_long.m4a", 330, 355, "benar"),
    @("qqv_id.wav", 25, 61, "qqv"),
    @("QQFBGNm7fXU.webm", 0, 60, "jess"),
    @("_xtDNPfTOjE.webm", 0, 60, "frost")
)
foreach ($item in $cases) {
    $audio, $start, $end, $key = $item
    $cache = "${key}_words.json"
    & $app $script $audio $start $end $cache --capture
    & $app $script $audio $start $end $cache
}
```

Untuk uji dengan batas Pyannote, gunakan model Community-1 lokal dan sampel mono float32 16 kHz yang sama. Konversi berikut menghindari perbedaan pustaka dekode audio di lingkungan Pyannote.

```powershell
foreach ($item in $cases[0..3]) {
    $audio, $start, $end, $key = $item
    & $app -c "import sys,numpy as np; from faster_whisper.audio import decode_audio; np.save(sys.argv[1]+'.npy',decode_audio(sys.argv[1]))" $audio
    & $focus $script "$audio.npy" $start $end "${key}_words.json" --diarize
}
```
