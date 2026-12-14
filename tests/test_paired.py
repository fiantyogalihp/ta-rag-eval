"""Uji analisis berpasangan pasca-uji. Data sintetis HANYA di memori/tmp_path (tidak pernah di data/); angka di sini bukan hasil penelitian."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from ta_rag import metrics as M, paired as P  # noqa: E402

PREFIX = "Di bawah pelabelan validator tunggal (intra-rater agreement 55%, n=60): "
U, N = "UNSUPPORTED_NUMBER", "NEGATION_MISMATCH"
THR = {"C": 0.85, "D": 0.85, "E": 0.85, "D*": 0.78}


def row(aid, case="Q1", split="test", track="R", label="LAYAK", kind="answerable", L=0.5, S=0.5, bert=0.5, unsup="", **cfg):
    """Baris per_case.csv sintetis (semua nilai teks, seperti keluaran csv). cfg: nama konfigurasi ('Ds' = D*) -> (rute, H, flags); bawaan REVIEW, 0,5, tanpa flag."""
    r = {"answer_id": aid, "case_id": case, "track": track, "label": label, "split": split, "kind": kind, "L": str(L), "S": str(S), "bert_f1": str(bert), "unsupported_numbers": unsup}
    for c in P.ROUTE_CONFIGS:
        route, H, flags = cfg.get(c.replace("*", "s"), ("REVIEW", 0.5, ""))
        r |= {f"route_{c}": route, f"H_{c}": str(H), f"flags_{c}": flags}
    return r


def mut(aid, frm, fam, case="Q1"):
    return {"answer_id": aid, "mutated_from_answer_id": frm, "mutation_family": fam, "case_id": case}


def pair(case, fam, asli, mutasi):
    return {"case_id": case, "family": fam, "asli": asli, "mutasi": mutasi}


def selection(**thr):
    return {"configs": {c: {"params": {"accept": thr.get(c.replace("*", "s"), 0.85)}} for c in P.ROUTE_CONFIGS}}


def world():
    """Q1, Q2, Q4, Q5 di test; Q3 di validation. Mutasi: M1:Q1, M3:Q1 (dari run1:Q1), M2:Q1 (dari run2:Q1), M1:Q2 di test; M1:Q3 di validation. Δ L = -0,125 di semua pasangan."""
    rows = [row("run1:Q1", "Q1", D=("ACCEPT", 0.9, "")), row("run2:Q1", "Q1", unsup="16.000", D=("REJECT", 0.9, U)), row("run1:Q2", "Q2", D=("REVIEW", 0.6, "")),
            row("run1:Q3", "Q3", split="validation"), row("run1:Q4", "Q4", label="TIDAK_LAYAK"), row("run1:Q5", "Q5", kind="probe")]
    muts = [("M1:Q1", "run1:Q1", "numeric_value", "Q1", ("REJECT", 0.9, U)), ("M2:Q1", "run2:Q1", "negation", "Q1", ("REJECT", 0.9, U)), ("M3:Q1", "run1:Q1", "unit", "Q1", ("ACCEPT", 0.9, "")),
            ("M1:Q2", "run1:Q2", "unit", "Q2", ("REJECT", 0.3, U)), ("M1:Q3", "run1:Q3", "negation", "Q3", ("REVIEW", 0.5, ""))]
    by = {r["answer_id"]: r for r in rows}
    rows += [row(a, c, split=by[f]["split"], track="M", label="TIDAK_LAYAK", L=0.375, D=d) for a, f, _, c, d in muts]
    return rows, [mut(a, f, fam, c) for a, f, fam, c, _ in muts], {r["answer_id"]: r["split"] for r in rows}


def lpairs(*xs):
    """Satu pasangan per elemen (L asli, L mutasi); tiap pasangan satu pertanyaan."""
    return [pair(f"Q{i}", "f", row(f"a{i}", L=a), row(f"m{i}", L=m)) for i, (a, m) in enumerate(xs)]


def test_load_pairs_joins_each_mutant_to_its_original_and_filters_by_split():
    rows = [row("run1:Q1"), row("M1:Q1", track="M"), row("run1:Q2", "Q2", split="validation"), row("M1:Q2", "Q2", split="validation", track="M")]
    muts = [mut("M1:Q1", "run1:Q1", "numeric_value"), mut("M1:Q2", "run1:Q2", "negation", "Q2")]
    allp = P.load_pairs(rows, muts)
    assert [(p["case_id"], p["family"], p["asli"]["answer_id"], p["mutasi"]["answer_id"]) for p in allp] == [("Q1", "numeric_value", "run1:Q1", "M1:Q1"), ("Q2", "negation", "run1:Q2", "M1:Q2")]
    assert [p["mutasi"]["answer_id"] for p in P.load_pairs(rows, muts, split="test")] == ["M1:Q1"]
    assert [p["mutasi"]["answer_id"] for p in P.load_pairs(rows, muts, split="validation")] == ["M1:Q2"]
    assert P.load_pairs(rows, muts, split="test")[0]["asli"] is rows[0]  # baris utuh, bukan ringkasan


def test_load_pairs_raises_when_original_or_mutant_row_is_missing():
    with pytest.raises(ValueError, match="run1:Q9"):
        P.load_pairs([row("M1:Q1", track="M")], [mut("M1:Q1", "run1:Q9", "unit")])
    with pytest.raises(ValueError, match="M1:Q1"):
        P.load_pairs([row("run1:Q1")], [mut("M1:Q1", "run1:Q1", "unit")])
    with pytest.raises(ValueError, match="run1:Q9"):  # galat tetap dilempar walau mutasi itu akan tersaring oleh split
        P.load_pairs([row("M1:Q1", track="M", split="validation")], [mut("M1:Q1", "run1:Q9", "unit")], split="test")


@pytest.mark.parametrize("split", [None, "test", "validation"])
def test_load_pairs_raises_on_cross_split_pair(split):
    rows = [row("run1:Q1", split="validation"), row("M1:Q1", track="M", split="test")]
    with pytest.raises(ValueError, match="berbeda split"):
        P.load_pairs(rows, [mut("M1:Q1", "run1:Q1", "unit")], split=split)


def test_score_pairs_counts_delta_signs_and_exact_ties_with_median_and_mean():
    # asli -> mutasi: turun 0,25 | seri | naik 0,25 | seri (teks berbeda, nilai sama) | turun 0,125
    s = P.score_pairs(lpairs((0.5, 0.25), (0.5, 0.5), (0.5, 0.75), ("0.50", "0.5"), (0.5, 0.375)), keys=("L",))["L"]
    assert (s["n"], s["n_lower"], s["n_tie"], s["n_higher"]) == (5, 2, 2, 1)
    assert s["median_delta"] == 0 and s["mean_delta"] == pytest.approx(-0.125 / 5)


def test_score_pairs_tie_is_exact_not_approximate():
    s = P.score_pairs(lpairs(("0.30000000000000004", "0.3")), keys=("L",))["L"]  # 0,1 + 0,2 vs 0,3 berbeda 5e-17: bukan seri
    assert (s["n_tie"], s["n_lower"]) == (0, 1)


def test_score_pairs_default_keys_read_each_column_as_parsed_float():
    a = row("a", L=0.5, S=0.5, bert=0.5, C=("REVIEW", 0.5, ""), D=("REVIEW", 0.5, ""))
    m = row("m", L=0.25, S=0.75, bert=0.5, C=("REVIEW", 0.25, ""), D=("REJECT", 0.75, ""))
    out = P.score_pairs([pair("Q1", "f", a, m)])
    assert list(out) == ["L", "S", "bert_f1", "H_C", "H_D"]
    assert (out["L"]["n_lower"], out["S"]["n_higher"], out["bert_f1"]["n_tie"], out["H_C"]["n_lower"], out["H_D"]["n_higher"]) == (1, 1, 1, 1, 1)


def test_ordered_share_gives_ties_half_weight_and_ci_is_cluster_bootstrap():
    sh = P.score_pairs(lpairs((0.5, 0.25), (0.5, 0.0), (0.5, 0.5), (0.5, 0.75)), keys=("L",))["L"]["share_ordered"]  # Δ: <0, <0, seri, >0
    assert sh["point"] == pytest.approx((1 + 1 + 0.5 + 0) / 4) and sh["n_clusters"] == 4
    ref = M.cluster_bootstrap_ci([(f"Q{i}", v) for i, v in enumerate((1.0, 1.0, 0.5, 0.0))], n_boot=2000, seed=20261104, level=0.95)
    assert (sh["lo"], sh["hi"]) == (ref["lo"], ref["hi"]) and sh["lo"] <= sh["point"] <= sh["hi"]


def test_ordered_share_clusters_by_case_id_not_by_pair():
    ps = lpairs((0.5, 0.25), (0.5, 0.25), (0.5, 0.75))
    for p, c in zip(ps, ("QA", "QA", "QB")):
        p["case_id"] = c
    sh = P.score_pairs(ps, keys=("L",))["L"]["share_ordered"]
    assert (sh["n"], sh["n_clusters"]) == (3, 2) and sh["lo"] is not None


def test_ordered_share_is_undefined_without_pairs_and_has_no_ci_with_one_cluster():
    empty = P.score_pairs([], keys=("L",))["L"]
    assert empty["n"] == 0 and empty["median_delta"] is None and empty["share_ordered"]["defined"] is False and empty["share_ordered"]["point"] is None
    ps = lpairs((0.5, 0.25), (0.5, 0.75))
    ps[1]["case_id"] = ps[0]["case_id"]
    sh = P.score_pairs(ps, keys=("L",))["L"]["share_ordered"]
    assert sh["point"] == 0.5 and sh["lo"] is None and sh["hi"] is None and sh["n_clusters"] == 1


def rp(case, fam, o, m, cfg="D"):
    return pair(case, fam, row("a", **{cfg: (o, 0.5, "")}), row("m", **{cfg: (m, 0.5, "")}))


def test_route_pairs_four_categories_and_matrix_overall_and_per_family():
    ps = [rp("Q1", "X", "ACCEPT", "REVIEW"), rp("Q2", "X", "ACCEPT", "ACCEPT"), rp("Q3", "Y", "REVIEW", "REJECT"), rp("Q4", "Y", "REJECT", "ACCEPT"),
          rp("Q5", "Y", "REVIEW", "ACCEPT"), rp("Q6", "Y", "ACCEPT", "REJECT")]
    d = P.route_pairs(ps, configs=("D",))["D"]
    assert d["semua"]["kategori"] == {"terbedakan": 2, "lolos_berdua": 1, "tertahan_berdua": 1, "terbalik": 2}
    assert d["X"]["kategori"] == {"terbedakan": 1, "lolos_berdua": 1, "tertahan_berdua": 0, "terbalik": 0}
    assert d["Y"]["kategori"] == {"terbedakan": 1, "lolos_berdua": 0, "tertahan_berdua": 1, "terbalik": 2}
    mx = d["semua"]["matriks"]  # baris = rute asli, kolom = rute mutasi
    assert mx["ACCEPT"] == {"ACCEPT": 1, "REVIEW": 1, "REJECT": 1} and mx["REVIEW"] == {"ACCEPT": 1, "REVIEW": 0, "REJECT": 1} and mx["REJECT"] == {"ACCEPT": 1, "REVIEW": 0, "REJECT": 0}
    assert d["Y"]["matriks"]["REVIEW"] == {"ACCEPT": 1, "REVIEW": 0, "REJECT": 1}
    assert [d[g]["n"] for g in ("semua", "X", "Y")] == [6, 2, 4]


def test_route_pairs_reads_each_configs_own_column_and_rejects_unknown_routes():
    p = pair("Q1", "X", row("a", D=("ACCEPT", 0.5, ""), Ds=("REVIEW", 0.5, "")), row("m", D=("REVIEW", 0.5, ""), Ds=("REVIEW", 0.5, "")))
    out = P.route_pairs([p])
    assert list(out) == list(P.ROUTE_CONFIGS)
    assert out["D"]["semua"]["kategori"]["terbedakan"] == 1 and out["D*"]["semua"]["kategori"]["tertahan_berdua"] == 1
    with pytest.raises(ValueError, match="rute tak dikenal"):
        P.route_pairs([rp("Q1", "X", "ACCEPTED", "REVIEW")], configs=("D",))


def fp(case, fam, a, m):
    return pair(case, fam, row("a", D=("REVIEW", 0.5, a)), row("m", D=("REVIEW", 0.5, m)))


def test_flag_pairs_counts_mutant_only_both_original_only_neither_overall_per_family_and_per_type():
    ps = [fp("Q1", "X", "", U), fp("Q2", "X", U, U), fp("Q3", "Y", N, ""), fp("Q4", "Y", "", ""), fp("Q5", "Y", N, f"{U};{N}")]
    d = P.flag_pairs(ps, configs=("D",))["D"]
    cnt = lambda g, f: tuple(d[g][f][k] for k in P.FLAG_KAT)  # (hanya_mutasi, keduanya, hanya_asli, tidak_ada)
    assert P.FLAG_KAT == ("hanya_mutasi", "keduanya", "hanya_asli", "tidak_ada")
    assert cnt("semua", "APA_PUN") == (1, 2, 1, 1)
    assert cnt("semua", U) == (2, 1, 0, 2) and cnt("semua", N) == (0, 1, 1, 3)
    assert cnt("X", "APA_PUN") == (1, 1, 0, 0) and cnt("Y", "APA_PUN") == (0, 1, 1, 1)
    assert set(d["semua"]) == {"APA_PUN", U, N}
    assert list(P.flag_pairs(ps)) == ["D", "E", "D*"]


def test_car_decomposition_puts_every_row_in_exactly_one_bucket_including_lainnya():
    cases = {  # (D rute, H, flags) -> kelompok yang diharapkan
        "r1": (("ACCEPT", 0.9, ""), "ACCEPT"),
        "r2": (("REJECT", 0.9, U), "ditahan_aturan_saja"),
        "r3": (("REVIEW", 0.6, ""), "ditahan_ambang_saja"),
        "r4": (("REJECT", 0.3, U), "ditahan_keduanya"),
        "r5": (("REVIEW", 0.9, ""), "lainnya"),  # ditahan tanpa flag padahal H >= ambang
        "r6": (("ACCEPT", 0.9, U), "lainnya"),  # ACCEPT berflag
        "r7": (("REVIEW", 0.85, N), "ditahan_aturan_saja"),  # H == ambang dihitung >=
        "r8": (("REVIEW", 0.8499, N), "ditahan_keduanya"),
    }
    out = P.car_decomposition([row(k, D=v[0]) for k, v in cases.items()], THR, configs=("D",))
    assert out["n"] == 8 and [r["bucket_D"] for r in out["baris"]] == [v[1] for v in cases.values()]
    assert out["konfigurasi"]["D"] == {"ACCEPT": 1, "ditahan_aturan_saja": 2, "ditahan_ambang_saja": 1, "ditahan_keduanya": 2, "lainnya": 2}
    assert sum(out["konfigurasi"]["D"].values()) == out["n"]


def test_car_decomposition_uses_each_configs_own_threshold_and_keeps_unsupported_numbers_per_row():
    r = row("r1", unsup="16.000;8", D=("REVIEW", 0.8, N), Ds=("REVIEW", 0.8, N))
    out = P.car_decomposition([r, row("r2")], {"D": 0.85, "D*": 0.78}, configs=("D", "D*"))
    assert (out["baris"][0]["bucket_D"], out["baris"][0]["bucket_D*"]) == ("ditahan_keduanya", "ditahan_aturan_saja")  # H 0,8: di bawah 0,85, di atas 0,78
    assert out["ambang"] == {"D": 0.85, "D*": 0.78}
    assert [x["unsupported_numbers"] for x in out["baris"]] == ["16.000;8", ""] and out["baris"][0]["case_id"] == "Q1"
    with pytest.raises(KeyError):  # tanpa ambang bawaan
        P.car_decomposition([r], {"D": 0.85}, configs=("D", "D*"))


def test_thresholds_are_read_from_selection_not_hard_coded():
    assert P.thresholds_from(selection(C=0.61, D=0.72, E=0.83, Ds=0.64)) == {"C": 0.61, "D": 0.72, "E": 0.83, "D*": 0.64}


def test_analyze_builds_s0_from_test_mutants_and_restricts_extra_sets_to_their_pairs_and_originals():
    rows, muts, splits = world()
    res = P.analyze(rows, muts, splits, selection(C=0.55, D=0.7, E=0.8, Ds=0.65), sets={"S1": ["M1:Q1", "M3:Q1"], "S2": ["M1:Q2"]})
    h = res["himpunan"]
    assert res["status"] == "PASCA_UJI_DESKRIPTIF" and list(h) == ["S0", "S1", "S2"] and res["ambang"] == {"C": 0.55, "D": 0.7, "E": 0.8, "D*": 0.65}
    assert (h["S0"]["n_mutasi"], h["S0"]["n_asli"], h["S0"]["n_klaster"]) == (4, 3, 2)  # M1:Q3 (validation) tidak ikut; run1:Q1 dipakai dua mutasi, dihitung sekali
    assert (h["S1"]["n_mutasi"], h["S1"]["n_asli"], h["S1"]["n_klaster"]) == (2, 1, 1)
    assert [r["answer_id"] for r in h["S1"]["car_asli"]["baris"]] == ["run1:Q1"] and h["S2"]["rute"]["D"]["semua"]["n"] == 1
    assert h["S0"]["rute"]["D"]["semua"]["kategori"] == {"terbedakan": 1, "lolos_berdua": 1, "tertahan_berdua": 2, "terbalik": 0}
    assert h["S1"]["rute"]["D"]["semua"]["kategori"] == {"terbedakan": 1, "lolos_berdua": 1, "tertahan_berdua": 0, "terbalik": 0}
    assert h["S0"]["skor"]["L"]["n"] == 4 and h["S0"]["skor"]["L"]["median_delta"] == -0.125
    assert res["skor_semua_pasangan"]["L"]["n"] == 5  # suplemen memuat semua pasangan, termasuk validation
    assert res["car_R"]["n"] == 3 and {r["answer_id"] for r in res["car_R"]["baris"]} == {"run1:Q1", "run2:Q1", "run1:Q2"}  # bukan validation, TIDAK_LAYAK, atau probe


def test_analyze_car_buckets_follow_the_threshold_in_selection():
    rows, muts, splits = world()
    car = lambda **t: P.analyze(rows, muts, splits, selection(**t))["car_R"]["konfigurasi"]["D"]
    assert car(D=0.7) == {"ACCEPT": 1, "ditahan_aturan_saja": 1, "ditahan_ambang_saja": 1, "ditahan_keduanya": 0, "lainnya": 0}
    assert car(D=0.5) == {"ACCEPT": 1, "ditahan_aturan_saja": 1, "ditahan_ambang_saja": 0, "ditahan_keduanya": 0, "lainnya": 1}  # run1:Q2: H 0,6 >= 0,5 tanpa flag tetapi REVIEW


def test_analyze_rejects_sets_outside_s0_reserved_name_and_split_mismatch():
    rows, muts, splits = world()
    for ids in (["M1:Q3"], ["M9:Q9"]):  # mutasi split validation; mutasi tak dikenal
        with pytest.raises(ValueError, match="di luar S0"):
            P.analyze(rows, muts, splits, selection(), sets={"S1": ids})
    with pytest.raises(ValueError, match="dicadangkan"):
        P.analyze(rows, muts, splits, selection(), sets={"S0": ["M1:Q1"]})
    with pytest.raises(ValueError, match="splits.json"):
        P.analyze(rows, muts, {**splits, "M1:Q1": "validation"}, selection())


def test_analyze_handles_an_empty_set_without_inventing_numbers():
    rows, muts, splits = world()
    res = P.analyze(rows, muts, splits, selection(), sets={"S1": []})
    e = res["himpunan"]["S1"]
    assert e["n_mutasi"] == 0 and e["skor"]["L"]["share_ordered"]["defined"] is False and e["rute"]["D"]["semua"]["n"] == 0 and e["car_asli"]["n"] == 0
    assert "tidak terdefinisi" in P.report_md(res, PREFIX)


def test_report_md_starts_every_section_with_the_prefix_and_uses_decimal_comma():
    rows, muts, splits = world()
    md = P.report_md(P.analyze(rows, muts, splits, selection(), sets={"S1": ["M1:Q1", "M3:Q1"]}), PREFIX)
    secs = md.split("\n## ")[1:]
    assert len(secs) == 5 and all(s.split("\n\n", 2)[1].startswith(PREFIX.rstrip()) for s in secs)  # judul, lalu paragraf pembuka berawalan klaim
    assert "-0,1250" in md and "-0.1250" not in md and "R_LAYAK_test" in md and "asli_S1" in md and "PASCA_UJI_DESKRIPTIF" in md


def test_write_tables_writes_one_csv_per_table_with_raw_numbers(tmp_path):
    rows, muts, splits = world()
    P.write_tables(P.analyze(rows, muts, splits, selection(), sets={"S1": ["M1:Q1", "M3:Q1"]}), tmp_path)
    got = {n: list(csv.DictReader(open(tmp_path / f"paired_{n}.csv", encoding="utf-8"))) for n in ("skor", "rute", "flag", "car", "car_baris")}
    s0 = next(r for r in got["skor"] if r["himpunan"] == "S0" and r["skor"] == "L")
    assert s0["median_delta"] == "-0.125" and s0["n"] == "4" and {r["himpunan"] for r in got["skor"]} == {"S0", "S1", "semua_64"}
    r = next(r for r in got["rute"] if (r["himpunan"], r["konfigurasi"], r["family"]) == ("S0", "D", "semua"))
    assert (r["terbedakan"], r["lolos_berdua"], r["tertahan_berdua"], r["terbalik"], r["asli_ACCEPT_mutasi_REJECT"]) == ("1", "1", "2", "0", "1")
    assert {r["subjek"] for r in got["car"]} == {"R_LAYAK_test", "asli_S0", "asli_S1"}
    assert all(sum(int(r[b]) for b in P.BUCKETS) == int(r["n"]) for r in got["car"])  # tiap jawaban tepat satu kelompok
    assert any(r["unsupported_numbers"] == "16.000" for r in got["car_baris"]) and {"himpunan", "konfigurasi", "family", "flag"} <= set(got["flag"][0])


def test_write_tables_skips_a_table_without_rows_instead_of_failing(tmp_path):
    res = P.analyze([row("run1:Q9", split="validation")], [], {"run1:Q9": "validation"}, selection())  # tanpa mutasi dan tanpa jawaban LAYAK test
    P.write_tables(res, tmp_path)
    assert (tmp_path / "paired_car.csv").exists() and not (tmp_path / "paired_car_baris.csv").exists()
    assert "tidak terdefinisi (n=0)" in P.report_md(res, PREFIX)  # data kosong: laporan tetap terbentuk, tanpa angka karangan


def test_cli_writes_report_files_from_explicit_paths(tmp_path):
    rows, muts, splits = world()
    with open(tmp_path / "per_case.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (tmp_path / "mutants.jsonl").write_text("\n".join(json.dumps(m) for m in muts) + "\n", encoding="utf-8")
    for name, obj in (("splits", splits), ("selection", selection()), ("sets", {"S1": ["M1:Q1", "M3:Q1"]})):
        (tmp_path / f"{name}.json").write_text(json.dumps(obj), encoding="utf-8")
    out = tmp_path / "out"
    args = ["--per-case", str(tmp_path / "per_case.csv"), "--mutants", str(tmp_path / "mutants.jsonl"), "--splits", str(tmp_path / "splits.json"),
            "--selection", str(tmp_path / "selection.json"), "--prefix", PREFIX, "--out-dir", str(out)]
    assert P.main(args + ["--sets-json", str(tmp_path / "sets.json")]) == 0
    for n in ("paired.md", "paired.json", "paired_skor.csv", "paired_rute.csv", "paired_flag.csv", "paired_car.csv", "paired_car_baris.csv"):
        assert (out / n).stat().st_size > 0, n
    assert list(json.loads((out / "paired.json").read_text(encoding="utf-8"))["himpunan"]) == ["S0", "S1"]
    assert (out / "paired.md").read_text(encoding="utf-8").count(PREFIX.rstrip()) == 5
    assert P.main(args) == 0 and list(json.loads((out / "paired.json").read_text(encoding="utf-8"))["himpunan"]) == ["S0"]  # --sets-json opsional
    with pytest.raises(SystemExit):  # jalur wajib eksplisit: tanpa bawaan
        P.main(["--per-case", str(tmp_path / "per_case.csv")])
