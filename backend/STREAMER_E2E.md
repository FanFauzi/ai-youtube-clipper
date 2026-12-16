# Pengujian lokal dengan rekaman streamer

**16 Desember 2026** · Versi awal memakai renderer pada commit `349223f`. Pengujian memakai satu video RDR2 lokal dari rangkaian [evaluasi suara](CONTINUOUS_SPEAKER_SAMPLES.md). Video, audio, transkrip dan hasil ekspor disimpan di perangkat pengujian.

## Alur yang diuji

Sumber berdurasi sekitar 358 detik, H.264, 1280 × 720, 60 fps dan audio AAC. FFmpeg menyalin 60 detik pertama tanpa mengodekan ulang. FastAPI TestClient membuat proyek di SQLite terpisah, mengunggah sampel melalui API dan menjalankan transkripsi bilingual Whisper small CPU INT8 dua thread. Hasilnya 18 segmen. Aplikasi menawarkan satu highlight pada detik 21,392–52,304. Pilihan disimpan dan menghasilkan 12 entri subtitle. Karena hanya ada satu kandidat, tahap pengurutan Qwen tidak diperlukan.

Uji render memakai pilihan tersebut dengan kamera otomatis, layar game penuh, dan subtitle tertanam. FFprobe mengonfirmasi 927 frame H.264 pada 30 fps, 720 × 1280, audio AAC dan durasi MP4 30,912 detik. Jalur video berakhir 12 ms lebih awal dari audio karena pembulatan ke frame. Di Chrome pada lebar 400 piksel, proyek uji dibuka kembali dan pemutar menampilkan subtitle ketika digeser ke waktu dialog. Pratinjau vertikal, tata letak gaming, pilihan MP4 lebih kecil dan pemutaran hasil juga diuji.

## Pengukuran

Tahap persiapan dilakukan sekali. Unggah lokal memerlukan 0,58 detik, transkripsi 283,83 detik dan pemilihan highlight 0,10 detik. Transkripsi menggunakan sekitar 490,08 detik CPU dengan puncak RAM 735,7 MiB. Ini tahap yang paling berat dan masih memakai model yang sama.

Pengujian berikut menggunakan dua proses baru untuk setiap versi, dijalankan bergantian dalam urutan awal, baru, baru, awal. Setiap proses membuka transkrip tersimpan, meminta subtitle, membuat satu pratinjau untuk menghitung posisi kamera, lalu merender. Waktu render mencakup permintaan API, FFmpeg dan penulisan MP4. Tabel menunjukkan rata-rata dua pengukuran.

| Metrik | Versi awal | Bawaan baru |
|---|---:|---:|
| Waktu pratinjau pertama | 19,08 dtk | 16,88 dtk |
| Waktu render | 28,62 dtk | 16,21 dtk |
| Waktu CPU saat render | 93,72 dtk | 60,50 dtk |
| RAM puncak saat render | 337,25 MiB | 311,95 MiB |
| RAM puncak proses FFmpeg saat render | 158,35 MiB | 134,95 MiB |
| Ukuran MP4 | 6,84 MB | 11,32 MB |
| SSIM kecerahan gameplay | 0,97825 | 0,98337 |
| PSNR kecerahan gameplay | 39,68 dB | 41,06 dB |
| Sampel dengan wajah terdeteksi di panel atas | 31/31 | 31/31 |

Waktu render turun 43,4%, waktu CPU turun 35,4% dan RAM puncak render turun 7,5%. Gabungan pratinjau pertama dan render turun 30,6%. Ukuran bertambah 65,5%. Dua hasil dalam masing-masing versi memiliki SHA-256 yang identik. Waktu render awal berturut-turut 28,03 dan 29,21 detik. Versi baru memerlukan 16,32 dan 16,09 detik.

Opsi **Utamakan MP4 lebih kecil** diuji satu kali dengan pengukuran terpisah. Hasilnya 7,00 MB dalam 22,85 detik dengan waktu CPU 82,70 detik, RAM puncak 335,0 MiB, SSIM 0,97832 dan PSNR 39,69 dB. Wajah terdeteksi di 31 dari 31 sampel. Opsi ini menggunakan pengaturan encoder awal dengan perbaikan posisi kamera dan biaya pemrosesan latar yang lebih rendah.

RAM diukur sebagai jumlah RSS proses pengujian API dan proses turunannya yang aktif saat pengambilan sampel sekitar setiap 100 ms. Angka tersebut bisa menghitung sebagian halaman bersama lebih dari sekali atau melewatkan lonjakan singkat. Waktu CPU menjumlahkan waktu pengguna dan sistem semua proses yang teramati sehingga bisa lebih panjang daripada waktu nyata. Browser dan pengujian kualitas terpisah dari pengukuran ini. Hasil pada satu klip belum menggambarkan video lain atau seluruh konsumsi memori komputer.

## Kualitas dan batasan

SSIM dan PSNR membandingkan kecerahan panel gameplay tengah 720 × 400 dengan video sumber yang disesuaikan ke waktu, skala dan posisi piksel yang sama. Nilai lebih tinggi menunjukkan hasil lebih dekat dengan sumber. Panel kamera, latar buram dan area bawah subtitle berada di luar pengukuran ini. Pengukuran hanya cocok untuk mode gaming layar penuh pada sumber 16:9.

Dua percobaan penalaan di luar tabel membantu memilih pengaturan. Memangkas antrean encoder `veryfast` menjadi empat frame pada CRF 20 menurunkan SSIM menjadi 0,97346. Profil `superfast` pada CRF 19 mencapai 0,98653 dengan ukuran 13,98 MB. CRF 21 dipilih untuk mengurangi ukuran sambil tetap meningkatkan SSIM dibandingkan versi awal.

Pelacak memakai satu sampel per detik. Pada rekaman ini kamera ada di kanan bawah. Peninjauan gambar menunjukkan tepi atas kepala terlalu dekat dengan batas panel pada versi awal. Posisi baru memberi ruang tambahan di atas wajah. Penghitungan wajah di hasil render memakai Haar pada panel atas mulai 0,5 detik, lalu setiap satu detik. Hasil ini tidak membuktikan identitas pembicara, ketepatan setiap frame atau kebenaran teks transkripsi. Subtitle asli yang sudah menyatu dengan video tetap tampak.

## Cara mengulang

Gunakan FFmpeg dengan libx264 dan libass, FFprobe, cache lokal Whisper small, dependensi backend serta `httpx` dan `psutil` untuk pengujian. Pengukuran ini memakai FFmpeg 9.0.2, OpenCV headless 4.14 dan psutil 7.2.2. Jalankan dari folder `backend` setelah memilih rekaman lokal yang berhak diproses.

```powershell
$python = './.venv312/Scripts/python.exe'
& $python -m pip install httpx psutil
$video = Read-Host 'Lokasi rekaman MP4 lokal dengan audio'
$lab = 'storage/experiments/adaptive_validation/streamer_trial'
$test = 'storage/experiments/streamer_e2e.py'
& $python $test $lab --prepare $video --seconds 60
& $python $test $lab --run "$lab/fast1"
& $python $test $lab --quality "$lab/fast1"
& $python $test $lab --run "$lab/small1" --compact
& $python $test $lab --quality "$lab/small1"
```

Gunakan folder baru saat persiapan dan nama hasil berbeda pada tiap pengulangan. Pengujian berhenti jika tidak ada kandidat layak. Untuk membandingkan versi lama, jalankan skrip pengujian yang sama di salinan backend pada commit acuan, dengan alamat absolut folder uji yang sama. Versi awal tidak memiliki opsi `--compact`. Jalankan satu pengukuran pada satu waktu. Folder uji berisi data lokal sehingga perlu tetap di luar Git.
