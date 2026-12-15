# Deteksi risiko kesalahan dan pemanggilan ulang Whisper

15 Desember 2026 • Fokus Streamer Indonesia • Eksperimen lokal

## Keputusan

Pertahankan transkripsi bilingual sebagai jalur standar. Pemeriksaan otomatis tersedia untuk percobaan di Fokus Streamer. Pada 239 detik audio baru, panggilan ulang turun dari 10 menjadi 3 dibandingkan dengan opsi kosakata sebelumnya. Waktu CPU berkurang 37,0% dengan hasil teks identik. Ketiga usulan ditolak. Jalur fokus tanpa pengulangan memberi hasil yang sama dan memakai CPU paling sedikit di antara tiga konfigurasi fokus. Belum ada bukti kenaikan akurasi dari dekode ulang.

## Penggunaan

`FOCUS_SMART_RETRY=1` mengaktifkan pemeriksaan di worker Fokus Streamer. Untuk mengulangi pengaturan yang diuji, isi `backend/.env` seperti berikut, mulai ulang backend, lalu jalankan transkripsi fokus baru.

```dotenv
FOCUS_LONG_CONTEXT=1
FOCUS_GAMING_HINTS=1
FOCUS_SMART_RETRY=1
FOCUS_ADAPTIVE_SHADOW=0
```

Kosongkan `FOCUS_GAMING_TERMS` untuk memakai kamus bawaan. Saat petunjuk kosakata dimatikan, pemeriksaan jeda dan pengulangan tetap berjalan. Menonaktifkan `FOCUS_SMART_RETRY` mengembalikan aturan sebelumnya. Semua opsi tersebut bernilai 0 pada instalasi standar.

`transcript_streamer.json` memuat `transcription_checks` saat pemeriksaan aktif. Lihat `alerts` untuk nomor jendela, waktu mulai di video, alasan, waktu kata dengan keyakinan rendah (`weak`), rentang dugaan ucapan yang terlewat (`gaps`), tindakan (`retry`) dan hasil (`result`). Waktu dalam detik, dikembalikan ke posisi sumber tanpa jeda sintetis. `high_risk` memprioritaskan peninjauan manual. Jumlah jendela per alasan bisa saling tumpang tindih. `attempts` dan `accepted` mencakup percobaan pemeriksa. Penggunaan mode pengamatan dilaporkan terpisah di `adaptive_evaluation`.

## Pembaruan pemeriksaan dialog

[Deteksi halusinasi dan pengulangan](WHISPER_HALLUCINATIONS.md) menambahkan rentang `suspects` pada peringatan. Pengulangan biasa saja tidak lagi membuat jendela berisiko tinggi. Pemeriksa juga dapat meminta VAD saat beberapa kata lemah muncul bersama indikasi hening atau skor pengenalan yang buruk. Hasil uji di bawah mendokumentasikan aturan sebelumnya.

## Keputusan per jendela pada uji awal

1. Transkripsikan audio asli dengan beam 1 dan waktu per kata. Tandai kata dengan probabilitas di bawah 0,5. Prioritas tinggi diberikan untuk tiga kata lemah berurutan, pengulangan ekstrem, rasio kompresi di atas 2,4, ucapan yang mungkin hilang, hasil kosong atau metrik tidak valid. Pengulangan spontan saat bermain tetap mungkin benar.
2. Jalankan Silero VAD hanya jika ada jeda tanpa kata minimal 1,5 detik dalam satu potongan audio asli. Minta bukti ucapan selama minimal satu detik di dalam jeda itu. Gunakan batas hening 200 ms dan tanpa penambahan waktu di sisi ucapan. Pada kontrol pengembangan FLEURS `trial181` yang sudah benar, batas awal dua detik membuat keheningan di akhir tampak sebagai ucapan. Perbaikan tersebut menghapus peringatan palsu itu.
3. Coba beam 3 pada audio asli jika ada bukti ucapan terlewat, atau jika pengulangan atau kompresi tinggi disertai kelompok kata lemah dan skor buruk. Tolak kandidat dengan waktu tidak valid, pengulangan ekstrem, sinyal hening kuat atau kualitas lemah. Jika sebelumnya ada kata, pertahankan kata berkeyakinan tinggi di sekitar waktu aslinya, jumlah token minimal sama dan skor kualitas harus naik minimal 0,05. Setiap jeda yang terdeteksi perlu kata berprobabilitas minimal 0,7 di dalamnya. Jika hasil pertama kosong, titik tengah setiap kata baru harus berada dalam ucapan yang dideteksi.
4. Jalur kosakata memakai [aturan sebelumnya](GAMING_CONTEXT.md) disertai pemeriksaan kemiripan minimal 0,8 dengan istilah minimal empat karakter. Kandidat harus berasal dari kata lemah atau kode campuran huruf dan angka yang meragukan. Hanya koreksi per kata yang lolos pemeriksaan lokal yang diterapkan.
5. Maksimal satu percobaan tambahan per jendela. Anggaran proyek satu percobaan per 60 detik rentang suara yang dibulatkan ke atas, maksimal tiga, dibagi dengan dekode pengamatan ekstraksi. Jendela diproses berurutan, sehingga kasus di awal dapat menghabiskan anggaran. Kegagalan opsional mempertahankan hasil pertama.

## Uji pada tiga video baru

Riwayat Git dan daftar sumber pengembangan yang tersedia tidak memuat ketiga ID atau nama kanal ini. Tidak ada teks acuan yang dibaca saat dekode. Perubahan ambang jeda dipilih menggunakan kontrol lama. Video GTA diproses ulang setelah perubahan itu dan hasil awal dikeluarkan dari tabel. Video GTA sudah dilihat pada iterasi pertama. Dua video lainnya menjadi pembanding terpisah dengan takarir otomatis.

| Sumber | Rentang | Acuan |
|---|---|---|
| [DEMIGOZDZ, GTA 6 bersama Gibran](https://youtu.be/A3IZFzotUs8) | 00:00–01:59 | 250 kata dialog dari pengguna, urutan baris hingga sebelum 01:59 |
| [Jess No Limit, Mobile Legends](https://youtu.be/QQFBGNm7fXU) | 00:00–01:00 | 173 kata takarir otomatis Indonesia |
| [Frost Diamond, Minecraft](https://youtu.be/_xtDNPfTOjE) | 00:00–01:00 | 169 kata takarir otomatis Indonesia |

Alamat tujuan tautan GTA cocok dengan percakapan yang diberikan. ID yang terlihat di teks tautan mengarah ke video berbahasa Inggris yang berbeda. Pengujian menggunakan trek Indonesia asli. Waktu acuan GTA bersifat perkiraan. Acuan mencakup beberapa orang tanpa label pembicara. Pada dua kanal lain selisih terhadap takarir otomatis dapat berasal dari kedua sistem. Ketiganya tidak mengukur akurasi isolasi satu pembicara.

### Akurasi dan biaya

Ketiga jalur fokus menghasilkan teks yang identik pada seluruh 11 jendela. Kolom biaya ditulis dalam format panggilan Whisper / detik CPU. Jalur lama memakai kosakata opsional dengan aturan sebelumnya. Jalur baru memakai kamus yang sama dengan pemeriksaan risiko.

| Video | Selisih kata Fokus | Fokus sekali | Fokus lama | Fokus baru | Bilingual aplikasi | Selisih kata bilingual |
|---|---:|---:|---:|---:|---:|---:|
| GTA 6 | 131/250 (52,40%) | 5 / 224,45 | 9 / 426,36 | 7 / 290,45 | 28 / 629,63 | 128/250 (51,20%) |
| Jess No Limit | 38/173 (21,97%) | 3 / 85,92 | 6 / 174,66 | 4 / 117,80 | 10 / 238,72 | 35/173 (20,23%) |
| Frost Diamond | 98/169 (57,99%) | 3 / 93,92 | 6 / 195,81 | 3 / 94,03 | 12 / 250,92 | 107/169 (63,31%) |
| Total panggilan dan CPU | | 11 / 404,30 | 21 / 796,83 | 14 / 502,28 | 50 / 1.119,27 | |

Dibandingkan dengan satu dekode fokus, pemeriksaan dan tiga percobaan tambahan memakai 24,2% CPU lebih banyak. Pada GTA 6 ada 74 substitusi, 25 penghapusan dan 32 sisipan. Alur bilingual pada audio yang sama menghasilkan 86 substitusi, 35 penghapusan dan 7 sisipan. Fokus mengurangi penghapusan, tetapi menambah sisipan sehingga WER naik 1,2 poin persentase. Hasil GTA dan perbedaan terhadap takarir otomatis tidak digabungkan menjadi satu WER.

### Kemampuan deteksi

Satu jendela dinilai bermasalah bila selisih kata terhadap acuan mencapai 30% atau lebih. Ambang ini hanya untuk evaluasi. Pemeriksa tidak menerima teks acuan. Semua 11 jendela memiliki setidaknya satu kata dengan probabilitas rendah. Menandai semuanya sebagai prioritas tinggi akan menangkap dua jendela yang terlewat sekaligus menambah tiga peringatan palsu.

| Video | Jendela | Mencapai ambang | Terdeteksi | Terlewat | Peringatan palsu |
|---|---:|---:|---:|---:|---:|
| GTA 6 | 5 | 4 | 4 | 0 | 0 |
| Jess No Limit | 3 | 1 | 0 | 1 | 0 |
| Frost Diamond | 3 | 3 | 2 | 1 | 0 |

Pada GTA 6, bagian 00:00–00:25 paling bermasalah dengan 44 kesalahan pada 43 kata acuan. Sisipan bisa membuat WER melampaui 100%. Pengulangan dan kompresi tinggi memicu peringatan, tetapi syarat mencoba beam 3 tidak terpenuhi. Dua percobaan untuk dugaan ucapan terlewat di sekitar detik 30,41–31,84 dan 107,68–109,28 gagal melewati pemeriksaan penerimaan.

Pada pembanding takarir otomatis, bagian 00:48,79–01:00 Jess dan 00:00–00:25 Frost terlewat. Hanya dua dari empat jendela dengan selisih tinggi terdeteksi. Usulan kosakata pada awal video Jess tidak menambah kecocokan istilah. Sampelnya terlalu kecil untuk menyimpulkan tingkat kesalahan lintas streamer. Pengujian berikutnya perlu ucapan target bertanda waktu yang sudah diperiksa manusia, termasuk contoh pengulangan alami serta bagian yang tersisipi kata.

## Metode

Faster-Whisper small INT8 di CPU dengan dua thread dan satu worker. Satu pengukuran per konfigurasi akhir. Pemuatan model dan pembacaan media tidak dihitung. Jalur fokus menerima satu rentang kontinu agar semua dialog dapat dibandingkan. Ini mengisolasi dekoder dari Pyannote dan tidak mencakup biaya diarization. Ketiga jalur fokus memakai batas jendela yang sama, maksimal 25 detik, dengan pemotongan pada jeda bila memungkinkan. Hasil dekode identik dalam satu jendela digunakan bersama dan waktunya dibebankan ke setiap jalur yang memerlukannya. Biaya fokus mencakup CPU dekode dan biaya pemeriksa baru jika aktif. Alur bilingual memanggil `_transcribe_audio` langsung, termasuk VAD, pemilihan kandidat Indonesia dan Inggris, serta penggabungan. Skrip memeriksa kesamaan sidik jari sampel sebelum membandingkan keduanya.

WER memakai jumlah substitusi, penghapusan dan sisipan dibagi jumlah kata acuan. Acuan dibersihkan dari penanda suara dalam kurung siku. Ejaan percakapan dan pengulangan tetap dipertahankan. Takarir JSON3 dipotong menurut waktu mulai setiap kata. Teks akhir dinilai sesudah pemetaan waktu. Kesalahan per jendela diperkirakan dari satu penyelarasan seluruh dialog. Penghapusan dibebankan ke jendela kata sebelumnya atau jendela pertama di awal. Batas itu dapat bergeser jika ada kata hilang. Jendela tanpa kata acuan tidak mendapat label.

## Reproduksi

Simpan cuplikan lokal yang diizinkan dan acuan di `backend/storage/experiments/adaptive_validation`. Gunakan media dari detik nol dan nama berkas seperti pada contoh. Berkas `gibran_reference.txt` berupa teks dialog tanpa judul atau kode waktu. Hasil lokal dan media dikecualikan dari Git. Jalankan dari `backend` dengan model yang tersedia di cache lokal.

```powershell
$app = ".\.venv312\Scripts\python.exe"
$exp = "storage/experiments"
$data = "$exp/adaptive_validation"
$cases = @(
    @("gibran", "A3IZFzotUs8.m4a", 119, "gibran_reference.txt"),
    @("jess", "QQFBGNm7fXU.webm", 60, "QQFBGNm7fXU.id.json3"),
    @("frost", "_xtDNPfTOjE.webm", 60, "_xtDNPfTOjE.id.json3")
)
foreach ($item in $cases) {
    $name, $media, $seconds, $reference = $item
    $focus = "$data/${name}_smart.json"
    $appRun = "$data/${name}_bilingual.json"
    & $app "$exp/benchmark_smart_retry.py" "$data/$media" $seconds $focus
    & $app "$exp/benchmark_smart_retry.py" "$data/$media" $seconds $appRun --bilingual
    & $app "$exp/report_smart_retry.py" $focus "$data/$reference" --bilingual $appRun
}
& $app -m unittest discover -s tests -q
& $app -m unittest discover -s storage/experiments -p test_smart_retry.py -q
```
