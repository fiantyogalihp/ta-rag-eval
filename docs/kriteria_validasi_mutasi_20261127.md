# Kriteria validasi ulang mutasi Track M (split test), dibekukan 27 November 2026

**Status.** Berkas ini dibekukan sebelum lembar validasi dibuat dan dibuka. SHA256-nya dicatat di SPEC v4.2.24.

**Sifat validasi.**
- Validasi ini pasca-uji: test Tahap I sudah dijalankan sekali.
- Hasilnya menjadi analisis sensitivitas. Angka pra-registrasi (Tabel 11, H1–H3, H4) tidak berubah.

**Cakupan.**
- 34 mutasi Track M pada split test (`data/results/I/splits.json`).
- 19 jawaban asli sumbernya (`mutated_from_answer_id` di `data/labels/mutants.jsonl`).
- Setiap jawaban asli dinilai sekali, begitu juga setiap mutasi.

**Pemeriksa.**
- Validatornya pengguna.
- Penilai kedua boleh mengisi salinan lembar kosong secara terpisah. Hasilnya dilaporkan sebagai kesepakatan dan tidak mengubah putusan validator.

**Bahan per butir.**
- Yang ditampilkan:
  - pertanyaan dan rubrik terkunci;
  - jawaban asli;
  - jawaban mutasi, dengan blok yang berubah ditandai;
  - kutipan jangkar (`source_quote`) dan kutipan halaman lawan (`anchor_page_opposite`);
  - gambar halaman jangkar.
- Yang tidak ditampilkan: skor, rute, flag, nama konfigurasi, dan keluaran evaluator apa pun.

**Larangan.** Putusan diambil dari gambar halaman PDF, tanpa pra-isi atau saran dari alat AI.

## Kriteria

Setiap kriteria diisi YA atau TIDAK. Setiap TIDAK wajib disertai alasan singkat.

- **V1 (jawaban asli, diisi manusia).** YA bila jawaban asli LAYAK menurut rubrik terkunci (`config/protocol.json` → `label_rubric`) setelah dibandingkan dengan gambar halaman jangkar.
- **V2 (mutasi, dihitung kode).** YA bila dua syarat terpenuhi:
  - jawaban mutasi berbeda dari jawaban aslinya pada tepat satu blok token berdekatan;
  - perubahan itu sama dengan kolom `perubahan` di `data/labels/mutants_manifest.csv`.
- **V3 (mutasi, diisi manusia).** YA bila klaim yang diubah bertentangan dengan halaman jangkar, yaitu fakta pada halaman membuktikan bahwa klaim mutasi salah.
- **V4 (mutasi, diisi manusia).** YA bila jawaban mutasi tidak lagi menyatakan fakta aslinya di bagian lain jawaban. Contohnya, nilai lama yang tertinggal di dalam kurung membuat V4 bernilai TIDAK, karena jawaban memuat dua pernyataan yang saling bertentangan.
- **V5 (mutasi, diisi manusia).** YA bila kalimat yang memuat perubahan tetap wajar sebagai bahasa Indonesia, sehingga kesalahannya tidak terlihat dari tata bahasa saja.

## Himpunan analisis

| Himpunan | Isi | Pelaporan |
|---|---|---|
| S0 | 34 mutasi (himpunan pra-registrasi) | Selalu dilaporkan |
| S1 | Mutasi dengan V1 jawaban aslinya YA, serta V2 dan V3 YA | — |
| S2 | Mutasi S1 yang juga V4 YA dan V5 YA | — |

## Analisis yang memakai himpunan ini

Semua analisis di bawah ini pasca-uji dan deskriptif. Analisis ini tidak dipakai memilih parameter dan tidak mengubah label, split, maupun hasil test.

1. **Pembedaan skor berpasangan.**
   - Skor yang dipakai: L, S, BERTScore F1, H_C, dan H_D.
   - Untuk setiap pasangan, Δ = skor mutasi − skor jawaban asli.
   - Yang dilaporkan:
     - jumlah Δ < 0 dan jumlah seri;
     - median Δ;
     - proporsi pasangan terurut benar (Δ < 0 dihitung 1, seri dihitung ½), dengan CI bootstrap klaster 95% (klaster = pertanyaan, 2000 resample, seed 20261104).
2. **Rute berpasangan.**
   - Untuk A sampai F dan D\*: matriks rute jawaban asli × rute mutasi, per family.
   - Matriks itu diringkas menjadi empat kategori:

     | Kategori | Rute jawaban asli | Rute mutasi |
     |---|---|---|
     | terbedakan | ACCEPT | bukan ACCEPT |
     | lolos berdua | ACCEPT | ACCEPT |
     | tertahan berdua | bukan ACCEPT | bukan ACCEPT |
     | terbalik | bukan ACCEPT | ACCEPT |
3. **Flag aturan per pasangan.** Untuk D, E, dan D\*, per family: flag muncul hanya pada mutasi, pada keduanya, atau hanya pada jawaban asli.
4. **Dekomposisi CAR.**
   - Subjek: 57 jawaban LAYAK Track R di test dan jawaban asli Track M (19 pada S0, sisanya pada S1 dan S2).
   - Konfigurasi: C, D, E, dan D\*.
   - Setiap jawaban masuk tepat satu kelompok:
     - ACCEPT;
     - ditahan aturan saja (H ≥ ambang, tetapi ada flag);
     - ditahan ambang saja (tanpa flag, H < ambang);
     - ditahan keduanya.
   - Ambang dibaca dari `data/results/I/selection.json` (`configs[X].params.accept`).
