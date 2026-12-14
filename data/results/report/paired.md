# Analisis berpasangan mutasi Track M (pasca-uji, deskriptif; status PASCA_UJI_DESKRIPTIF)

Definisi beku: `docs/kriteria_validasi_mutasi_20261127.md`, bagian "Analisis yang memakai himpunan ini". Analisis ini tidak dipakai memilih parameter dan tidak mengubah label, split, maupun hasil test (Tabel 11 dan H1–H4 tetap). S0 = mutasi Track M pada split test; S1 dan S2 = himpunan bagian S0 menurut validasi ulang. Ambang ACCEPT dibaca dari `selection.json`: C 0,85, D 0,85, E 0,85, D\* 0,78. CI = bootstrap persentil 95% atas klaster pertanyaan (2000 resample, seed 20261104).

| himpunan | n_mutasi | n_asli | n_klaster |
|---|---|---|---|
| S0 | 34 | 19 | 19 |
| S1 | 22 | 14 | 14 |
| S2 | 13 | 8 | 8 |
| PV | 23 | 14 | 14 |

## 1. Pembedaan skor berpasangan

Di bawah pelabelan validator tunggal (intra-rater agreement 55%, n=60): Δ = skor mutasi − skor jawaban asli pada pasangan yang sama; `delta_lebih_rendah` = jumlah Δ < 0, `seri` = Δ persis 0. `proporsi_terurut_benar` = (jumlah Δ < 0 + ½ × seri) / n.

| himpunan | skor | n | delta_lebih_rendah | seri | delta_lebih_tinggi | median_delta | rerata_delta | proporsi_terurut_benar | ci95_bawah | ci95_atas | n_klaster | catatan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S0 | L | 34 | 26 | 5 | 3 | -0,0131 | -0,0205 | 0,8382 | 0,7206 | 0,9394 | 19 |  |
| S0 | S | 34 | 28 | 3 | 3 | -0,0076 | -0,0108 | 0,8676 | 0,7703 | 0,9545 | 19 |  |
| S0 | bert_f1 | 34 | 22 | 0 | 12 | -0,0015 | 0,0004 | 0,6471 | 0,4571 | 0,8235 | 19 |  |
| S0 | H_C | 34 | 30 | 1 | 3 | -0,0127 | -0,0181 | 0,8971 | 0,8000 | 0,9844 | 19 |  |
| S0 | H_D | 34 | 30 | 1 | 3 | -0,0127 | -0,0181 | 0,8971 | 0,8000 | 0,9844 | 19 |  |
| S1 | L | 22 | 21 | 1 | 0 | -0,0153 | -0,0284 | 0,9773 | 0,9286 | 1,0000 | 14 |  |
| S1 | S | 22 | 20 | 0 | 2 | -0,0087 | -0,0128 | 0,9091 | 0,7826 | 1,0000 | 14 |  |
| S1 | bert_f1 | 22 | 16 | 0 | 6 | -0,0024 | -0,0014 | 0,7273 | 0,5217 | 0,9091 | 14 |  |
| S1 | H_C | 22 | 22 | 0 | 0 | -0,0142 | -0,0245 | 1,0000 | 1,0000 | 1,0000 | 14 | CI berlebar nol (semua klaster searah): bukan ukuran ketidakpastian |
| S1 | H_D | 22 | 22 | 0 | 0 | -0,0142 | -0,0245 | 1,0000 | 1,0000 | 1,0000 | 14 | CI berlebar nol (semua klaster searah): bukan ukuran ketidakpastian |
| S2 | L | 13 | 13 | 0 | 0 | -0,0229 | -0,0374 | 1,0000 | 1,0000 | 1,0000 | 8 | klaster < 10: CI bootstrap tidak andal; CI berlebar nol (semua klaster searah): bukan ukuran ketidakpastian |
| S2 | S | 13 | 11 | 0 | 2 | -0,0078 | -0,0132 | 0,8462 | 0,6667 | 1,0000 | 8 | klaster < 10: CI bootstrap tidak andal |
| S2 | bert_f1 | 13 | 10 | 0 | 3 | -0,0028 | -0,0026 | 0,7692 | 0,6000 | 1,0000 | 8 | klaster < 10: CI bootstrap tidak andal |
| S2 | H_C | 13 | 13 | 0 | 0 | -0,0242 | -0,0313 | 1,0000 | 1,0000 | 1,0000 | 8 | klaster < 10: CI bootstrap tidak andal; CI berlebar nol (semua klaster searah): bukan ukuran ketidakpastian |
| S2 | H_D | 13 | 13 | 0 | 0 | -0,0242 | -0,0313 | 1,0000 | 1,0000 | 1,0000 | 8 | klaster < 10: CI bootstrap tidak andal; CI berlebar nol (semua klaster searah): bukan ukuran ketidakpastian |
| PV | L | 23 | 22 | 1 | 0 | -0,0161 | -0,0297 | 0,9783 | 0,9318 | 1,0000 | 14 |  |
| PV | S | 23 | 21 | 0 | 2 | -0,0080 | -0,0125 | 0,9130 | 0,7917 | 1,0000 | 14 |  |
| PV | bert_f1 | 23 | 17 | 0 | 6 | -0,0025 | -0,0015 | 0,7391 | 0,5417 | 0,9130 | 14 |  |
| PV | H_C | 23 | 23 | 0 | 0 | -0,0154 | -0,0254 | 1,0000 | 1,0000 | 1,0000 | 14 | CI berlebar nol (semua klaster searah): bukan ukuran ketidakpastian |
| PV | H_D | 23 | 23 | 0 | 0 | -0,0154 | -0,0254 | 1,0000 | 1,0000 | 1,0000 | 14 | CI berlebar nol (semua klaster searah): bukan ukuran ketidakpastian |

## 2. Rute berpasangan

Di bawah pelabelan validator tunggal (intra-rater agreement 55%, n=60): setiap pasangan dikategorikan menurut rute jawaban asli dan rute mutasinya pada konfigurasi yang sama: terbedakan = asli ACCEPT, mutasi bukan ACCEPT; lolos_berdua = keduanya ACCEPT; tertahan_berdua = keduanya bukan ACCEPT; terbalik = asli bukan ACCEPT, mutasi ACCEPT. Matriks per family ada di `paired_rute.csv`.

| himpunan | konfigurasi | family | n | terbedakan | lolos_berdua | tertahan_berdua | terbalik |
|---|---|---|---|---|---|---|---|
| S0 | A | semua | 34 | 1 | 2 | 31 | 0 |
| S0 | A | clause_deletion | 4 | 0 | 0 | 4 | 0 |
| S0 | A | date | 1 | 0 | 0 | 1 | 0 |
| S0 | A | negation | 14 | 0 | 1 | 13 | 0 |
| S0 | A | numeric_value | 10 | 1 | 0 | 9 | 0 |
| S0 | A | unit | 5 | 0 | 1 | 4 | 0 |
| S0 | B | semua | 34 | 1 | 25 | 8 | 0 |
| S0 | B | clause_deletion | 4 | 0 | 3 | 1 | 0 |
| S0 | B | date | 1 | 0 | 1 | 0 | 0 |
| S0 | B | negation | 14 | 1 | 9 | 4 | 0 |
| S0 | B | numeric_value | 10 | 0 | 8 | 2 | 0 |
| S0 | B | unit | 5 | 0 | 4 | 1 | 0 |
| S0 | C | semua | 34 | 2 | 3 | 29 | 0 |
| S0 | C | clause_deletion | 4 | 0 | 0 | 4 | 0 |
| S0 | C | date | 1 | 0 | 0 | 1 | 0 |
| S0 | C | negation | 14 | 0 | 1 | 13 | 0 |
| S0 | C | numeric_value | 10 | 1 | 1 | 8 | 0 |
| S0 | C | unit | 5 | 1 | 1 | 3 | 0 |
| S0 | D | semua | 34 | 4 | 1 | 29 | 0 |
| S0 | D | clause_deletion | 4 | 0 | 0 | 4 | 0 |
| S0 | D | date | 1 | 0 | 0 | 1 | 0 |
| S0 | D | negation | 14 | 1 | 0 | 13 | 0 |
| S0 | D | numeric_value | 10 | 2 | 0 | 8 | 0 |
| S0 | D | unit | 5 | 1 | 1 | 3 | 0 |
| S0 | E | semua | 34 | 5 | 0 | 29 | 0 |
| S0 | E | clause_deletion | 4 | 0 | 0 | 4 | 0 |
| S0 | E | date | 1 | 0 | 0 | 1 | 0 |
| S0 | E | negation | 14 | 1 | 0 | 13 | 0 |
| S0 | E | numeric_value | 10 | 2 | 0 | 8 | 0 |
| S0 | E | unit | 5 | 2 | 0 | 3 | 0 |
| S0 | F | semua | 34 | 0 | 0 | 34 | 0 |
| S0 | F | clause_deletion | 4 | 0 | 0 | 4 | 0 |
| S0 | F | date | 1 | 0 | 0 | 1 | 0 |
| S0 | F | negation | 14 | 0 | 0 | 14 | 0 |
| S0 | F | numeric_value | 10 | 0 | 0 | 10 | 0 |
| S0 | F | unit | 5 | 0 | 0 | 5 | 0 |
| S0 | D* | semua | 34 | 5 | 3 | 25 | 1 |
| S0 | D* | clause_deletion | 4 | 0 | 0 | 3 | 1 |
| S0 | D* | date | 1 | 0 | 0 | 1 | 0 |
| S0 | D* | negation | 14 | 2 | 0 | 12 | 0 |
| S0 | D* | numeric_value | 10 | 3 | 0 | 7 | 0 |
| S0 | D* | unit | 5 | 0 | 3 | 2 | 0 |
| S1 | A | semua | 22 | 1 | 2 | 19 | 0 |
| S1 | A | date | 1 | 0 | 0 | 1 | 0 |
| S1 | A | negation | 9 | 0 | 1 | 8 | 0 |
| S1 | A | numeric_value | 7 | 1 | 0 | 6 | 0 |
| S1 | A | unit | 5 | 0 | 1 | 4 | 0 |
| S1 | B | semua | 22 | 0 | 16 | 6 | 0 |
| S1 | B | date | 1 | 0 | 1 | 0 | 0 |
| S1 | B | negation | 9 | 0 | 6 | 3 | 0 |
| S1 | B | numeric_value | 7 | 0 | 5 | 2 | 0 |
| S1 | B | unit | 5 | 0 | 4 | 1 | 0 |
| S1 | C | semua | 22 | 2 | 3 | 17 | 0 |
| S1 | C | date | 1 | 0 | 0 | 1 | 0 |
| S1 | C | negation | 9 | 0 | 1 | 8 | 0 |
| S1 | C | numeric_value | 7 | 1 | 1 | 5 | 0 |
| S1 | C | unit | 5 | 1 | 1 | 3 | 0 |
| S1 | D | semua | 22 | 4 | 1 | 17 | 0 |
| S1 | D | date | 1 | 0 | 0 | 1 | 0 |
| S1 | D | negation | 9 | 1 | 0 | 8 | 0 |
| S1 | D | numeric_value | 7 | 2 | 0 | 5 | 0 |
| S1 | D | unit | 5 | 1 | 1 | 3 | 0 |
| S1 | E | semua | 22 | 5 | 0 | 17 | 0 |
| S1 | E | date | 1 | 0 | 0 | 1 | 0 |
| S1 | E | negation | 9 | 1 | 0 | 8 | 0 |
| S1 | E | numeric_value | 7 | 2 | 0 | 5 | 0 |
| S1 | E | unit | 5 | 2 | 0 | 3 | 0 |
| S1 | F | semua | 22 | 0 | 0 | 22 | 0 |
| S1 | F | date | 1 | 0 | 0 | 1 | 0 |
| S1 | F | negation | 9 | 0 | 0 | 9 | 0 |
| S1 | F | numeric_value | 7 | 0 | 0 | 7 | 0 |
| S1 | F | unit | 5 | 0 | 0 | 5 | 0 |
| S1 | D* | semua | 22 | 5 | 3 | 14 | 0 |
| S1 | D* | date | 1 | 0 | 0 | 1 | 0 |
| S1 | D* | negation | 9 | 2 | 0 | 7 | 0 |
| S1 | D* | numeric_value | 7 | 3 | 0 | 4 | 0 |
| S1 | D* | unit | 5 | 0 | 3 | 2 | 0 |
| S2 | A | semua | 13 | 1 | 2 | 10 | 0 |
| S2 | A | date | 1 | 0 | 0 | 1 | 0 |
| S2 | A | negation | 5 | 0 | 1 | 4 | 0 |
| S2 | A | numeric_value | 4 | 1 | 0 | 3 | 0 |
| S2 | A | unit | 3 | 0 | 1 | 2 | 0 |
| S2 | B | semua | 13 | 0 | 13 | 0 | 0 |
| S2 | B | date | 1 | 0 | 1 | 0 | 0 |
| S2 | B | negation | 5 | 0 | 5 | 0 | 0 |
| S2 | B | numeric_value | 4 | 0 | 4 | 0 | 0 |
| S2 | B | unit | 3 | 0 | 3 | 0 | 0 |
| S2 | C | semua | 13 | 2 | 3 | 8 | 0 |
| S2 | C | date | 1 | 0 | 0 | 1 | 0 |
| S2 | C | negation | 5 | 0 | 1 | 4 | 0 |
| S2 | C | numeric_value | 4 | 1 | 1 | 2 | 0 |
| S2 | C | unit | 3 | 1 | 1 | 1 | 0 |
| S2 | D | semua | 13 | 4 | 1 | 8 | 0 |
| S2 | D | date | 1 | 0 | 0 | 1 | 0 |
| S2 | D | negation | 5 | 1 | 0 | 4 | 0 |
| S2 | D | numeric_value | 4 | 2 | 0 | 2 | 0 |
| S2 | D | unit | 3 | 1 | 1 | 1 | 0 |
| S2 | E | semua | 13 | 5 | 0 | 8 | 0 |
| S2 | E | date | 1 | 0 | 0 | 1 | 0 |
| S2 | E | negation | 5 | 1 | 0 | 4 | 0 |
| S2 | E | numeric_value | 4 | 2 | 0 | 2 | 0 |
| S2 | E | unit | 3 | 2 | 0 | 1 | 0 |
| S2 | F | semua | 13 | 0 | 0 | 13 | 0 |
| S2 | F | date | 1 | 0 | 0 | 1 | 0 |
| S2 | F | negation | 5 | 0 | 0 | 5 | 0 |
| S2 | F | numeric_value | 4 | 0 | 0 | 4 | 0 |
| S2 | F | unit | 3 | 0 | 0 | 3 | 0 |
| S2 | D* | semua | 13 | 4 | 2 | 7 | 0 |
| S2 | D* | date | 1 | 0 | 0 | 1 | 0 |
| S2 | D* | negation | 5 | 2 | 0 | 3 | 0 |
| S2 | D* | numeric_value | 4 | 2 | 0 | 2 | 0 |
| S2 | D* | unit | 3 | 0 | 2 | 1 | 0 |
| PV | A | semua | 23 | 1 | 2 | 20 | 0 |
| PV | A | date | 1 | 0 | 0 | 1 | 0 |
| PV | A | negation | 9 | 0 | 1 | 8 | 0 |
| PV | A | numeric_value | 8 | 1 | 0 | 7 | 0 |
| PV | A | unit | 5 | 0 | 1 | 4 | 0 |
| PV | B | semua | 23 | 0 | 17 | 6 | 0 |
| PV | B | date | 1 | 0 | 1 | 0 | 0 |
| PV | B | negation | 9 | 0 | 6 | 3 | 0 |
| PV | B | numeric_value | 8 | 0 | 6 | 2 | 0 |
| PV | B | unit | 5 | 0 | 4 | 1 | 0 |
| PV | C | semua | 23 | 2 | 3 | 18 | 0 |
| PV | C | date | 1 | 0 | 0 | 1 | 0 |
| PV | C | negation | 9 | 0 | 1 | 8 | 0 |
| PV | C | numeric_value | 8 | 1 | 1 | 6 | 0 |
| PV | C | unit | 5 | 1 | 1 | 3 | 0 |
| PV | D | semua | 23 | 4 | 1 | 18 | 0 |
| PV | D | date | 1 | 0 | 0 | 1 | 0 |
| PV | D | negation | 9 | 1 | 0 | 8 | 0 |
| PV | D | numeric_value | 8 | 2 | 0 | 6 | 0 |
| PV | D | unit | 5 | 1 | 1 | 3 | 0 |
| PV | E | semua | 23 | 5 | 0 | 18 | 0 |
| PV | E | date | 1 | 0 | 0 | 1 | 0 |
| PV | E | negation | 9 | 1 | 0 | 8 | 0 |
| PV | E | numeric_value | 8 | 2 | 0 | 6 | 0 |
| PV | E | unit | 5 | 2 | 0 | 3 | 0 |
| PV | F | semua | 23 | 0 | 0 | 23 | 0 |
| PV | F | date | 1 | 0 | 0 | 1 | 0 |
| PV | F | negation | 9 | 0 | 0 | 9 | 0 |
| PV | F | numeric_value | 8 | 0 | 0 | 8 | 0 |
| PV | F | unit | 5 | 0 | 0 | 5 | 0 |
| PV | D* | semua | 23 | 5 | 3 | 15 | 0 |
| PV | D* | date | 1 | 0 | 0 | 1 | 0 |
| PV | D* | negation | 9 | 2 | 0 | 7 | 0 |
| PV | D* | numeric_value | 8 | 3 | 0 | 5 | 0 |
| PV | D* | unit | 5 | 0 | 3 | 2 | 0 |

Matriks rute, seluruh family (baris = rute jawaban asli, kolom = rute mutasi):

| himpunan | konfigurasi | rute_asli | mutasi_ACCEPT | mutasi_REVIEW | mutasi_REJECT |
|---|---|---|---|---|---|
| S0 | A | ACCEPT | 2 | 1 | 0 |
| S0 | A | REVIEW | 0 | 22 | 0 |
| S0 | A | REJECT | 0 | 0 | 9 |
| S0 | B | ACCEPT | 25 | 1 | 0 |
| S0 | B | REVIEW | 0 | 8 | 0 |
| S0 | B | REJECT | 0 | 0 | 0 |
| S0 | C | ACCEPT | 3 | 2 | 0 |
| S0 | C | REVIEW | 0 | 22 | 0 |
| S0 | C | REJECT | 0 | 0 | 7 |
| S0 | D | ACCEPT | 1 | 2 | 2 |
| S0 | D | REVIEW | 0 | 9 | 5 |
| S0 | D | REJECT | 0 | 0 | 15 |
| S0 | E | ACCEPT | 0 | 1 | 4 |
| S0 | E | REVIEW | 0 | 6 | 8 |
| S0 | E | REJECT | 0 | 0 | 15 |
| S0 | F | ACCEPT | 0 | 0 | 0 |
| S0 | F | REVIEW | 0 | 7 | 0 |
| S0 | F | REJECT | 0 | 1 | 26 |
| S0 | D* | ACCEPT | 3 | 2 | 3 |
| S0 | D* | REVIEW | 1 | 6 | 4 |
| S0 | D* | REJECT | 0 | 0 | 15 |
| S1 | A | ACCEPT | 2 | 1 | 0 |
| S1 | A | REVIEW | 0 | 17 | 0 |
| S1 | A | REJECT | 0 | 0 | 2 |
| S1 | B | ACCEPT | 16 | 0 | 0 |
| S1 | B | REVIEW | 0 | 6 | 0 |
| S1 | B | REJECT | 0 | 0 | 0 |
| S1 | C | ACCEPT | 3 | 2 | 0 |
| S1 | C | REVIEW | 0 | 15 | 0 |
| S1 | C | REJECT | 0 | 0 | 2 |
| S1 | D | ACCEPT | 1 | 2 | 2 |
| S1 | D | REVIEW | 0 | 8 | 4 |
| S1 | D | REJECT | 0 | 0 | 5 |
| S1 | E | ACCEPT | 0 | 1 | 4 |
| S1 | E | REVIEW | 0 | 5 | 7 |
| S1 | E | REJECT | 0 | 0 | 5 |
| S1 | F | ACCEPT | 0 | 0 | 0 |
| S1 | F | REVIEW | 0 | 7 | 0 |
| S1 | F | REJECT | 0 | 0 | 15 |
| S1 | D* | ACCEPT | 3 | 2 | 3 |
| S1 | D* | REVIEW | 0 | 6 | 3 |
| S1 | D* | REJECT | 0 | 0 | 5 |
| S2 | A | ACCEPT | 2 | 1 | 0 |
| S2 | A | REVIEW | 0 | 10 | 0 |
| S2 | A | REJECT | 0 | 0 | 0 |
| S2 | B | ACCEPT | 13 | 0 | 0 |
| S2 | B | REVIEW | 0 | 0 | 0 |
| S2 | B | REJECT | 0 | 0 | 0 |
| S2 | C | ACCEPT | 3 | 2 | 0 |
| S2 | C | REVIEW | 0 | 8 | 0 |
| S2 | C | REJECT | 0 | 0 | 0 |
| S2 | D | ACCEPT | 1 | 2 | 2 |
| S2 | D | REVIEW | 0 | 4 | 2 |
| S2 | D | REJECT | 0 | 0 | 2 |
| S2 | E | ACCEPT | 0 | 1 | 4 |
| S2 | E | REVIEW | 0 | 3 | 3 |
| S2 | E | REJECT | 0 | 0 | 2 |
| S2 | F | ACCEPT | 0 | 0 | 0 |
| S2 | F | REVIEW | 0 | 5 | 0 |
| S2 | F | REJECT | 0 | 0 | 8 |
| S2 | D* | ACCEPT | 2 | 2 | 2 |
| S2 | D* | REVIEW | 0 | 3 | 2 |
| S2 | D* | REJECT | 0 | 0 | 2 |
| PV | A | ACCEPT | 2 | 1 | 0 |
| PV | A | REVIEW | 0 | 18 | 0 |
| PV | A | REJECT | 0 | 0 | 2 |
| PV | B | ACCEPT | 17 | 0 | 0 |
| PV | B | REVIEW | 0 | 6 | 0 |
| PV | B | REJECT | 0 | 0 | 0 |
| PV | C | ACCEPT | 3 | 2 | 0 |
| PV | C | REVIEW | 0 | 16 | 0 |
| PV | C | REJECT | 0 | 0 | 2 |
| PV | D | ACCEPT | 1 | 2 | 2 |
| PV | D | REVIEW | 0 | 8 | 5 |
| PV | D | REJECT | 0 | 0 | 5 |
| PV | E | ACCEPT | 0 | 1 | 4 |
| PV | E | REVIEW | 0 | 5 | 8 |
| PV | E | REJECT | 0 | 0 | 5 |
| PV | F | ACCEPT | 0 | 0 | 0 |
| PV | F | REVIEW | 0 | 7 | 0 |
| PV | F | REJECT | 0 | 0 | 16 |
| PV | D* | ACCEPT | 3 | 2 | 3 |
| PV | D* | REVIEW | 0 | 6 | 4 |
| PV | D* | REJECT | 0 | 0 | 5 |

## 3. Flag aturan per pasangan

Di bawah pelabelan validator tunggal (intra-rater agreement 55%, n=60): kehadiran flag aturan (konfigurasi D, E, dan D\*) pada jawaban asli dan mutasinya: hanya_mutasi, keduanya, hanya_asli, tidak_ada; `APA_PUN` = flag jenis apa pun.

| himpunan | konfigurasi | family | flag | hanya_mutasi | keduanya | hanya_asli | tidak_ada |
|---|---|---|---|---|---|---|---|
| S0 | D | semua | APA_PUN | 8 | 15 | 0 | 11 |
| S0 | D | semua | NEGATION_MISMATCH | 1 | 0 | 0 | 33 |
| S0 | D | semua | UNSUPPORTED_NUMBER | 7 | 15 | 0 | 12 |
| S0 | D | clause_deletion | APA_PUN | 0 | 3 | 0 | 1 |
| S0 | D | clause_deletion | NEGATION_MISMATCH | 0 | 0 | 0 | 4 |
| S0 | D | clause_deletion | UNSUPPORTED_NUMBER | 0 | 3 | 0 | 1 |
| S0 | D | date | APA_PUN | 1 | 0 | 0 | 0 |
| S0 | D | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| S0 | D | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| S0 | D | negation | APA_PUN | 1 | 8 | 0 | 5 |
| S0 | D | negation | NEGATION_MISMATCH | 1 | 0 | 0 | 13 |
| S0 | D | negation | UNSUPPORTED_NUMBER | 0 | 8 | 0 | 6 |
| S0 | D | numeric_value | APA_PUN | 6 | 4 | 0 | 0 |
| S0 | D | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 10 |
| S0 | D | numeric_value | UNSUPPORTED_NUMBER | 6 | 4 | 0 | 0 |
| S0 | D | unit | APA_PUN | 0 | 0 | 0 | 5 |
| S0 | D | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 5 |
| S0 | D | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 5 |
| S0 | E | semua | APA_PUN | 13 | 15 | 0 | 6 |
| S0 | E | semua | NEGATION_MISMATCH | 1 | 0 | 0 | 33 |
| S0 | E | semua | UNIT_MISMATCH | 5 | 0 | 0 | 29 |
| S0 | E | semua | UNSUPPORTED_NUMBER | 7 | 15 | 0 | 12 |
| S0 | E | clause_deletion | APA_PUN | 0 | 3 | 0 | 1 |
| S0 | E | clause_deletion | NEGATION_MISMATCH | 0 | 0 | 0 | 4 |
| S0 | E | clause_deletion | UNIT_MISMATCH | 0 | 0 | 0 | 4 |
| S0 | E | clause_deletion | UNSUPPORTED_NUMBER | 0 | 3 | 0 | 1 |
| S0 | E | date | APA_PUN | 1 | 0 | 0 | 0 |
| S0 | E | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| S0 | E | date | UNIT_MISMATCH | 0 | 0 | 0 | 1 |
| S0 | E | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| S0 | E | negation | APA_PUN | 1 | 8 | 0 | 5 |
| S0 | E | negation | NEGATION_MISMATCH | 1 | 0 | 0 | 13 |
| S0 | E | negation | UNIT_MISMATCH | 0 | 0 | 0 | 14 |
| S0 | E | negation | UNSUPPORTED_NUMBER | 0 | 8 | 0 | 6 |
| S0 | E | numeric_value | APA_PUN | 6 | 4 | 0 | 0 |
| S0 | E | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 10 |
| S0 | E | numeric_value | UNIT_MISMATCH | 0 | 0 | 0 | 10 |
| S0 | E | numeric_value | UNSUPPORTED_NUMBER | 6 | 4 | 0 | 0 |
| S0 | E | unit | APA_PUN | 5 | 0 | 0 | 0 |
| S0 | E | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 5 |
| S0 | E | unit | UNIT_MISMATCH | 5 | 0 | 0 | 0 |
| S0 | E | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 5 |
| S0 | D* | semua | APA_PUN | 9 | 15 | 0 | 10 |
| S0 | D* | semua | NEGATION_MISMATCH | 2 | 0 | 0 | 32 |
| S0 | D* | semua | UNSUPPORTED_NUMBER | 7 | 15 | 0 | 12 |
| S0 | D* | clause_deletion | APA_PUN | 0 | 3 | 0 | 1 |
| S0 | D* | clause_deletion | NEGATION_MISMATCH | 0 | 0 | 0 | 4 |
| S0 | D* | clause_deletion | UNSUPPORTED_NUMBER | 0 | 3 | 0 | 1 |
| S0 | D* | date | APA_PUN | 1 | 0 | 0 | 0 |
| S0 | D* | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| S0 | D* | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| S0 | D* | negation | APA_PUN | 2 | 8 | 0 | 4 |
| S0 | D* | negation | NEGATION_MISMATCH | 2 | 0 | 0 | 12 |
| S0 | D* | negation | UNSUPPORTED_NUMBER | 0 | 8 | 0 | 6 |
| S0 | D* | numeric_value | APA_PUN | 6 | 4 | 0 | 0 |
| S0 | D* | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 10 |
| S0 | D* | numeric_value | UNSUPPORTED_NUMBER | 6 | 4 | 0 | 0 |
| S0 | D* | unit | APA_PUN | 0 | 0 | 0 | 5 |
| S0 | D* | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 5 |
| S0 | D* | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 5 |
| S1 | D | semua | APA_PUN | 7 | 5 | 0 | 10 |
| S1 | D | semua | NEGATION_MISMATCH | 1 | 0 | 0 | 21 |
| S1 | D | semua | UNSUPPORTED_NUMBER | 6 | 5 | 0 | 11 |
| S1 | D | date | APA_PUN | 1 | 0 | 0 | 0 |
| S1 | D | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| S1 | D | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| S1 | D | negation | APA_PUN | 1 | 3 | 0 | 5 |
| S1 | D | negation | NEGATION_MISMATCH | 1 | 0 | 0 | 8 |
| S1 | D | negation | UNSUPPORTED_NUMBER | 0 | 3 | 0 | 6 |
| S1 | D | numeric_value | APA_PUN | 5 | 2 | 0 | 0 |
| S1 | D | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 7 |
| S1 | D | numeric_value | UNSUPPORTED_NUMBER | 5 | 2 | 0 | 0 |
| S1 | D | unit | APA_PUN | 0 | 0 | 0 | 5 |
| S1 | D | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 5 |
| S1 | D | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 5 |
| S1 | E | semua | APA_PUN | 12 | 5 | 0 | 5 |
| S1 | E | semua | NEGATION_MISMATCH | 1 | 0 | 0 | 21 |
| S1 | E | semua | UNIT_MISMATCH | 5 | 0 | 0 | 17 |
| S1 | E | semua | UNSUPPORTED_NUMBER | 6 | 5 | 0 | 11 |
| S1 | E | date | APA_PUN | 1 | 0 | 0 | 0 |
| S1 | E | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| S1 | E | date | UNIT_MISMATCH | 0 | 0 | 0 | 1 |
| S1 | E | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| S1 | E | negation | APA_PUN | 1 | 3 | 0 | 5 |
| S1 | E | negation | NEGATION_MISMATCH | 1 | 0 | 0 | 8 |
| S1 | E | negation | UNIT_MISMATCH | 0 | 0 | 0 | 9 |
| S1 | E | negation | UNSUPPORTED_NUMBER | 0 | 3 | 0 | 6 |
| S1 | E | numeric_value | APA_PUN | 5 | 2 | 0 | 0 |
| S1 | E | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 7 |
| S1 | E | numeric_value | UNIT_MISMATCH | 0 | 0 | 0 | 7 |
| S1 | E | numeric_value | UNSUPPORTED_NUMBER | 5 | 2 | 0 | 0 |
| S1 | E | unit | APA_PUN | 5 | 0 | 0 | 0 |
| S1 | E | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 5 |
| S1 | E | unit | UNIT_MISMATCH | 5 | 0 | 0 | 0 |
| S1 | E | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 5 |
| S1 | D* | semua | APA_PUN | 8 | 5 | 0 | 9 |
| S1 | D* | semua | NEGATION_MISMATCH | 2 | 0 | 0 | 20 |
| S1 | D* | semua | UNSUPPORTED_NUMBER | 6 | 5 | 0 | 11 |
| S1 | D* | date | APA_PUN | 1 | 0 | 0 | 0 |
| S1 | D* | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| S1 | D* | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| S1 | D* | negation | APA_PUN | 2 | 3 | 0 | 4 |
| S1 | D* | negation | NEGATION_MISMATCH | 2 | 0 | 0 | 7 |
| S1 | D* | negation | UNSUPPORTED_NUMBER | 0 | 3 | 0 | 6 |
| S1 | D* | numeric_value | APA_PUN | 5 | 2 | 0 | 0 |
| S1 | D* | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 7 |
| S1 | D* | numeric_value | UNSUPPORTED_NUMBER | 5 | 2 | 0 | 0 |
| S1 | D* | unit | APA_PUN | 0 | 0 | 0 | 5 |
| S1 | D* | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 5 |
| S1 | D* | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 5 |
| S2 | D | semua | APA_PUN | 5 | 2 | 0 | 6 |
| S2 | D | semua | NEGATION_MISMATCH | 1 | 0 | 0 | 12 |
| S2 | D | semua | UNSUPPORTED_NUMBER | 4 | 2 | 0 | 7 |
| S2 | D | date | APA_PUN | 1 | 0 | 0 | 0 |
| S2 | D | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| S2 | D | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| S2 | D | negation | APA_PUN | 1 | 1 | 0 | 3 |
| S2 | D | negation | NEGATION_MISMATCH | 1 | 0 | 0 | 4 |
| S2 | D | negation | UNSUPPORTED_NUMBER | 0 | 1 | 0 | 4 |
| S2 | D | numeric_value | APA_PUN | 3 | 1 | 0 | 0 |
| S2 | D | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 4 |
| S2 | D | numeric_value | UNSUPPORTED_NUMBER | 3 | 1 | 0 | 0 |
| S2 | D | unit | APA_PUN | 0 | 0 | 0 | 3 |
| S2 | D | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 3 |
| S2 | D | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 3 |
| S2 | E | semua | APA_PUN | 8 | 2 | 0 | 3 |
| S2 | E | semua | NEGATION_MISMATCH | 1 | 0 | 0 | 12 |
| S2 | E | semua | UNIT_MISMATCH | 3 | 0 | 0 | 10 |
| S2 | E | semua | UNSUPPORTED_NUMBER | 4 | 2 | 0 | 7 |
| S2 | E | date | APA_PUN | 1 | 0 | 0 | 0 |
| S2 | E | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| S2 | E | date | UNIT_MISMATCH | 0 | 0 | 0 | 1 |
| S2 | E | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| S2 | E | negation | APA_PUN | 1 | 1 | 0 | 3 |
| S2 | E | negation | NEGATION_MISMATCH | 1 | 0 | 0 | 4 |
| S2 | E | negation | UNIT_MISMATCH | 0 | 0 | 0 | 5 |
| S2 | E | negation | UNSUPPORTED_NUMBER | 0 | 1 | 0 | 4 |
| S2 | E | numeric_value | APA_PUN | 3 | 1 | 0 | 0 |
| S2 | E | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 4 |
| S2 | E | numeric_value | UNIT_MISMATCH | 0 | 0 | 0 | 4 |
| S2 | E | numeric_value | UNSUPPORTED_NUMBER | 3 | 1 | 0 | 0 |
| S2 | E | unit | APA_PUN | 3 | 0 | 0 | 0 |
| S2 | E | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 3 |
| S2 | E | unit | UNIT_MISMATCH | 3 | 0 | 0 | 0 |
| S2 | E | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 3 |
| S2 | D* | semua | APA_PUN | 6 | 2 | 0 | 5 |
| S2 | D* | semua | NEGATION_MISMATCH | 2 | 0 | 0 | 11 |
| S2 | D* | semua | UNSUPPORTED_NUMBER | 4 | 2 | 0 | 7 |
| S2 | D* | date | APA_PUN | 1 | 0 | 0 | 0 |
| S2 | D* | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| S2 | D* | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| S2 | D* | negation | APA_PUN | 2 | 1 | 0 | 2 |
| S2 | D* | negation | NEGATION_MISMATCH | 2 | 0 | 0 | 3 |
| S2 | D* | negation | UNSUPPORTED_NUMBER | 0 | 1 | 0 | 4 |
| S2 | D* | numeric_value | APA_PUN | 3 | 1 | 0 | 0 |
| S2 | D* | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 4 |
| S2 | D* | numeric_value | UNSUPPORTED_NUMBER | 3 | 1 | 0 | 0 |
| S2 | D* | unit | APA_PUN | 0 | 0 | 0 | 3 |
| S2 | D* | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 3 |
| S2 | D* | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 3 |
| PV | D | semua | APA_PUN | 8 | 5 | 0 | 10 |
| PV | D | semua | NEGATION_MISMATCH | 1 | 0 | 0 | 22 |
| PV | D | semua | UNSUPPORTED_NUMBER | 7 | 5 | 0 | 11 |
| PV | D | date | APA_PUN | 1 | 0 | 0 | 0 |
| PV | D | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| PV | D | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| PV | D | negation | APA_PUN | 1 | 3 | 0 | 5 |
| PV | D | negation | NEGATION_MISMATCH | 1 | 0 | 0 | 8 |
| PV | D | negation | UNSUPPORTED_NUMBER | 0 | 3 | 0 | 6 |
| PV | D | numeric_value | APA_PUN | 6 | 2 | 0 | 0 |
| PV | D | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 8 |
| PV | D | numeric_value | UNSUPPORTED_NUMBER | 6 | 2 | 0 | 0 |
| PV | D | unit | APA_PUN | 0 | 0 | 0 | 5 |
| PV | D | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 5 |
| PV | D | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 5 |
| PV | E | semua | APA_PUN | 13 | 5 | 0 | 5 |
| PV | E | semua | NEGATION_MISMATCH | 1 | 0 | 0 | 22 |
| PV | E | semua | UNIT_MISMATCH | 5 | 0 | 0 | 18 |
| PV | E | semua | UNSUPPORTED_NUMBER | 7 | 5 | 0 | 11 |
| PV | E | date | APA_PUN | 1 | 0 | 0 | 0 |
| PV | E | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| PV | E | date | UNIT_MISMATCH | 0 | 0 | 0 | 1 |
| PV | E | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| PV | E | negation | APA_PUN | 1 | 3 | 0 | 5 |
| PV | E | negation | NEGATION_MISMATCH | 1 | 0 | 0 | 8 |
| PV | E | negation | UNIT_MISMATCH | 0 | 0 | 0 | 9 |
| PV | E | negation | UNSUPPORTED_NUMBER | 0 | 3 | 0 | 6 |
| PV | E | numeric_value | APA_PUN | 6 | 2 | 0 | 0 |
| PV | E | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 8 |
| PV | E | numeric_value | UNIT_MISMATCH | 0 | 0 | 0 | 8 |
| PV | E | numeric_value | UNSUPPORTED_NUMBER | 6 | 2 | 0 | 0 |
| PV | E | unit | APA_PUN | 5 | 0 | 0 | 0 |
| PV | E | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 5 |
| PV | E | unit | UNIT_MISMATCH | 5 | 0 | 0 | 0 |
| PV | E | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 5 |
| PV | D* | semua | APA_PUN | 9 | 5 | 0 | 9 |
| PV | D* | semua | NEGATION_MISMATCH | 2 | 0 | 0 | 21 |
| PV | D* | semua | UNSUPPORTED_NUMBER | 7 | 5 | 0 | 11 |
| PV | D* | date | APA_PUN | 1 | 0 | 0 | 0 |
| PV | D* | date | NEGATION_MISMATCH | 0 | 0 | 0 | 1 |
| PV | D* | date | UNSUPPORTED_NUMBER | 1 | 0 | 0 | 0 |
| PV | D* | negation | APA_PUN | 2 | 3 | 0 | 4 |
| PV | D* | negation | NEGATION_MISMATCH | 2 | 0 | 0 | 7 |
| PV | D* | negation | UNSUPPORTED_NUMBER | 0 | 3 | 0 | 6 |
| PV | D* | numeric_value | APA_PUN | 6 | 2 | 0 | 0 |
| PV | D* | numeric_value | NEGATION_MISMATCH | 0 | 0 | 0 | 8 |
| PV | D* | numeric_value | UNSUPPORTED_NUMBER | 6 | 2 | 0 | 0 |
| PV | D* | unit | APA_PUN | 0 | 0 | 0 | 5 |
| PV | D* | unit | NEGATION_MISMATCH | 0 | 0 | 0 | 5 |
| PV | D* | unit | UNSUPPORTED_NUMBER | 0 | 0 | 0 | 5 |

## 4. Dekomposisi CAR

Di bawah pelabelan validator tunggal (intra-rater agreement 55%, n=60): setiap jawaban masuk tepat satu kelompok per konfigurasi. `R_LAYAK_test` = jawaban LAYAK Track R berjawab pada split test; `asli_Sx` = jawaban asli dari mutasi himpunan Sx. ditahan_aturan_saja = bukan ACCEPT, H ≥ ambang, ada flag; ditahan_ambang_saja = bukan ACCEPT, tanpa flag, H < ambang; ditahan_keduanya = ada flag dan H < ambang; `lainnya` = sisa yang tidak masuk kelompok mana pun (dilaporkan apa adanya). Rincian per jawaban ada di `paired_car_baris.csv`.

| subjek | konfigurasi | ambang | n | ACCEPT | ditahan_aturan_saja | ditahan_ambang_saja | ditahan_keduanya | lainnya |
|---|---|---|---|---|---|---|---|---|
| R_LAYAK_test | C | 0,8500 | 57 | 6 | 0 | 51 | 0 | 0 |
| R_LAYAK_test | D | 0,8500 | 57 | 5 | 1 | 28 | 23 | 0 |
| R_LAYAK_test | E | 0,8500 | 57 | 5 | 1 | 28 | 23 | 0 |
| R_LAYAK_test | D* | 0,7800 | 57 | 17 | 4 | 16 | 20 | 0 |
| asli_S0 | C | 0,8500 | 19 | 3 | 0 | 16 | 0 | 0 |
| asli_S0 | D | 0,8500 | 19 | 3 | 0 | 8 | 8 | 0 |
| asli_S0 | E | 0,8500 | 19 | 3 | 0 | 8 | 8 | 0 |
| asli_S0 | D* | 0,7800 | 19 | 5 | 1 | 6 | 7 | 0 |
| asli_S1 | C | 0,8500 | 14 | 3 | 0 | 11 | 0 | 0 |
| asli_S1 | D | 0,8500 | 14 | 3 | 0 | 8 | 3 | 0 |
| asli_S1 | E | 0,8500 | 14 | 3 | 0 | 8 | 3 | 0 |
| asli_S1 | D* | 0,7800 | 14 | 5 | 0 | 6 | 3 | 0 |
| asli_S2 | C | 0,8500 | 8 | 3 | 0 | 5 | 0 | 0 |
| asli_S2 | D | 0,8500 | 8 | 3 | 0 | 4 | 1 | 0 |
| asli_S2 | E | 0,8500 | 8 | 3 | 0 | 4 | 1 | 0 |
| asli_S2 | D* | 0,7800 | 8 | 4 | 0 | 3 | 1 | 0 |
| asli_PV | C | 0,8500 | 14 | 3 | 0 | 11 | 0 | 0 |
| asli_PV | D | 0,8500 | 14 | 3 | 0 | 8 | 3 | 0 |
| asli_PV | E | 0,8500 | 14 | 3 | 0 | 8 | 3 | 0 |
| asli_PV | D* | 0,7800 | 14 | 5 | 0 | 6 | 3 | 0 |

## Lampiran. Skor pada seluruh pasangan (validation dan test)

Di bawah pelabelan validator tunggal (intra-rater agreement 55%, n=60): pembanding deskriptif atas seluruh pasangan mutasi dan jawaban asli; bukan himpunan analisis.

| himpunan | skor | n | delta_lebih_rendah | seri | delta_lebih_tinggi | median_delta | rerata_delta | proporsi_terurut_benar | ci95_bawah | ci95_atas | n_klaster | catatan |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| semua_64 | L | 64 | 54 | 6 | 4 | -0,0131 | -0,0195 | 0,8906 | 0,8162 | 0,9524 | 37 |  |
| semua_64 | S | 64 | 55 | 3 | 6 | -0,0076 | -0,0101 | 0,8828 | 0,8134 | 0,9478 | 37 |  |
| semua_64 | bert_f1 | 64 | 45 | 0 | 19 | -0,0017 | -0,0004 | 0,7031 | 0,5758 | 0,8226 | 37 |  |
| semua_64 | H_C | 64 | 59 | 1 | 4 | -0,0125 | -0,0171 | 0,9297 | 0,8651 | 0,9833 | 37 |  |
| semua_64 | H_D | 64 | 59 | 1 | 4 | -0,0125 | -0,0171 | 0,9297 | 0,8651 | 0,9833 | 37 |  |
