# Seleksi highlight lokal

**16 Desember 2026** · Tahap 4 dari [roadmap](../README.md#roadmap)

## Alur penggunaan

1. Unggah video berizin dan selesaikan transkripsi. Periksa dahulu [dialog yang terlewat](DIALOGUE_REVIEW.md). Aplikasi memakai transkrip aktif, termasuk segmen yang telah dikoreksi. Bila transkrip masih sebagian, aplikasi hanya menilai bagian yang tersedia.
2. Buka **Cari highlight** di kartu proyek. Daftar memuat waktu, durasi, petunjuk alasan, teks asli dan penanda jika ada koreksi pengguna. Video kurang dari 20 detik atau dialog yang terlalu jarang bisa menghasilkan daftar kosong.
3. Jika tersedia beberapa cuplikan, **Urutkan dengan AI lokal** meminta pendapat kedua dari Qwen. Langkah ini opsional. Anda bisa langsung meninjau dan memilih hasil awal.
4. Tekan **Pratinjau** untuk memutar rentang terkait pada video asli. Pemutar berhenti di sekitar batas akhir sesuai pembaruan waktu browser. Jika format video tidak didukung browser, gunakan MP4 dengan H.264 dan AAC. Pemutar ini memakai video sumber tanpa pemotongan permanen.
5. Centang cuplikan yang menarik dan klik **Simpan pilihan** sebelum menutup panel. Untuk mengosongkannya, lepaskan semua centang lalu simpan lagi.

Tabel SQLite `highlight_selections` menyimpan ID proyek, versi sumber dan ID rentang yang dipilih. Buka ulang panel untuk melihat centang tersimpan. Pengurutan Qwen hanya berlaku selama panel terbuka. Perubahan video atau isi transkrip membuat pilihan lama tidak berlaku lagi. Perubahan pengaturan kamus saja tidak memengaruhi pilihan. Setelah menyimpan, [subtitle otomatis](SUBTITLES.md) tersedia di pratinjau dan dapat diunduh untuk setiap cuplikan.

Untuk memeriksa keutuhan cerita dan mencari momen dengan reaksi kuat, pilih **Analisis alur, audio dan video**. Analisis berjalan melalui antrean, mempertahankan pilihan tersimpan dan tidak memulai render. Klik waktu di [alur cerita](STORY.md) atau rincian skor untuk mendengar konteksnya. [Panduan multimodal](MULTIMODAL.md) menjelaskan pemasangan model dan ambang deteksi.

## Cara memilih cuplikan

- Pemilih ringan berjalan saat panel dibuka. Ia menggabungkan segmen yang bertumpuk agar batas cuplikan tidak membelah salah satu baris. Rentang dimulai dan berakhir pada batas segmen transkrip. Durasi harus 20–60 detik dan jeda antarkelompok maksimal 4,5 detik.
- Pada seleksi dari dialog, setidaknya separuh durasi harus tercakup segmen. Diperlukan minimal 18 kata, 12 kata berbeda dan rasio kata berbeda minimal 25%. Analisis multimodal dapat melonggarkan syarat ini untuk reaksi kuat.
- Pertanyaan, perubahan cerita, reaksi, penutup kalimat, jeda di tepi dan keberadaan koreksi memberi bobot tambahan. Tanpa penanda percakapan, uraian harus memiliki akhir kalimat dan sedikitnya 22 kata berbeda. Kata kunci bisa salah menafsirkan konteks. Selalu periksa sendiri keutuhan cerita.
- Urutan awal mengutamakan cuplikan sekitar 35 detik. Kandidat yang bertumpuk dengan pilihan sebelumnya atau memiliki setidaknya 75% kemiripan rangkaian tiga kata terhadap himpunan yang lebih kecil disisihkan. Seleksi manual standar mencari hingga lima kandidat. [Klip otomatis](AUTO_CLIPS.md) dapat meminta hingga sepuluh.

## Pengurutan opsional

Jalankan Ollama di perangkat yang sama dengan backend dan siapkan model `qwen2.5:1.5b` jika ingin memakai fitur ini. Aplikasi tidak mengunduh model. Saat Anda meminta pengurutan, backend mengirim nomor dan hingga 480 karakter awal tiap cuplikan ke `http://127.0.0.1:11434/api/generate`. Proksi dan pengalihan dinonaktifkan. Video, URL sumber, kamus dan metadata proyek tidak dikirim.

Model memakai CPU dua thread dengan suhu 0, konteks 2.048 token dan keluaran maksimal 48 token. Inferensi memakai kunci pemrosesan yang sama dengan Whisper untuk membatasi pemakaian memori. Aplikasi hanya menerima urutan yang berisi semua nomor tepat satu kali. Jika Ollama tidak tersedia, waktu tunggu habis atau jawabannya tidak valid, aplikasi mempertahankan daftar awal. Model tidak dapat mengubah waktu maupun teks.

## Hasil uji awal

Pada tiga transkrip eksperimen dari satu rekaman game yang sama, dua versi menghasilkan rentang 0,240–29,983 detik. Versi ketiga memiliki jeda lebih dari lima detik dan tidak menghasilkan kandidat. Waktu pemilihan sekitar 0,6–2,4 milidetik pada satu putaran, di luar pembacaan berkas dan permintaan API.

Uji Qwen menggunakan tiga dialog buatan dalam satu transkrip simulasi sepanjang 110 detik. Ketiganya menghasilkan cuplikan 27 detik. Percobaan awal dengan deteksi GPU otomatis melewati batas waktu. Berikut hasil setelah pemrosesan diarahkan ke CPU.

| Masukan | Urutan yang ditampilkan | Waktu permintaan |
|---|---|---|
| Pemilih ringan | Final pertandingan, sapaan, tips menyimpan daun | Tanpa permintaan model |
| Qwen dengan urutan awal | Tips menyimpan daun, final pertandingan, sapaan | 20,69 detik |
| Qwen dengan sapaan di urutan pertama | Final pertandingan, tips menyimpan daun, sapaan | 21,17 detik |

Qwen menempatkan sapaan terakhir pada kedua percobaan. Posisi dua cuplikan teratas berubah saat urutan masukan digeser. Sampel ini belum memiliki penilaian manusia atas kualitas highlight. Hasil hanya menunjukkan bahwa pengurutan berjalan dan peka terhadap urutan masukan.

Dari folder `backend`, jalankan pengujian berikut di lingkungan Python proyek.

```powershell
& ./.venv312/Scripts/python.exe -m unittest discover -s tests
& ./.venv312/Scripts/python.exe storage/experiments/benchmark_highlights.py
```

Skrip menguji dialog simulasi dan memeriksa berkas lokal `game/transcript.json` di folder eksperimen `comparison_data`, `comparison_data/alternate` dan `selection_result` bila tersedia. Hanya dialog buatan yang digunakan dalam pengujian Qwen. Tes otomatis memakai basis data dan media sementara serta tiruan respons model.
