# AI YouTube Video Clipper

Aplikasi lokal untuk membantu mengubah video milik sendiri atau video yang pengguna berhak proses menjadi klip vertikal pendek. Milestone pertama menyediakan dashboard dan manajemen proyek; pemrosesan video, transkripsi, pemilihan highlight, subtitle, dan render akan ditambahkan bertahap.

## Prasyarat
- Python 3.11 atau lebih baru
- Node.js 20.19+ atau 22.12+
- FFmpeg + FFprobe (wajib untuk validasi file video pada milestone ini)

## Instal FFmpeg di Windows

Jika memakai Windows Package Manager:

```powershell
winget install --id Gyan.FFmpeg
```

Tutup dan buka kembali PowerShell, lalu pastikan kedua perintah ini menampilkan versi:

```powershell
ffmpeg -version
ffprobe -version
```

Jika perintah belum dikenali, tambahkan folder `bin` instalasi FFmpeg ke Windows PATH, lalu restart terminal.

## Menjalankan backend (PowerShell)
```powershell
cd backend
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```
API: http://127.0.0.1:8000  
Dokumentasi API: http://127.0.0.1:8000/docs

## Menjalankan frontend (PowerShell baru)
```powershell
cd frontend
npm install
$env:VITE_API_BASE_URL="http://127.0.0.1:8000"
npm run dev
```
Buka URL yang ditampilkan Vite, biasanya http://localhost:5173.

## Upload video (milestone 2)

Di kartu proyek, pilih **Upload video**. Format yang diterima: MP4, MOV, MKV, WEBM, dan M4V. Batas ukuran 500 MB dan durasi maksimal 10 menit. Backend memeriksa stream dan durasi menggunakan FFprobe sebelum menerima file. File disimpan lokal di `backend/storage/projects/`.

## Transkripsi lokal (milestone 3)

Setelah video berhasil diunggah, klik **Transkripsikan** pada kartu proyek. Aplikasi menggunakan Faster-Whisper model `base` di CPU dengan `int8`, dua CPU thread, bahasa dipatok ke Indonesia (`id`), beam size 3, dan VAD. Pengaturan bahasa tetap bisa diubah melalui `WHISPER_LANGUAGE`; ukuran model bisa diubah melalui `WHISPER_MODEL_SIZE`. Model diunduh satu kali saat pertama digunakan; proses ini membutuhkan koneksi internet untuk mengunduh model, tetapi audio/video tidak dikirim ke layanan AI berbayar. Hasil transkrip tersimpan sebagai JSON bertimestamp di folder proyek dan dapat dibuka melalui **Lihat transkrip**. Klik **Refresh** untuk memperbarui status proses.

Untuk PC RAM 8 GB tanpa GPU, proses dibuat satu per satu. Model `base` masih dapat memakan waktu; jangan jalankan beberapa transkripsi bersamaan. Jika performa atau memori kurang, model bisa diturunkan menjadi `tiny` dengan mengatur `WHISPER_MODEL_SIZE=tiny` di file `.env`. Untuk audio Indonesia, gunakan `WHISPER_LANGUAGE=id`. Setelah mengubah `.env`, restart backend lalu klik **Ulangi transkripsi** pada proyek yang sama.

## Batasan dan keamanan
- URL YouTube hanya disimpan sebagai metadata/referensi proyek.
- Aplikasi tidak mengunduh atau mengakali pembatasan unduhan YouTube.
- Untuk pemrosesan, gunakan file video yang Anda miliki atau yang secara eksplisit Anda berhak gunakan, misalnya file ekspor YouTube Studio untuk konten sendiri.
- Batas durasi sumber yang direncanakan: maksimal 10 menit. Durasi klip target 20–60 detik; jumlah target 3–5 klip hanya jika memang ada momen yang layak.

## Roadmap
1. Fondasi proyek, API, dan database lokal (milestone saat ini).
2. Impor file video berizin dan validasi durasi/format melalui FFprobe.
3. Transkripsi lokal dengan Faster-Whisper CPU.
4. Seleksi highlight dari segmen transkrip menggunakan model lokal.
5. Subtitle, crop vertikal 9:16, preview, dan ekspor FFmpeg.

Inferensi dirancang berjalan berurutan pada CPU agar lebih sesuai untuk perangkat dengan RAM terbatas.
