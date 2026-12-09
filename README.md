# AI YouTube Video Clipper

Aplikasi lokal untuk membantu mengubah video milik sendiri atau video yang pengguna berhak proses menjadi klip vertikal pendek. Milestone pertama menyediakan dashboard dan manajemen proyek; pemrosesan video, transkripsi, pemilihan highlight, subtitle, dan render akan ditambahkan bertahap.

## Prasyarat
- Python 3.11 atau lebih baru
- Node.js 20.19+ atau 22.12+
- FFmpeg (dibutuhkan pada milestone pemrosesan video)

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
