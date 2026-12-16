# Pulihkan dialog

**16 Desember 2026.** Gunakan fitur ini untuk mendengarkan dan memperbaiki satu bagian video. Fitur tersedia setelah unggah, termasuk ketika hasil awal kosong atau percakapan salah dikenali. Teks baru hanya masuk ke transkrip setelah Anda menyimpannya.

## Cara menggunakan

1. Buka **Pulihkan dialog** pada kartu proyek. Aplikasi mencari ucapan tanpa teks menggunakan deteksi aktivitas suara (VAD). Jika tidak muncul dalam daftar, pilih **Masukkan waktu untuk bagian kosong** dan tentukan awal serta akhir dalam detik. Coba satu kalimat pendek dengan sedikit jeda di kedua sisi. Batasnya 25 detik.
2. Untuk salah dengar, pilih teks lama dalam daftar **Bagian video**. Waktu mengikuti segmen yang dipilih agar teks tetangga tetap utuh. Untuk menyisipkan teks baru, pilih waktu yang tidak bertumpuk dengan segmen lain.
3. Pilih **Indonesia informal**, **Campuran Jawa** atau **Campuran Sunda**. Isikan hingga enam kata tambahan seperti nama atau istilah lokal, pisahkan dengan koma. Kosakata hanya menjadi petunjuk. Hindari memasukkan kalimat yang ingin diuji.
4. Klik **Buat pratinjau**. Putar audio, bandingkan dengan teks lama dan sunting draf. Periksa angka, nama dan negasi. Model bisa menambahkan kata yang tidak diucapkan. Bila draf kosong, Anda tetap dapat menulis teks dari audio.
5. Tinjau kata yang dicentang di [Kamus adaptif](ADAPTIVE_VOCABULARY.md). Hapus centang pada kata yang tidak perlu diingat atau pilih **Lewati untuk koreksi ini**.
6. Pilih **Tambahkan dialog** atau **Simpan koreksi**. Buka **Lihat transkrip** untuk melihat hasil. Menutup panel tanpa menyimpan akan membuang draf saat panel dibuka lagi.

Pratinjau memakai audio asli dengan semua pembicara. Pada proyek Fokus Streamer, pastikan suara yang ditulis memang milik streamer. Pemulihan ini berjalan terpisah dari [pemulihan celah otomatis](GAP_RECOVERY.md). Tidak perlu mengaktifkan opsi di `.env` atau memasang Pyannote untuk meninjau satu cuplikan.

## Cara kerja dan penyimpanan

- Jalankan backend dan frontend sesuai [README](../README.md). Pratinjau otomatis memerlukan Faster-Whisper `small` di cache lokal backend. Transkripsi biasa dengan pengaturan bawaan dapat mengisi cache ini. Jika model tidak tersedia, audio tetap bisa ditinjau dan teks bisa diisi sendiri.
- VAD mencari celah minimal 400 ms dan membagi saran yang panjang menjadi bagian maksimal 10 detik. VAD bisa melewatkan tawa, teriakan pendek, atau suara pelan. Jika tidak menemukan ucapan pada potongan terpilih, sistem melewati dekode dan menampilkan audio.
- Whisper memakai CPU INT8, dua thread, beam 3, bahasa Indonesia, contoh gaya percakapan dan kosakata opsional. Mode ini ditujukan untuk campur kode. Belum ada validasi untuk percakapan penuh dalam semua bahasa daerah. Label `id`, `jv` atau `su` pada segmen yang ditinjau mengikuti pilihan pengguna. Label ini tidak mengukur bahasa secara otomatis.
- Saat menyimpan, sistem memeriksa ulang versi proyek, video, transkrip dan pilihan waktu. Jika berubah, muat pratinjau baru. Teks yang disimpan diberi `reviewed=true`. Segmen diurutkan dan ID dihitung ulang. Jika dimulai tanpa transkrip, `partial=true` berarti hanya bagian yang disimpan yang tersedia.
- Dua berkas `transcript_reviewed_1.json` dan `transcript_reviewed_2.json` dipakai bergantian di folder proyek. Hasil ASR awal tetap terpisah. Menjalankan ulang transkripsi penuh atau Fokus Streamer membuat keluaran baru itu aktif. Koreksi sebelumnya tidak otomatis digabung. Mengganti video membersihkan hasil lama.

API memakai awalan `/api/v1/projects/{project_id}/dialogue`. `GET /ranges` memberi daftar celah dan segmen. `POST /preview` menerima `start`, `end`, `profile`, `terms` opsional, serta `segment_id` untuk koreksi. Respons memuat audio WAV mono 16 kHz dalam Base64, teks lama, draf, alasan dan `revision`. Kirim pilihan yang sama beserta `revision` dan `text` ke `POST /save` setelah meninjau hasil.

## Hasil uji lokal

Delapan interval pendek dipilih dari [rekaman sebelumnya](DIALOGUE_ARTIFACTS.md) dan cuplikan tambahan [DataHive Indonesian Conversations](https://huggingface.co/datasets/datahiveai/indonesian-conversations-sample) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Gunakan interval acuan yang sama untuk menilai transkrip awal dan dua draf sebelum suntingan manusia. Bandingkan dekode potongan tanpa dan dengan contoh gaya, tanpa kosakata tambahan. Urutan kedua dekode dibalik bergantian. Masing-masing kondisi diukur sekali.

| Pengukuran | Transkrip awal | Potongan tanpa petunjuk | Potongan dengan gaya |
|---|---:|---:|---:|
| Kesalahan kata pada empat interval solo | 16/19 | 11/19 | 11/19 |
| Substitusi / penghapusan / penyisipan | 5 / 11 / 0 | 9 / 2 / 0 | 9 / 1 / 1 |
| Kata acuan yang cocok berurutan pada empat interval parsial | 0/15 | 7/15 | 7/15 |
| Jumlah kata keluaran pada empat interval parsial | 1 | 21 | 24 |
| Median CPU untuk tujuh dekode yang dijalankan | — | 15,06 dtk | 15,30 dtk |

Pada Windia 6,00–7,40 detik, kedua draf cocok dengan empat kata acuan. Pada DataHive 6 di 12,70–15,80 detik cuplikan tambahan, enam dari tujuh kata acuan cocok tetapi draf berisi sepuluh kata. Pada satu interval Jawa DataHive 10, kesalahan naik dari dua menjadi tiga. Pada satu interval Windia, VAD melewatkan ucapan. Kecocokan parsial mengabaikan sisipan dan tidak setara dengan WER.

Perbaikan paling jelas berasal dari pemilihan rentang pendek. Contoh gaya belum menurunkan jumlah kesalahan keseluruhan dibandingkan potongan yang sama tanpa petunjuk. Transkrip awal dan draf juga berbeda dalam konfigurasi dekode. Sampel kecil, batas acuan dipilih secara manual dan beberapa rekaman sudah dipakai mengembangkan sistem. Waktu CPU tidak mencakup pemuatan model, antarmuka, atau pembacaan video.

## Reproduksi pengujian

Dari `backend`, siapkan data lokal sesuai [audit dialog](DIALOGUE_ARTIFACTS.md) dan [cuplikan tambahan](GAP_RECOVERY.md). Untuk `gap_sparse_4`, `gap_sparse_6` dan `gap_sparse_9`, gunakan jendela 25 detik mulai dari detik 175, 250 dan 200 masing-masing. Gunakan berkas NPY mono float32 16 kHz, JSON hasil awal dengan nama dasar sama dan acuan lokal berakhiran `_ref.json`. Skrip memeriksa SHA-256 dan memakai indeks interval dalam `CASES`. Audio, teks dan acuan tidak disertakan dalam Git.

```powershell
$python = './.venv312/Scripts/python.exe'
& $python storage/experiments/benchmark_dialogue_review.py storage/experiments/adaptive_validation storage/experiments/adaptive_validation/dialogue_scores.jsonl
& $python -m unittest discover -s tests -p test_dialogue_review.py
```

Gunakan nama keluaran baru untuk setiap pengukuran. Tes API memakai FastAPI TestClient dengan basis data terpisah. Jika belum tersedia, instal klien HTTP untuk pengujian dengan `python -m pip install httpx` di environment pengujian.
