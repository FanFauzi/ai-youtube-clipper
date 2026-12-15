# Validasi koreksi pada dialog alami

15 Desember 2026 • Fokus Streamer Indonesia • [Pemilih konteks](CROSS_TURN.md)

**Aktivasi bertahap ditunda.** Tidak ada kandidat yang diterima. Pemilih konteks tidak mengubah hasil pada kondisi yang diuji. Peningkatan cakupan kata pada GTA terjadi ketika memilih potongan audio target sebelum dekode pertama. Belum ada bukti peningkatan akurasi atau penghematan CPU oleh pemilih konteks pada halusinasi alami.

## Temuan dari rekaman

- [GTA bersama Gibran](https://youtu.be/A3IZFzotUs8?t=11), 0–25 detik. Beberapa orang memang mengucapkan “loh” berulang. Pada 18,32–20,64 detik, Whisper menghasilkan 180 entri kata “lo”, 171 berdurasi nol. Sepanjang 25 detik ada 39 “lo” yang tampil. Deretan ini berlanjut ketika ucapan sudah berubah. Pertanyaan tentang GTA dan jawaban berikutnya hilang. Detektor menandai pengulangan abnormal. Adanya suara lain di dalam bagian rusak membuat pilot mempertahankan potongan lokal 6,12 detik. Ketiga dekode ulang gagal pemeriksaan kualitas pada kedua metode.
- GTA, 25–32 detik. Pada tawa sekitar 28–30,48 detik, satu kata berisi 891 karakter. Hasil identik di tiga putaran. Ada tanda kompresi dan keyakinan rendah tanpa koreksi. WER tidak menggambarkan panjang artefak ini. Potongan pendek diuji terpisah untuk melengkapi jawaban. Hasil dapat berbeda bila audio sesudahnya disertakan.
- GTA, 0–25 detik dengan pengemasan Fokus Streamer. Pemilihan rentang Pyannote `SPEAKER_01` memakai label terlama, tanpa mengasumsikan bahwa semua ucapannya milik A. Dialog A lebih terbaca, tetapi masih ada pengulangan “hello”. Detektor melewatkannya. Ini uji pengemasan pada sumber yang sama dengan batas Pyannote yang dibekukan.
- [Windia](https://youtu.be/pqPBvT6OF0s), 0–25 detik. Pengulangan frasa yang tidak sesuai dengan dialog melintasi beberapa batas suara. Teks tetap salah karena detektor tidak menemukan bagian aman untuk percobaan ulang. Batas Pyannote dari 35 detik pertama dibatasi ke 25 detik.
- [DataHive Indonesian Conversations](https://huggingface.co/datasets/datahiveai/indonesian-conversations-sample), `preview/id_000010.mp3`, 15–40 detik, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Ini kontrol baru dengan dua kanal dan campuran bahasa Jawa–Indonesia. Acuan ditinjau dari kanal terpisah. VAD per kanal menyediakan batas waktu, kedua kanal dirata-ratakan untuk Whisper. Tidak ada percobaan ulang. Kontrol ini tidak membuktikan keberhasilan pada kasus halusinasi baru. Kedua video YouTube telah dipakai saat pengembangan.

## Acuan per pembicara

Acuan GTA berasal dari teks pengguna dan peninjauan audio. Pengguna mengonfirmasi pergantian sebelum detik ke-23. Penetapan peran dan batas waktu merupakan perkiraan dari pendengaran, tanpa konfirmasi lengkap setiap giliran. A adalah penanya dan B adalah penjawab. Nama label Windia bersifat lokal pada cuplikan. Acuan Windia dan DataHive ditulis lewat peninjauan audio. Beberapa keluaran ASR sudah pernah dilihat sebelum anotasi.

Untuk bagian solo, hitung kesalahan kata per rentang lalu jumlahkan untuk masing-masing pembicara. Gunakan titik tengah waktu setiap kata yang tampil, dengan batas awal inklusif dan batas akhir eksklusif. Untuk bagian bercampur, hitung panjang subsekuens kata acuan yang cocok sesuai urutan. Kata tambahan dan identitas penutur tidak dinilai oleh ukuran ini. Jangan menafsirkan cakupan sebagai WER. Abaikan bagian tanpa acuan, termasuk jumlah pengulangan “loh” yang tidak pasti. Nilai berikut sama untuk dekode awal, lokal dan pilot pada ketiga putaran.

| Rekaman dan peran | Kesalahan / kata solo | Kata cocok / kata bercampur |
|---|---:|---:|
| GTA utuh 0–32, A | 3/20 | 2/15 |
| GTA utuh 0–32, B | 1/8 | 0/2 |
| GTA fokus 0–25, A | 2/20 | 11/15 |
| Windia, suara utama | 4/4 | 0/2 |
| Windia, suara rendah | 1/1 | 0/4 |
| Windia, seruan | — | 0/2 |
| DataHive, kanal 0 | 5/5 | 0/2 |
| DataHive, kanal 1 | 5/8 | — |

“GTA utuh” di sini mencakup kedua jendela audio semua pembicara. Semua interval A berada sebelum detik ke-25. Di luar interval penilaian terdapat 27 dari 74 kata yang tampil pada GTA, 9/46 pada GTA fokus, 14/26 pada Windia, dan 12/27 pada DataHive. Cakupan parsial dan jumlah kata kecil membatasi generalisasi. Pengulangan dan bagian tanpa acuan tidak dibuang dari hasil aplikasi.

## Pengukuran berpasangan

Faster-Whisper small INT8, dua thread CPU. Lima kondisi × tiga putaran. Setiap putaran mendekode audio sebenarnya, tanpa penyisipan kata atau cache hasil Whisper. Kedua metode memakai hasil pertama yang sama dalam satu putaran. Urutan lokal dan pilot dibalik pada putaran kedua. Semua percobaan ulang benar-benar memanggil model. Median total dihitung dari jumlah waktu dekode awal dan pemeriksaan termasuk percobaan ulang pada setiap putaran. Pemuatan model, persiapan audio, diarization, pengemasan dan penilaian berada di luar waktu tersebut. Pengukuran Windia diulang dari awal sesudah kesalahan alokasi memori. Hanya rangkaian lengkap yang dipakai.

| Kondisi | CPU awal, min / median / maks (dtk) | CPU total lokal | CPU total pilot | Waktu nyata pilot |
|---|---:|---:|---:|---:|
| GTA 0–25 | 75,36 / 76,89 / 81,55 | 112,91 | 112,64 | 64,09 |
| GTA 25–32 | 78,45 / 87,83 / 90,59 | 87,86 | 87,83 | 48,17 |
| GTA fokus 0–25 | 24,28 / 26,31 / 26,39 | 26,31 | 26,34 | 14,03 |
| Windia 0–25 | 28,25 / 28,66 / 29,63 | 29,00 | 28,84 | 15,27 |
| DataHive 15–40 | 33,08 / 34,00 / 41,20 | 34,14 | 34,20 | 17,93 |

Pada GTA 0–25, pemeriksaan dan percobaan ulang lokal memakai 34,95–42,09 detik CPU (median 37,55). Pilot memakai 35,63–41,28 (median 37,28). Biaya ini tidak memulihkan ucapan. Perbedaan antarmetode lebih kecil dari variasi pengukuran. Tiga putaran per kondisi tidak mewakili tiga rekaman independen.

## Reproduksi lokal

Jalankan dari `backend/storage/experiments/adaptive_validation`. Semua masukan dan keluaran mentah tetap lokal. Gunakan NPY mono float32 16 kHz dan JSON giliran berbentuk daftar `[awal_detik, akhir_detik, label]` relatif ke awal cuplikan. Untuk GTA pakai Pyannote Community-1 pada 25 detik pertama. Pada potongan tambahan tujuh detik gunakan satu rentang teknis `[[0,7,"unsegmented"]]` tanpa klaim identitas. Untuk DataHive gunakan PyAV untuk resampling stereo 16 kHz dan `focus_diagnostics.speech_regions` per kanal, lalu potong rentang dan audio pada 15–40 detik.

```powershell
$asr = '..\..\..\.venv312\Scripts\python.exe'
& $asr ../benchmark_natural_dialogue.py A3IZFzotUs8.m4a.npy gta_natural_turns.json gta_natural_run.json
& $asr ../benchmark_natural_dialogue.py gta_tail.npy tail_unsegmented.json gta_tail_run.json --seconds 7
& $asr ../benchmark_natural_dialogue.py A3IZFzotUs8.m4a.npy gta_natural_turns.json gta_packed_run.json --packed
& $asr ../benchmark_natural_dialogue.py windia_ct.npy windia25_turns.json windia25_run.json
& $asr ../benchmark_natural_dialogue.py natural_id10.npy natural_id10_turns.json dh10_run.json
& $asr ../report_natural_dialogue.py gta_audit.json gta_scores.json gta_natural_run.json gta_tail_run.json
& $asr ../report_natural_dialogue.py gta_a25_audit.json gta_packed_a_scores.json gta_packed_run.json
& $asr ../report_natural_dialogue.py windia25_audit.json windia25_scores.json windia25_run.json
& $asr ../report_natural_dialogue.py dh10_audit.json dh10_scores.json dh10_run.json
```

Laporan memeriksa daftar SHA-256 audio sesuai urutan jendela, menghitung waktu acuan secara kumulatif dan memberi skor setiap putaran secara terpisah. Acuan harus disusun dari audio secara terpisah dari pemilihan kandidat. Contoh struktur untuk satu jendela dengan data ilustratif berikut.

```json
{
  "sha256": ["sidik-jari-audio-dari-berkas-run"],
  "utterances": [
    {"speaker": "A", "start": 0, "end": 1, "kind": "solo", "text": "halo"},
    {"speaker": "B", "start": 1, "end": 2, "kind": "mixed", "text": "iya"}
  ]
}
```

Langkah berikutnya adalah menguji deteksi pengulangan lintas batas dan kata tunggal yang sangat panjang. Pertahankan pengulangan ekspresif yang benar-benar diucapkan. Gunakan rekaman baru dengan acuan yang diverifikasi terpisah untuk menilai perubahan sebelum pilot.
