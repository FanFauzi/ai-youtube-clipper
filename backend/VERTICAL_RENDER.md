# Crop vertikal dan render MP4 lokal

**16 Desember 2026** · Satu highlight tersimpan menghasilkan satu MP4 vertikal berukuran 720 × 1280 pada 30 fps. Video sumber tetap utuh.

## Cara menggunakan

1. Di [Cari highlight](HIGHLIGHTS.md), centang cuplikan dan klik **Simpan pilihan**. Buka **Atur video 9:16 dan render MP4** di bawah cuplikan.
2. Pilih **Vertikal** untuk mengisi layar dengan satu subjek. Pilih **Gaming** untuk menempatkan kamera pada 400 piksel teratas dan gameplay pada 880 piksel sisanya.
3. Geser **Waktu pratinjau** dan klik **Perbarui pratinjau** untuk melihat satu gambar dari posisi tersebut. Waktu ini dihitung sejak awal cuplikan. Periksa beberapa posisi, khususnya saat pembicara atau adegan berganti.
4. Untuk mengunci area tertentu, matikan pelacakan otomatis. Jika pratinjau sesuai dengan pengaturan terakhir, posisi awal manual mengikuti titik fokus pada gambar tersebut. **Posisi horizontal** bergerak dari kiri ke kanan dan **Posisi vertikal** dari atas ke bawah. Naikkan **Perbesaran** bila gambar sudah memenuhi batas sumber pada salah satu sumbu. Perbesaran berlebihan dapat mengurangi ketajaman.
5. Di mode gaming, **Tampilkan seluruh layar game** mempertahankan tepi layar, skor, peta dan elemen permainan lain. Ruang yang kosong diisi latar buram. Matikan untuk memperbesar gameplay hingga panel terisi dan geser **Posisi gameplay** agar bagian penting tetap terlihat. Kedua panel berasal dari video yang sama. Kamera yang sudah menyatu dengan gambar game dapat terlihat di kedua panel.
6. **Tanam subtitle di video** aktif secara bawaan. Pilih [template subtitle](SUBTITLES.md#template-subtitle-dinamis) atau atur font, warna, posisi dan batas baris. Klik **Perbarui pratinjau** pada bagian yang berisi dialog. Teks tertanam bersifat permanen dalam MP4 dan tidak mengikuti sakelar CC pada pratinjau sumber. Matikan opsi ini bila hanya ingin memakai SRT atau WebVTT terpisah.
7. Render bawaan memakai pengaturan x264 `superfast` pada CRF 21. Jika ukuran berkas lebih penting, centang **Utamakan MP4 lebih kecil** untuk memakai `veryfast` pada CRF yang sama. Resolusi, audio dan waktu subtitle tetap sama. Lihat [uji rekaman streamer](STREAMER_E2E.md) untuk hasil pengukurannya.
8. Klik **Antrekan render MP4**. Panel boleh ditutup sambil menunggu hasil. Putar hasil di editor yang masih terbuka atau pilih **Unduh MP4** di **Riwayat dan hasil MP4**. Unduh hasil yang ingin disimpan sebelum mengganti video atau menghapus proyek.

Pengaturan yang dikirim ke [antrean](JOB_QUEUE.md) dan pilihan highlight disimpan di SQLite. Perubahan yang belum dikirim hanya berada di sesi halaman. Pratinjau dan render memeriksa versi video, transkrip, dan status pilihan. Jika sumber berubah, pilih ulang cuplikan.

## Pemrosesan dan batasan

- OpenCV membaca sampel abu-abu satu kali per detik dengan sisi terpanjang 480 piksel. Detektor wajah frontal Haar mengutamakan wajah besar dan dekat posisi sebelumnya. Agar dipakai, wajah harus ditemukan pada sedikitnya dua sampel dan 15% dari keseluruhan sampel. Saat deteksi hilang, posisi terakhir dipertahankan. Filter median, peredaman gerak kecil, dan interpolasi menghaluskan perpindahan antarsampel.
- Pelacakan wajah tidak mengetahui siapa yang sedang berbicara. Wajah kecil, menyamping, tertutup, atau karakter di dalam game dapat mengganggu pemilihan. Dalam mode gaming tanpa deteksi wajah yang cukup, titik awal kamera berada di kiri atas. Sesuaikan manual jika letak kamera berbeda.
- Dalam mode vertikal tanpa wajah yang cukup konsisten, posisi mengikuti pusat area kontras dan gerakan. Ini bisa membantu mengikuti objek yang menonjol. Pada latar ramai atau perpindahan cepat, fokus dapat meleset. Bila tidak ada sinyal yang cukup, crop berada di tengah. Posisi manual tetap sepanjang cuplikan.
- Pelacak melewati frame nonreferensi saat pengambilan sampel. Analisis gerak hanya dijalankan jika deteksi wajah tidak cukup. Mode gaming memberikan sedikit ruang di atas wajah dan memproses latar buram pada 180 × 220 sebelum memperbesarnya. Panel kamera dan tampilan game tetap diproses pada resolusi keluaran masing-masing.
- Backend menyimpan hingga delapan rencana posisi kamera di memori untuk mengurangi pengulangan analisis. Pratinjau dan render menggunakan filter FFmpeg yang sama. FFmpeg memakai waktu relatif klip untuk menanam subtitle. Keluaran H.264 menggunakan format piksel YUV420P dan menyertakan trek audio pertama dalam AAC stereo jika tersedia. Sumber tanpa audio menghasilkan MP4 tanpa audio.
- FFmpeg menulis MP4 antrean langsung ke berkas sementara di folder `exports` masing-masing proyek. Setelah validasi akhir, backend mengganti nama berkas dan menyediakan unduhan. Render dan inferensi model dijalankan bergantian untuk membatasi beban CPU. Batas waktu proses render FFmpeg adalah tujuh menit.

## Persiapan dan pengujian

Dari folder `backend`, aktifkan lingkungan Python backend, kemudian jalankan perintah berikut. Pengguna versi sebelumnya perlu memperbarui dependensi untuk memasang OpenCV headless.

```powershell
python -m pip install -r requirements.txt
ffmpeg -hide_banner -filters | Select-String 'subtitles|crop|boxblur|overlay|vstack'
ffmpeg -hide_banner -encoders | Select-String 'libx264 | aac '
python -m unittest discover -s tests -p test_vertical.py
```

Pengujian lokal mencakup deteksi pada satu foto contoh, pelacakan objek sintetis bergerak pada empat posisi, keluaran tanpa audio, dan verifikasi MP4 bersuara dengan FFprobe. Tes piksel memeriksa posisi target serta kemunculan subtitle sesuai waktu dialog. Pada Chrome selebar 400 piksel, cuplikan sintetis 27 detik berhasil dirender dan diputar dalam tata letak gaming. Hasil ini belum mengukur akurasi pelacakan pada berbagai rekaman streamer nyata.
