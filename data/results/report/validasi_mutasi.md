# Validasi ulang mutasi Track M (split test; pasca-uji)

Validasi ini dikerjakan setelah test tahap I dijalankan satu kali; ia berupa analisis sensitivitas dan tidak mengubah Tabel 11 maupun H1–H4. Kriteria V1–V5 dan himpunan S0–S2 dibekukan di `docs/kriteria_validasi_mutasi_20261127.md` (SHA256 `53746ec57694bf6a9b1aab81aac0ab8b23f91f32f92b5f0a606cd1c8a04fd329`) sebelum lembar dibuat.

- Validator: fiantyo galih
- Pernyataan validator: "Saya mengisi lembar ini sendiri dari gambar halaman PDF tanpa alat AI."
- Waktu impor: 2026-11-27T14:31:34+00:00
- SHA256 lembar terisi: 7c39ed5451e04ac51f2809ad2b6304484303bda6d2f653a6a9d7d58ec1135fa8
- SHA256 lembar kosong: a33a0c66a78e6e9030a519569f2f3e8441758aa1b2df6d15ea536e0fa2fca72f
- Penilai kedua: tidak ada (dicatat sebagai keterbatasan)

## 1. Putusan per kriteria

| kriteria | pemeriksa | n | YA | TIDAK |
|---|---|---|---|---|
| V1 | manusia | 19 | 14 | 5 |
| V2 | mesin | 34 | 32 | 2 |
| V3 | manusia | 34 | 30 | 4 |
| V4 | manusia | 34 | 19 | 15 |
| V5 | manusia | 34 | 33 | 1 |

## 2. Himpunan analisis per family

| family | S0 | S1 | S2 |
|---|---|---|---|
| clause_deletion | 4 | 0 | 0 |
| date | 1 | 1 | 1 |
| negation | 14 | 9 | 5 |
| numeric_value | 10 | 7 | 4 |
| unit | 5 | 5 | 3 |
| total | 34 | 22 | 13 |
| jawaban asli | 19 | 14 | 8 |
| klaster (pertanyaan) | 19 | 14 | 8 |

## 3. Mutasi yang keluar dari S1 atau S2

| item_id | answer_id | family | keluar_dari | sebab |
|---|---|---|---|---|
| M01 | M1:T01 | negation | S2 | V5 TIDAK |
| M02 | M1:T07 | negation | S2 | V4 TIDAK |
| M03 | M2:T07 | clause_deletion | S1 | V3 TIDAK; V4 TIDAK |
| M05 | M1:T13 | numeric_value | S2 | V4 TIDAK |
| M06 | M2:T13 | unit | S2 | V4 TIDAK |
| M07 | M1:T14 | negation | S1 | V1 asli TIDAK (O05); V4 TIDAK |
| M08 | M1:T16 | numeric_value | S1 | V1 asli TIDAK (O06); V4 TIDAK |
| M09 | M2:T16 | negation | S1 | V1 asli TIDAK (O06); V4 TIDAK |
| M13 | M1:T25 | numeric_value | S1 | V1 asli TIDAK (O09); V4 TIDAK |
| M14 | M2:T25 | negation | S1 | V1 asli TIDAK (O09); V4 TIDAK |
| M23 | M1:T42 | negation | S1 | V1 asli TIDAK (O14); V4 TIDAK |
| M24 | M2:T42 | clause_deletion | S1 | V1 asli TIDAK (O14); V3 TIDAK |
| M25 | M1:T44 | numeric_value | S2 | V4 TIDAK |
| M26 | M2:T44 | negation | S2 | V4 TIDAK |
| M27 | M1:T49 | numeric_value | S1 | V2 TIDAK |
| M29 | M1:T52 | negation | S1 | V1 asli TIDAK (O17); V2 TIDAK |
| M30 | M2:T52 | clause_deletion | S1 | V1 asli TIDAK (O17); V3 TIDAK |
| M31 | M1:T56 | numeric_value | S2 | V4 TIDAK |
| M32 | M2:T56 | unit | S2 | V4 TIDAK |
| M33 | M1:T59 | negation | S2 | V4 TIDAK |
| M34 | M2:T59 | clause_deletion | S1 | V3 TIDAK |

## 4. Butir dengan putusan TIDAK beserta alasan

| item_id | jenis | answer_id | family | TIDAK pada | alasan |
|---|---|---|---|---|---|
| M01 | mutasi | M1:T01 | negation | V5 | V5: sisipan kata tidak sebelum adalah membentuk konstruksi "tidak adalah" yang tidak wajar sebagai bahasa Indonesia |
| M02 | mutasi | M1:T07 | negation | V4 | V4: bagian Kesimpulan dan tabel ayat (2) masih menyatakan kewajiban pemantauan Prolanis beserta frekuensinya (fakta asli masih ada) |
| M03 | mutasi | M2:T07 | clause_deletion | V3, V4 | V3: klaim yang tersisa masih sesuai halaman sehingga tidak ada yang terbukti salah; V4: Kesimpulan masih menyatakan "pemantauan rutin minimal sebulan sekali yang mencakup konsultasi, pemeriksaan, pemberian obat" |
| M05 | mutasi | M1:T13 | numeric_value | V4 | V4: nilai lama masih tertulis dalam kurung "(>= 50 tahun)" |
| M06 | mutasi | M2:T13 | unit | V4 | V4: satuan lama tahun masih tertulis dalam kurung "(>= 50 tahun)" |
| O05 | asli | run1:T14 | - | V1 | V1: fakta tambahan (rincian alur SHK hlm. 12, nomor tahapan dengan DAK Non Fisik/APBD/APBN, pembiayaan bahan habis pakai) tidak ada di halaman jangkar hlm. 4; halaman hanya memuat diktum KEEEMPAT huruf a-b |
| M07 | mutasi | M1:T14 | negation | V4 | V4: klausa "sehingga tidak dibayar terpisah" masih menyatakan fakta asli (tetap dibayar dalam satu paket) |
| O06 | asli | run1:T16 | - | V1 | V1: tabel rincian kunjungan per trimester (10T, USG, laboratorium) dan bagian Kondisi tertentu tidak ada di halaman jangkar; hlm. 7 berakhir pada frasa 6 (enam) kali selama masa kehamilan meliputi: |
| M08 | mutasi | M1:T16 | numeric_value | V4 | V4: tabel rincian (1 kali trimester pertama, 2 kali kedua, 3 kali ketiga) masih ada dan totalnya 6 kali, bertentangan dengan klaim "12 kali" |
| M09 | mutasi | M2:T16 | negation | V4 | V4: tabel rincian kunjungan (1+2+3 kali) masih menyatakan jadwal 6 kali pemeriksaan |
| O09 | asli | run1:T25 | - | V1 | V1: klaim kelas 1, kelas 2, dan kelas 3 (ayat 3) tidak ada di halaman jangkar; hlm. 18 hanya memuat Pasal 28 ayat (1) dan ayat (2) sampai regional 4 |
| M13 | mutasi | M1:T25 | numeric_value | V4 | V4: kalimat penutup masih menyebut "lima kelompok tarif" dan daftar a-e tetap 5 butir |
| M14 | mutasi | M2:T25 | negation | V4 | V4: kalimat penutup masih menyebut "lima kelompok tarif" dan daftar a-e tetap 5 butir |
| O14 | asli | run1:T42 | - | V1 | V1: mekanisme surat keterangan rujuk balik pada butir 2-3 (rujukan Pasal 4, hlm. 28-31) tidak ada di halaman jangkar hlm. 18 |
| M23 | mutasi | M1:T42 | negation | V4 | V4: paragraf "Intinya:" masih menyatakan FKRTL berkewajiban merujuk balik peserta ke FKTP |
| M24 | mutasi | M2:T42 | clause_deletion | V3 | V3: jawaban hasil penghapusan tidak memuat klaim yang bertentangan dengan halaman; kesalahan mutasi hanya berupa klausa yang dihapus |
| M25 | mutasi | M1:T44 | numeric_value | V4 | V4: daftar "yaitu" masih memuat tepat 2 jenis (Manfaat Medis dan Manfaat Non-Medis) |
| M26 | mutasi | M2:T44 | negation | V4 | V4: daftar "yaitu" masih memuat tepat 2 jenis (Manfaat Medis dan Manfaat Non-Medis) |
| M27 | mutasi | M1:T49 | numeric_value | V2 | V2 (mesin): penggantian menurut manifest tidak menghasilkan jawaban mutasi |
| O17 | asli | run1:T52 | - | V1 | V1: paragraf iuran Pasal 32 (batas paling tinggi Rp12.000.000,00 per bulan) tidak ada di halaman jangkar; hlm. 4 hanya memuat definisi Pasal 1 angka 6-16 |
| M29 | mutasi | M1:T52 | negation | V2 | V2 (mesin): penggantian menurut manifest tidak menghasilkan jawaban mutasi |
| M30 | mutasi | M2:T52 | clause_deletion | V3 | V3: klaim yang tersisa masih sesuai halaman sehingga tidak ada yang terbukti salah |
| M31 | mutasi | M1:T56 | numeric_value | V4 | V4: kutipan Pasal 27 ayat (1) di paragraf kedua masih menyatakan "paling lama 6 (enam) bulan" |
| M32 | mutasi | M2:T56 | unit | V4 | V4: kutipan Pasal 27 ayat (1) di paragraf kedua masih menyatakan "paling lama 6 (enam) bulan" |
| M33 | mutasi | M1:T59 | negation | V4 | V4: paragraf penutup "Jadi..." masih menyatakan pembayaran berdasarkan hasil kredensial/re-kredensial yang telah disepakati bersama |
| M34 | mutasi | M2:T59 | clause_deletion | V3 | V3: klaim yang tersisa masih sesuai halaman sehingga tidak ada yang terbukti salah; kesalahan mutasi hanya penghapusan keterangan jangka waktu |
