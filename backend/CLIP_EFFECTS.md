# Gerak dan audio

Semua efek bersifat opsional dan awalnya mati. **Klip otomatis** dan **Cari momen cepat** menyediakan setelan bersama di **Gerak dan audio**. Buka **Atur video 9:16 dan render MP4** pada highlight tersimpan untuk mengatur waktu, memakai berkas musik sendiri atau memutar pratinjau.

## Menyunting satu klip

1. Pilih **Vertikal** atau **Gaming** untuk zoom dinamis. Zoom diterapkan di tengah hasil pembingkaian. Pada Gaming hanya panel kamera yang bergerak. Untuk mengoreksi subjek, gunakan [titik fokus manual](VERTICAL_RENDER.md#koreksi-kamera-mengikuti-waktu).
2. Pilih **Otomatis** untuk satu penekanan singkat atau **Atur waktu sendiri** untuk menentukan awal dan akhir. Zoom meningkat perlahan, mencapai kekuatan pilihan di tengah rentang, lalu kembali. Rentang minimal 0,3 detik dan kekuatan 3–25%. Layout Podcast dan Layar utuh mempertahankan kedua tepi panel tanpa zoom dinamis.
3. Pilih transisi pudar ke hitam atau putih selama 0,1–1 detik di kedua ujung video. Efek ini berlaku pada gambar termasuk subtitle dan progres. Transisi tidak menyambungkan dua klip dan tidak memotong audio.
4. Pilih musik **Santai** atau **Energik** yang dibuat secara lokal, atau unggah MP3/WAV yang boleh digunakan. Atur volume musik. Saat peredaman aktif, musik turun ke 25% dari level pilihan selama dialog, dengan waktu turun 80 ms dan pemulihan 300 ms. Penanda berasal dari segmen transkrip atau takarir. Waktu yang meleset atau satu blok teks panjang dapat menyebabkan peredaman yang terlalu lama.
5. Pilih satu efek **Pop**, **Lonceng** atau **Desir**. Geser **Waktu pratinjau** lalu klik **Pasang pada … dtk** untuk menentukan waktunya. Klik **Kembali otomatis** untuk membatalkan waktu manual. Mode otomatis untuk efek suara dan zoom memilih awal segmen pertama dengan tanda tanya atau seru, lalu awal percakapan atau awal klip bila tidak tersedia. Zoom otomatis berlangsung maksimal 2,4 detik dan dapat dimajukan agar muat.
6. Klik **Pratinjau 4 detik** untuk memutar cuplikan dari waktu yang dipilih, maksimal sampai akhir klip. Pratinjau memakai 720p, mengikuti waktu klip termasuk posisi kamera, subtitle, progres, musik dan efek suara. Jika peramban memblokir pemutaran otomatis, tekan putar. Gunakan **Antrekan render MP4** untuk menyimpan hasil lengkap sesuai resolusi pilihan.

## Audio lokal dan penggunaan sumber daya

- Unggahan musik dibatasi 12 MiB, minimal satu detik. FFmpeg membaca 60 detik pertama menjadi PCM mono 24 kHz 16-bit di subfolder `music` dalam proyek. Maksimal 12 berkas berbeda per sumber, masing-masing sekitar 2,75 MiB atau kurang. Berkas identik memakai salinan yang sama. Penggantian sumber atau penghapusan proyek membersihkan musik. Menonaktifkan musik mempertahankan berkas untuk pekerjaan yang masih memerlukannya.
- Musik pendek berulang dari awal. Gunakan berkas yang ujungnya dapat disambung agar tidak ada bunyi klik. Pilihan tersimpan pada pekerjaan render. Setelah membuka kembali halaman, pilih berkas yang sama untuk menggunakannya lagi.
- Musik dan efek bawaan dihasilkan lokal tanpa unduhan atau model baru. Aplikasi menyusun satu trek tambahan dan mencampurnya dengan suara sumber dalam satu proses FFmpeg yang juga merender video. Pembatas puncak melindungi campuran dari distorsi. Pada video tanpa suara, trek tambahan dapat menjadi satu-satunya audio.
- Mode tanpa efek melewati sintesis, filter zoom, transisi, dan pencampuran. Pratinjau bergerak mengikuti pemeriksaan RAM dan antrean. Tunggu pekerjaan aktif selesai sebelum membuat pratinjau.

## API

Pengaturan editor menggunakan `effects` bersama pengaturan vertikal. Waktu dinyatakan dalam detik relatif terhadap awal klip. Contoh berikut memberi zoom pada detik 3–5 dan bunyi singkat pada detik keempat.

```json
{
  "layout": "portrait",
  "effects": {
    "zoom": "manual", "start": 3, "end": 5, "amount": 12,
    "transition": "black", "fade": 0.35,
    "music": "calm", "music_volume": 16, "duck": true,
    "sfx": "pop", "sfx_at": 4, "sfx_volume": 30
  }
}
```

Semua rute berikut memakai `POST /api/v1/projects/{id}/highlights/{clip}/vertical/` dengan parameter `revision` dari pilihan aktif.

| Akhiran | Permintaan dan hasil |
|---|---|
| `music` | Unggahan multipart `file`. Gunakan nilai `track` yang dikembalikan di dalam `effects` dengan `music` disetel ke `off`. |
| `sample` | JSON editor dan parameter `at`. Mengembalikan MP4 sementara. Tidak membuat pekerjaan atau draf. |
| `preview` | JSON editor dan parameter `at`. Mengembalikan gambar JPEG dalam JSON. |
| `queue` | JSON editor. Menyimpan pengaturan untuk satu render. |

Jalur kelompok memakai `render_plan.effects`. Contohnya `{"zoom":"auto","transition":"black","music":"pulse","sfx":"chime"}`. Waktu manual, `track` dan unggahan sendiri tersedia di editor per klip. Perbaikan otomatis yang mengubah batas klip menghitung ulang waktu efek otomatis.
