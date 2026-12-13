# AI YouTube Video Clipper

Aplikasi lokal untuk membantu mengubah video milik sendiri atau video yang pengguna berhak proses menjadi klip vertikal pendek. Milestone pertama menyediakan dashboard dan manajemen proyek; pemrosesan video, transkripsi, pemilihan highlight, subtitle, dan render ditambahkan bertahap.

## Prasyarat
- Python 3.11 atau lebih baru
- Node.js 20.19+ atau 22.12+
- FFmpeg + FFprobe

## Instal FFmpeg di Windows
```powershell
winget install --id Gyan.FFmpeg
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
Dokumentasi: http://127.0.0.1:8000/docs

## Menjalankan frontend (PowerShell baru)
```powershell
cd frontend
npm install
$env:VITE_API_BASE_URL="http://127.0.0.1:8000"
npm run dev
```
Buka URL Vite, biasanya http://localhost:5173.

## Upload video
Format: MP4, MOV, MKV, WEBM, dan M4V. Batas ukuran 500 MB dan durasi maksimal 10 menit. Backend memeriksa stream dan durasi menggunakan FFprobe. File disimpan lokal di `backend/storage/projects/`.

## Transkripsi lokal
Aplikasi menggunakan Faster-Whisper model `base` di CPU dengan `int8`, dua CPU thread, dan VAD. Karena audio dapat berisi bahasa Indonesia dan Inggris, setiap potongan audio 20 detik ditranskripsikan dua kali: satu kandidat dipaksa ke bahasa Indonesia (`id`) dan satu ke bahasa Inggris (`en`). Kandidat dipilih berdasarkan kualitas segmen (log probability), dengan penalti untuk indikasi pengulangan dan non-speech. Dengan demikian deteksi tidak akan mengeluarkan bahasa lain seperti Malayalam (`ml`).

Setiap segmen menyimpan kode bahasa kandidat yang terpilih. Timestamp dikembalikan ke posisi aslinya di video dan dibatasi pada batas potongan audio. Hasil transkrip tersimpan sebagai JSON bertimestamp. Klik **Refresh** untuk memperbarui status, atau **Ulangi transkripsi** untuk menjalankan ulang.

Perbandingan dua kandidat membuat inferensi lebih berat daripada satu kali transkripsi. Pada PC RAM 8 GB tanpa GPU, proses berjalan satu per satu dengan dua CPU thread. Jika performa atau memori kurang, model bisa diturunkan menjadi `tiny` melalui `WHISPER_MODEL_SIZE=tiny` di file `.env`. Setelah mengubah pengaturan, restart backend. Pemilihan kandidat per potongan tetap tidak menjamin pergantian bahasa di tengah potongan dikenali sempurna.

Model diunduh satu kali saat pertama digunakan; audio/video diproses secara lokal dan tidak dikirim ke layanan AI berbayar.

## Eksperimen transkripsi streamer
[Petunjuk evaluasi WER dan hasil pengukuran](backend/DIARIZATION_WER.md) membandingkan Faster-Whisper dengan dan tanpa seleksi speaker Pyannote. Eksperimen menggunakan environment terpisah dan tidak mengubah perilaku API.

## Batasan dan keamanan
- URL YouTube hanya disimpan sebagai metadata/referensi proyek; aplikasi tidak mengunduh atau mengakali pembatasan unduhan YouTube.
- Gunakan file video yang Anda miliki atau yang secara eksplisit Anda berhak proses.
- Durasi sumber maksimal 10 menit. Durasi klip target 20–60 detik; jumlah 3–5 klip hanya jika memang ada momen yang layak.

## Roadmap
1. Fondasi proyek, API, dan database lokal.
2. Impor file video berizin dan validasi FFprobe.
3. Transkripsi lokal dengan Faster-Whisper CPU.
4. Seleksi highlight dari transkrip menggunakan model lokal.
5. Subtitle, crop vertikal 9:16, preview, dan ekspor FFmpeg.

Inferensi berjalan berurutan pada CPU agar sesuai untuk perangkat dengan RAM terbatas.
