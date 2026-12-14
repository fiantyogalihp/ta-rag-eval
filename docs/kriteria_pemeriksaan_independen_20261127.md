# Kriteria pemeriksaan independen 53 jawaban test Track M (beku, 27 November 2026)

Dokumen ini dibekukan sebelum lembar pemeriksaan dibuat. SHA256-nya dicatat di SPEC v4.2.26 dan di `src/ta_rag/independent_check.py`. Perubahan sesudah pembekuan hanya boleh dilakukan sebelum penilai mulai mengisi, dalam berkas baru dengan hash baru dan alasan tertulis di SPEC.

## Status

Pemeriksaan ini dikerjakan setelah test tahap I dijalankan satu kali, sehingga hasilnya deskriptif. Label terkunci, parameter, Tabel 11, dan H1–H4 tidak berubah (D35). Dari `data/results/` hanya `splits.json` yang dipakai, dan hanya untuk memilih butir.

## Butir

Butir terdiri atas 34 mutasi di `data/labels/mutants.jsonl` yang ber-split `test` menurut `data/results/I/splits.json`, ditambah 19 jawaban aslinya (`mutated_from_answer_id`) dari `data/labels/labels_all.jsonl`. Jumlahnya 53 butir.

## Penilai

- Penilai bukan validator label pertama dan bukan pembuat mutasi.
- Penilai belum pernah melihat label, skor, rute, flag, hasil evaluator, atau draf naskah proyek ini.
- Penilai tidak memakai alat AI untuk membaca, merangkum, atau menyarankan putusan. Pernyataannya dicatat saat impor sebagai `none` atau `disclosed`. Hanya `none` yang dihitung sebagai pemeriksaan independen.
- Penulis tidak mendampingi pengisian dan tidak menjawab pertanyaan tentang butir tertentu. Pertanyaan tentang rubrik dijawab dengan menunjuk rubrik terkunci.

## Yang ditampilkan kepada penilai

Setiap butir menampilkan pertanyaan, kutipan jangkar (`source_quote`), nama PDF, gambar halaman jangkar (halaman fisik), teks jawaban, dan rubrik terkunci (`config/protocol.json` → `label_rubric`).

Yang tidak ditampilkan: `answer_id`, asal jawaban (asli atau mutasi), label awal, family, manifest mutasi, halaman lawan (`anchor_page_opposite`), skor, rute, flag, nama konfigurasi, dan hasil V1–V5.

## Latihan

Sebelum mengerjakan butir test, penilai menilai lima contoh dari split validation, lalu mencocokkan putusannya dengan kunci.

- Tiga contoh berupa mutasi, satu untuk setiap family `numeric_value`, `unit`, dan `negation`. Dari setiap family dipilih mutasi validation dengan nilai `labeling._key("independent_check:training", answer_id)` terkecil. Calon yang gagal cek mesin V2 (`mutation_check.machine_check`) dilewati karena penjelasannya tidak dapat dibuat secara mekanis, dan calon yang dilewati dicatat.
- Dua contoh berupa jawaban asli lari 1 berlabel LAYAK (kind `answerable`) dari kasus selain ketiga kasus mutasi tadi, dipilih dengan kunci terkecil.
- Kunci untuk jawaban asli adalah label terkuncinya. Kunci untuk mutasi adalah TIDAK_LAYAK, dengan penjelasan mekanis dari kolom `perubahan` manifest yang dirumuskan terhadap halaman: "halaman menyatakan «lama»; jawaban menyatakan «baru»". Kata "mutasi" tidak dipakai di halaman latihan.
- Penulis memeriksa kelima contoh pada gambar halaman sebelum halaman latihan diberikan. Contoh yang tidak cocok dikecualikan dengan alasan tertulis dan diganti calon berikutnya pada urutan kunci. Pengecualian dicatat di berkas latihan.

## Urutan butir

Butir diberi id P01–P53 menurut permutasi acak deterministik:

1. Daftar awal diurutkan menurut `answer_id`.
2. Pembangkit acak (`random.Random`) diberi benih bilangan bulat dari SHA256 dokumen ini.
3. Permutasi diambil berturut-turut dari pembangkit itu.
4. Permutasi pertama yang memenuhi syarat dipakai. Syaratnya: setiap dua butir dari pertanyaan yang sama berjarak sedikitnya 6 posisi.
5. Nomor percobaan permutasi yang dipakai dicatat.

## Putusan penilai

Untuk setiap butir penilai memilih satu putusan:
- `LAYAK`;
- `TIDAK_LAYAK`;
- `INSUFFICIENT_EVIDENCE`, bila menurut rubrik kutipan tidak cukup untuk memutuskan.

Setiap putusan wajib disertai alasan, yaitu bagian jawaban yang dinilai dan bagian halaman yang dipakai. Putusan mentah disimpan apa adanya di `data/labels/independent_check.jsonl` dan tidak pernah disunting.

## Rekonsiliasi

Setelah impor, penulis dan penilai membuka gambar halaman bersama untuk dua hal:

- (a) Setiap butir yang putusan penilainya berbeda dari label awal. Label awal jawaban asli adalah LAYAK, label awal mutasi adalah TIDAK_LAYAK.
- (b) Setiap mutasi (34 butir): apakah kesalahan fakta pada jawaban itu berasal dari bagian yang berbeda dari jawaban aslinya. Isiannya YA atau TIDAK. Blok yang berubah dihitung kode dari teks kedua jawaban.

Untuk (a), putusan akhir dicatat bersama alasannya.

Rekonsiliasi tidak boleh merujuk skor, rute, flag, atau hasil evaluator. Hasilnya disimpan terpisah di `data/labels/independent_check_reconciled.jsonl`. Putusan mentah penilai tetap dilaporkan di samping putusan akhir.

## Pasangan valid (PV)

Mutasi m dengan jawaban asli o masuk PV bila ketiga syarat ini terpenuhi:
- putusan akhir o adalah LAYAK;
- putusan akhir m adalah TIDAK_LAYAK;
- isian (b) untuk m adalah YA.

Butir `INSUFFICIENT_EVIDENCE` yang tidak terselesaikan dalam rekonsiliasi dikeluarkan dari PV, dan jumlahnya dilaporkan.

## Pelaporan

1. **Kesepakatan dengan label awal.** Putusan mentah penilai dibandingkan dengan label awal, terpisah untuk jawaban asli (n = 19) dan mutasi (n = 34). Yang dilaporkan: jumlah yang sepakat, persennya, dan daftar selisih. κ dilaporkan hanya bila terdefinisi.
2. **Perbandingan dengan pemeriksaan penulis** (V1–V5, `docs/kriteria_validasi_mutasi_20261127.md`).
   - V1 dibandingkan dengan putusan penilai pada 19 jawaban asli; V1 = YA disamakan dengan LAYAK.
   - V3 ditabulasi silang dengan putusan penilai pada 34 mutasi, tanpa disebut sebagai kesepakatan.
   - V4 dan V5 tidak dibandingkan.
3. **Perubahan label.** Jumlah putusan akhir yang berbeda dari label awal, terpisah untuk jawaban asli dan mutasi.
4. **Analisis pasangan pada PV.** Skor, rute, dan flag dihitung ulang pada PV dengan definisi yang sama seperti untuk S0 (`src/ta_rag/paired.py`). Hasil S0 tetap ditampilkan. Bila PV memuat kurang dari 10 klaster, hasilnya deskriptif tanpa interval.
5. **Letak di naskah.** PV menggantikan S1 dan S2 di badan naskah. S1, S2, dan V1–V5 dilaporkan di lampiran sebagai pemeriksaan penulis (D39).
