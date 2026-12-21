# Pemisahan suara bersamaan dalam cuplikan gameplay

Eksperimen ini menguji satu langkah tambahan untuk [Fokus streamer](STREAMER_FOCUS.md). Kode eksperimen berjalan lokal di luar API. Fitur standar dan mode fokus yang ada tetap sama.

## Hasil campuran terkontrol

Empat cuplikan dari game berbeda masing-masing dipasangkan dengan satu kalimat Indonesia baru dari [Google FLEURS](https://huggingface.co/datasets/google/fleurs) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Sumber Indonesia dan audio video diketahui secara terpisah. Target mulai sendiri selama 2,1 detik, kemudian audio gameplay ditambahkan pada RMS yang sama dengan sisa ucapan. Seluruh campuran dinormalisasi dengan satu faktor. Keempat ID kalimat berbeda dari uji sebelumnya.

| Video sumber | Awal audio game | Baris FLEURS | Bersamaan | SI-SDR awal | Sesudah | Perubahan | Kesalahan kata awal → akhir |
|---|---:|---:|---:|---:|---:|---:|---:|
| [Age of Empires IV](https://commons.wikimedia.org/wiki/File:Age_of_Empires_IV-_Multiplayer_Match.webm) | 22,6 dtk | 135 | 2,980 dtk | 0,29 dB | 3,22 dB | +2,93 dB | 3 → 3 |
| [The Witcher 3](https://commons.wikimedia.org/wiki/File:The_Witcher_3_-_35_minutes_of_gameplay.webm) | 8,7 dtk | 139 | 2,584 dtk | −0,01 dB | 0,92 dB | +0,93 dB | 7 → 3 |
| [Blackwood Crossing](https://commons.wikimedia.org/wiki/File:Blackwood_Crossing_developer_video_walkthrough_and_commentary_Ch_1.webm) | 30,2 dtk | 145 | 2,436 dtk | 1,14 dB | 3,31 dB | +2,18 dB | 1 → 1 |
| [Fantastic Contraption](https://commons.wikimedia.org/wiki/File:Fantastic_Contraption_-_Gord%27s_Lobster.webm) | 29,0 dtk | 157 | 1,864 dtk | 1,80 dB | 10,11 dB | +8,32 dB | 1 → 0 |

Sumber video berurutan dari Age of Empires dan BANDAI NAMCO Europe ([CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)), lalu PaperSeven Studios dan Sarah Northway ([CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/)). Audio dipotong, diubah ke mono 16 kHz, lalu dicampur untuk pengukuran lokal. Materi berasal dari video gameplay yang bisa berisi narasi, komentar, dialog dan efek. Tidak semua suara pengganggu adalah suara karakter di dalam game.

- **Kualitas sinyal.** SI-SDR mengukur kemiripan sinyal hasil dengan target bersih setelah menyesuaikan skala. Makin tinggi makin baik. Untuk 9,864 detik yang terdeteksi bersamaan, median perubahan per video mencapai **+2,55 dB**. Kedua trek harus secara terpisah melewati deteksi suara Silero dengan ambang 0,6 tanpa padding dan memiliki RMS per 20 ms di atas 10% RMS trek masing-masing. Ini perkiraan otomatis yang dapat keliru saat ada efek game.
- **Transkripsi.** Fokus streamer menggunakan giliran Pyannote yang sama dari audio asli untuk kedua kondisi. WER seluruh kalimat turun dari **31,58%** (12 kesalahan pada 38 kata) menjadi **18,42%** (7 kesalahan). Dua kasus membaik dan dua tetap. Penghitungan mencakup contoh awal yang bersih karena acuan FLEURS tersedia per kalimat. Angka ini tidak mengukur WER khusus kata dalam irisan waktu suara.
- **Komputasi.** Empat kali pemisahan pada CPU dua thread memerlukan total 158,38 detik untuk 26,10 detik audio, sekitar 6,1 kali durasi masukan. Puncak memori proses 1.367 MiB. Timer mencakup inferensi dan penggabungan audio setelah model dimuat. Diarization, pengenalan kata, pemuatan model serta baca tulis berkas membutuhkan waktu tambahan.

## Metode

[SepFormer WHAMR 16 kHz](https://huggingface.co/speechbrain/sepformer-whamr16k) menghasilkan dua gelombang suara. Urutan keluaran dan polaritas dapat berubah. Skrip memilih kanal dengan energi lebih tinggi saat contoh solo, memeriksa korelasi dengan contoh asli, lalu menyesuaikan polaritas dan penguatan. Jika beda energi kurang dari 6 dB, korelasi absolut di bawah 0,55 atau contoh terlalu hening, skrip mempertahankan input.

Di interval yang diminta, skrip memadukan 88% hasil pemisahan dengan 12% sinyal awal dan membuat transisi 20 ms di kedua tepi. Sampel di luar interval harus identik. Batas tiap masukan adalah 10 detik termasuk contoh awal. Batas interval dalam uji terkontrol berasal dari waktu pencampuran. Uji ini belum membuktikan sistem dapat menemukan semua interval secara otomatis dalam video panjang.

## Rekaman asli tanpa penambahan suara

Dua video yang diberikan pengguna berasal dari streamer yang sama. Pyannote dijalankan pada 60 detik pertama tiap video dengan giliran bicara non-eksklusif. Irisan di bawah adalah perpotongan waktu dua label. Pengguna mengonfirmasi tumpang tindih di GTA. Di RDR2 identitas kedua suara pada irisan belum dikonfirmasi secara manual.

Kondisi asli memakai Whisper `small` CPU int8 bahasa Indonesia, beam 1 dan suhu 0 pada cuplikan tetap. Kondisi kedua memakai dekoder identik setelah pemisahan seluruh cuplikan. Setelah melihat regresi, kami menguji kondisi eksploratif ketiga dengan memakai hasil pemisahan hanya di irisan dua label dan transisi 20 ms. Ketiganya mengecualikan contoh awal dari teks yang dinilai. Acuan GTA berasal dari pengguna dan acuan RDR2 dari dua baris terakhir `reference.example.json`. Hitungan di bawah tidak dapat dibandingkan langsung dengan WER 30 detik pada eksperimen lama.

| Video dan cuplikan (detik) | Contoh suara | Irisan dua label | Kata acuan | Asli | Seluruh cuplikan | Hanya irisan |
|---|---|---|---:|---:|---:|---:|
| [GTA](https://youtu.be/UtxufCJJJX4?t=56), 56,30–59,00 | 0,20–2,40 | 57,423–58,132 | 6 | 3 | 3 | 3 |
| [RDR2](https://youtu.be/hsROEAYZGz0?t=5), 5,70–10,68 | 2,24–4,05 | 9,785–10,021 | 7 | 5 | 8 | 6 |
| [RDR2](https://youtu.be/hsROEAYZGz0?t=33), 33,50–36,70 | 2,24–4,05 | 33,865–36,312 | Belum ada | — | — | — |

Total WER dua cuplikan beracuan adalah **61,54%** (8/13) untuk audio asli, **84,62%** (11/13) untuk seluruh cuplikan dan **69,23%** (9/13) untuk hanya irisan. Hal ini menunjukkan perbaikan pada campuran buatan belum terbukti pada dua video asli. Trek mikrofon bersih tidak tersedia, sehingga SI-SDR tidak dapat dihitung pada rekaman ini.

Ketiga hasil GTA gagal menangkap frasa yang mengacu pada pesawat jet. Jika ejaan acuan dan hipotesis diseragamkan dengan memisahkan “di sini” dan menggabungkan “jetnya”, kesalahan ketiga versi tetap sama satu sama lain, masing-masing 2/6. Skor utama mempertahankan pemenggalan kata dari pengguna. Acuan RDR2 mungkin tidak mencakup semua ucapan di akhir cuplikan. Satu kesalahan pada dua cuplikan pendek ini mengubah WER gabungan sekitar 7,7 poin persentase.

**Keputusan** — pertahankan pemisahan di eksperimen. Penggunaan untuk produksi perlu perbaikan terukur pada rekaman asli dari streamer berbeda, dengan referensi lengkap, pengujian interval yang dipilih otomatis dan anggaran komputasi yang sesuai perangkat. Jangan memakai cuplikan ini sebagai pengujian independen lagi setelah menyesuaikan metode berdasarkan hasilnya.

## Mengulang eksperimen

Dari folder `backend`, gunakan Python 3.12 dan environment aplikasi dengan Faster-Whisper 1.2.1, PyAV 18.1.1 dan SoundFile 0.14.0. Sesuaikan nama `.venv312` jika berbeda. Siapkan [model lokal Fokus streamer](STREAMER_FOCUS.md#menyiapkan-model) untuk perbandingan WER. Jalankan hanya satu proses berat setiap saat.

Untuk pemisahan, gunakan environment CPU terpisah. Mesin uji menggunakan SpeechBrain 1.1.2, PyTorch CPU 2.15.0 dan SoundFile 0.14.0. Gunakan versi TorchAudio yang kompatibel dengan PyTorch di mesin Anda. Jika environment dan bobot sudah tersedia, lewati blok instalasi dan unduhan.

```powershell
py -3.12 -m venv .venv-separation
$sep = ".\.venv-separation\Scripts\python.exe"
& $sep -m pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu
& $sep -m pip install speechbrain==1.1.2 soundfile==0.14.0
& $sep -c "from huggingface_hub import snapshot_download; snapshot_download('speechbrain/sepformer-whamr16k', revision='21a5b500c6f52fddc387c5d9e5fb13ffd6f039c5', allow_patterns=['hyperparams.yaml','encoder.ckpt','decoder.ckpt','masknet.ckpt'], local_dir='storage/experiments/pretrained_sepformer_whamr16k')"
```

Lewati `--fetch` jika data sudah tersedia. Unduhan pertama membutuhkan sekitar 85 MiB cuplikan video ditambah rekaman dan metadata FLEURS. Persiapan memeriksa SHA-256 sumber. Evaluasi memeriksa sidik jari sampel PCM, panjang sinyal, interval serta bagian audio yang wajib tetap sama. File keluaran lokal ditimpa saat pengujian diulang.

```powershell
$app = ".\.venv312\Scripts\python.exe"
$sep = ".\.venv-separation\Scripts\python.exe"
$focus = ".\.venv-diarization\Scripts\python.exe"
& $app -m pip install soundfile==0.14.0
& $app storage/experiments/prepare_overlap.py --fetch
& $sep storage/experiments/separate_overlap.py
& $app storage/experiments/score_overlap.py signal
& $focus storage/experiments/score_overlap.py focus
& $app storage/experiments/score_overlap.py review
& $app storage/experiments/test_overlap.py
```

### Menguji video sendiri

Buat `storage/experiments/overlap_validation/local.json` dengan contoh seperti di bawah. Gunakan audio yang Anda berhak proses. `path` relatif terhadap berkas JSON. Tentukan waktu dalam detik. Pilih contoh suara solo sebelum cuplikan yang ingin dinilai. Panjang keduanya ditambah jeda 0,25 detik maksimal 10 detik. Untuk perbandingan selektif, isikan `overlap` dalam detik dari awal video pada setiap kasus. Tambahkan `reference` hanya bila ada teks manual untuk ucapan target dalam `excerpt`.

```json
[
  {"name":"sesi1","path":"sesi1.wav","anchor":[0.2,2.4],"excerpt":[56.3,59.0],"overlap":[57.423,58.132]}
]
```

```powershell
$root = "storage/experiments/overlap_validation"
& $app storage/experiments/prepare_gameplay.py "$root/local.json"
& $sep storage/experiments/separate_overlap.py --manifest "$root/native/cases.json"
& $app storage/experiments/score_overlap.py id --manifest "$root/native/cases.json"
& $app storage/experiments/score_overlap.py review --manifest "$root/native/cases.json"
```

Jika semua cuplikan memiliki penanda `overlap`, jalankan juga `& $app storage/experiments/score_overlap.py selective --manifest "$root/native/cases.json"` setelah mode `id`. Hasil tambahan tersedia dalam `native/selective_report.json` dan `native/<nama>/selective_review.wav`.

Periksa `native/id_report.json` dan `native/<nama>/review.wav`. Berkas dengar memutar cuplikan awal, hening 750 ms, lalu versi hasil, dengan RMS yang disetarakan. Audio perbandingan tidak digunakan untuk menghitung WER. Seluruh materi uji disimpan di folder lokal yang diabaikan Git.
