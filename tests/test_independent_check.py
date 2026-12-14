"""Pemeriksaan independen (src/ta_rag/independent_check.py): urutan butir, ekspor, latihan, halaman, impor.
Data tiruan hanya di tmp_path; isian penilai pada tes ini sintetis, bukan data penelitian."""
import csv
import hashlib
import html
import json
import random
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from ta_rag import corpus, data, labeling
from ta_rag import independent_check as IC
from ta_rag import relabel_page

REPO = Path(__file__).resolve().parents[1]
JS = REPO / "src" / "ta_rag" / "relabel_page.js"
NOW = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)
FROZEN = "f9ca75fcb7f7b1e84010a31754f09184795d343a92ac8e9448ca8ce237b7797e"
VALIDATOR = "Nama Validator Satu"
CRIT = "# Kriteria uji pemeriksaan independen\n\nIsi sintetis.\n"
PROTO = {"label_rubric": {"answerable": {"LAYAK_iff_all": ["i. klaim didukung kutipan", "ii. nilai sama"], "extra_facts_rule": "Fakta tambahan benar tidak menghukum.",
                                          "false_abstention_rule": "Abstain keliru gagal."}, "probe_not_in_corpus": {"LAYAK": "x", "TIDAK_LAYAK": "y"}}}
needs_pdftoppm = pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="pdftoppm tidak terpasang")
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node tidak terpasang")

# ------------------------------------------------------------------ data tiruan
# Split test: T01..T11, tiap kasus satu jawaban asli + satu mutasi (M1), T11 punya mutasi kedua (M2): 11 asli + 12 mutasi = 23 butir.
# Jawaban kasus T05 berbaris ganda (untuk tes jenis baris baru di dalam sel).
TEST_CASES = [f"T{k:02d}" for k in range(1, 12)]
MULTI = "\n\nCatatan: berlaku untuk semua peserta."
# Split validation: kasus -> (family, jawaban asli, jawaban mutasi, `perubahan` manifest)
VAL = {}
for _i in (1, 2, 3):
    VAL[f"V{_i:02d}"] = ("numeric_value", f"Masa berlaku kartu V{_i:02d} adalah 6 bulan sejak terbit.", f"Masa berlaku kartu V{_i:02d} adalah 12 bulan sejak terbit.", "6 bulan→ 12 bulan")
for _i in (4, 5, 6):
    VAL[f"V{_i:02d}"] = ("unit", f"Denda V{_i:02d} dikenakan paling lambat 3 hari setelah jatuh tempo.", f"Denda V{_i:02d} dikenakan paling lambat 3 bulan setelah jatuh tempo.", "3 hari→ 3 bulan")
for _i in (7, 8, 9):
    VAL[f"V{_i:02d}"] = ("negation", f"Peserta V{_i:02d} wajib membayar iuran.", f"Peserta V{_i:02d} tidak wajib membayar iuran.", "wajib membayar→ tidak wajib membayar")
VAL["V10"] = ("clause_deletion", "Pembayaran V10 dilakukan tanpa denda paling lambat 14 hari.", "Pembayaran V10 dilakukan paling lambat 14 hari.", " tanpa denda→ (dihapus)")
VAL_ORIGINAL_ONLY = ["V11", "V12", "V13", "V14"]  # asli LAYAK di split validation tanpa mutasi
LAMA_BARU = {"numeric_value": ("6 bulan", "12 bulan"), "unit": ("3 hari", "3 bulan"), "negation": ("wajib membayar", "tidak wajib membayar")}


def _jl(p, rows):
    Path(p).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _key(aid, seed=IC.TRAIN_SEED):
    return labeling._key(seed, aid)


def _make_pdf(path, n_pages=3):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    for p in range(1, n_pages + 1):
        c.drawString(60, 780, f"Halaman {p} dokumen uji")
        c.showPage()
    c.save()


@pytest.fixture
def env(tmp_path, monkeypatch):
    pytest.importorskip("reportlab")
    d, out, pdfs = tmp_path / "in", tmp_path / "out", tmp_path / "pdf"
    for x in (d, out, pdfs):
        x.mkdir()
    crit = d / "kriteria.md"
    crit.write_text(CRIT, encoding="utf-8")
    monkeypatch.setattr(IC, "CRITERIA_SHA256", _sha(crit))
    _make_pdf(pdfs / "A.pdf")
    sha = corpus.sha256_file(pdfs / "A.pdf")
    ns = SimpleNamespace(d=d, out=out, pdfs=pdfs, crit=crit, mutants=d / "mutants.jsonl", labels=d / "labels_all.jsonl", splits=d / "splits.json",
                         manifest=d / "manifest.csv", cases=d / "cases.jsonl", protocol=d / "protocol.json", sha=sha)
    cases, labels, mutants, splits, man = [], [], [], {}, []

    def add_case(cid, page):
        cases.append({"case_id": cid, "question": f"Pertanyaan {cid} <b>?", "kind": "answerable", "source_quote": f"Kutipan {cid} & jangkar", "source_file": "A.pdf",
                      "source_page": page, "source_pdf_sha256": sha})

    def add_orig(cid, answer, split):
        labels.append({"answer_id": f"run1:{cid}", "case_id": cid, "label": "LAYAK", "kind": "answerable", "origin": "natural", "validator": VALIDATOR, "answer": answer})
        splits[f"run1:{cid}"] = split

    def add_mut(cid, slot, fam, answer, split, perubahan, aksi="GANTI_ANGKA/SATUAN"):
        rec = {"answer_id": f"M{slot}:{cid}", "case_id": cid, "mutated_from_answer_id": f"run1:{cid}", "mutation_family": fam, "pair_id": f"P{slot}:{cid}",
               "answer": answer, "label": "TIDAK_LAYAK", "kind": "answerable", "origin": "mutation", "validator": VALIDATOR}
        mutants.append(rec)
        labels.append(dict(rec))
        splits[rec["answer_id"]] = split
        man.append([len(man) + 1, cid, slot, fam, aksi, perubahan, "-", "hlm. 1"])

    for k, cid in enumerate(TEST_CASES, 1):
        tail = MULTI if cid == "T05" else ""
        add_case(cid, k % 3 + 1)
        add_orig(cid, f"Iuran peserta {cid} sebesar Rp{k}.000,00 per bulan.{tail}", "test")
        add_mut(cid, 1, "numeric_value", f"Iuran peserta {cid} sebesar Rp{k + 20}.000,00 per bulan.{tail}", "test", f"Rp{k}.000,00→ Rp{k + 20}.000,00")
    add_mut("T11", 2, "negation", "Iuran peserta T11 tidak sebesar Rp11.000,00 per bulan.", "test", "sebesar→ tidak sebesar", "SISIP_NEGASI")
    for k, (cid, (fam, orig, mut, per)) in enumerate(VAL.items(), 1):
        add_case(cid, k % 3 + 1)
        add_orig(cid, orig, "validation")
        add_mut(cid, 1, fam, mut, "validation", per)
    for k, cid in enumerate(VAL_ORIGINAL_ONLY, 1):
        add_case(cid, k % 3 + 1)
        add_orig(cid, f"Kartu peserta {cid} berlaku di seluruh FKTP.", "validation")
    _jl(ns.cases, cases)
    _jl(ns.mutants, mutants)
    _jl(ns.labels, labels)
    ns.splits.write_text(json.dumps(splits), encoding="utf-8")
    with open(ns.manifest, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["order", "case_id", "slot", "mutation_family", "aksi", "perubahan", "catatan", "anchor_page_opposite"])
        w.writerows(man)
    ns.protocol.write_text(json.dumps(PROTO), encoding="utf-8")

    def export(**over):
        a = dict(mutants_jsonl=ns.mutants, labels_all_jsonl=ns.labels, splits_json=ns.splits, cases_jsonl=ns.cases, protocol_json=ns.protocol,
                 criteria_md=ns.crit, out_csv=out / "sheet.csv", out_items_json=out / "items.json", now=NOW)
        a.update(over)
        return IC.export_sheet(**a)

    def training(**over):
        a = dict(mutants_jsonl=ns.mutants, labels_all_jsonl=ns.labels, splits_json=ns.splits, manifest_csv=ns.manifest, cases_jsonl=ns.cases,
                 protocol_json=ns.protocol, criteria_md=ns.crit, pdf_dir=pdfs, out_json=out / "latihan.json", out_html=out / "latihan.html", dpi=30, now=NOW)
        a.update(over)
        return IC.export_training(**a)

    ns.export, ns.training = export, training
    return ns


@pytest.fixture
def ex(env):
    env.export()
    return env


def _rewrite(path, f):
    """Baca JSONL, ganti tiap baris dengan f(baris), tulis ulang."""
    _jl(path, [f(r) for r in labeling._jsonl(path)])


def _load(env):
    return dict(mutants=labeling._jsonl(env.mutants), labels_all=labeling._jsonl(env.labels), splits=json.loads(env.splits.read_text(encoding="utf-8")),
                manifest=IC._load_manifest(env.manifest))


def _sel(env, exclude=None):
    return IC.select_training(**_load(env), exclude=exclude)


def _strip_images(s):
    return re.sub(r"data:image/png;base64,[A-Za-z0-9+/=]+", "data:IMG", s)


def _items(env):
    return json.loads((env.out / "items.json").read_text(encoding="utf-8"))


def _filled(ex, name="filled.csv", over=None, mutate=None, bom=True, nl="\r\n", tail=""):
    """Isian SINTETIS untuk tes: label berputar LAYAK/TIDAK_LAYAK/INSUFFICIENT_EVIDENCE, alasan 'alasan <butir>'; `over` {item_id: {kolom: nilai}}; `mutate` mengubah grid mentah."""
    with open(ex.out / "sheet.csv", newline="", encoding="utf-8-sig") as f:
        grid = list(csv.reader(f))
    head = grid[0]
    for n, r in enumerate(grid[1:]):
        d = dict(zip(head, r))
        d.update({"label_baru": IC.LABELS[n % 3], "alasan_bila_berbeda": f"alasan {d['item_id']}"})
        d.update((over or {}).get(d["item_id"], {}))
        r[:] = [d[c] for c in head]
    if mutate:
        mutate(grid)
    p = ex.out / name
    with open(p, "w", newline="", encoding="utf-8-sig" if bom else "utf-8") as f:
        csv.writer(f, lineterminator=nl).writerows(grid)
        f.write(tail)
    return p


def _import(ex, filled, **kw):
    a = dict(filled_csv=filled, blank_csv=ex.out / "sheet.csv", items_json=ex.out / "items.json", labels_all_jsonl=ex.labels, rater="Penilai Independen",
             ai_assistance="none", statement="Saya mengisi sendiri tanpa alat AI.", out_jsonl=ex.out / "rec.jsonl", now=NOW)
    a.update(kw)
    return IC.import_sheet(**a)


def _page(ex, **kw):
    a = dict(sheet_csv=ex.out / "sheet.csv", items_json=ex.out / "items.json", cases_jsonl=ex.cases, pdf_dir=ex.pdfs, out_html=ex.out / "p.html", dpi=30)
    a.update(kw)
    return IC.build_page(**a)


# ------------------------------------------------------------------ konstanta

def test_constants_follow_frozen_criteria():
    assert IC.CRITERIA_SHA256 == FROZEN
    p = REPO / "docs" / "kriteria_pemeriksaan_independen_20261127.md"
    if p.exists():
        assert _sha(p) == FROZEN
    assert IC.COLUMNS == list(relabel_page.REQUIRED) and IC.FILL == relabel_page.FILL
    assert IC.LABELS == tuple(data.LABELS) and (IC.MIN_GAP, IC.N_TRAIN_ORIGINALS) == (6, 2)
    assert IC.TRAIN_FAMILIES == ("numeric_value", "unit", "negation") and IC.TRAIN_SEED == "independent_check:training"
    assert IC.DOWNLOAD_NAME == "pemeriksaan_independen_isi.csv" and re.fullmatch(r"[\w.-]+\.csv", IC.DOWNLOAD_NAME)


# ------------------------------------------------------------------ order_items

def _pairs(n_cases):
    return [f"c{i}" for i in range(n_cases)] * 2  # tiap kasus dua butir


def _gaps(case_ids, perm):
    where = {}
    for k, i in enumerate(perm):
        where.setdefault(case_ids[i], []).append(k)
    return [b - a for p in where.values() for a, b in zip(sorted(p), sorted(p)[1:])]


def test_order_items_valid_deterministic_and_successive_draws():
    ids = _pairs(7)
    perm, attempt = IC.order_items(ids, FROZEN)
    assert sorted(perm) == list(range(14)) and min(_gaps(ids, perm)) >= IC.MIN_GAP
    assert IC.order_items(ids, FROZEN) == (perm, attempt) and attempt > 1  # ulang = sama; syarat ini tak terpenuhi pada percobaan pertama
    rng = random.Random(int(FROZEN, 16))
    for _ in range(attempt):  # permutasi diambil berturut-turut dari satu pembangkit
        ref = list(range(14))
        rng.shuffle(ref)
    assert perm == ref
    assert IC.order_items(ids, "ab" * 32)[0] != perm  # benih lain, urutan lain


def test_order_items_without_same_case_pairs_takes_first_draw():
    perm, attempt = IC.order_items(["a", "b", "c", "d", "e"], FROZEN)
    ref = list(range(5))
    random.Random(int(FROZEN, 16)).shuffle(ref)
    assert attempt == 1 and perm == ref


def test_order_items_accepts_gap_exactly_min_gap():
    ids = ["a", "b", "c", "d", "e", "f", "a"]  # satu-satunya susunan sah: dua butir 'a' di posisi 0 dan 6
    perm, _ = IC.order_items(ids, FROZEN, min_gap=6, max_attempts=100_000)
    assert _gaps(ids, perm) == [6]


def test_order_items_impossible_constraint_raises():
    with pytest.raises(ValueError, match="tidak ada permutasi"):
        IC.order_items(_pairs(2), FROZEN, min_gap=6, max_attempts=50)  # 4 butir tak mungkin berjarak 6


# ------------------------------------------------------------------ ekspor lembar kosong

def test_export_columns_ids_counts_and_gap(env):
    info = env.export()
    raw = (env.out / "sheet.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and raw.endswith(b"\r\n")
    rows = labeling._read_csv(env.out / "sheet.csv")
    assert list(rows[0].keys()) == IC.COLUMNS == list(relabel_page.REQUIRED)
    assert [r["item_id"] for r in rows] == [f"P{k:02d}" for k in range(1, 24)]
    assert all(r["label_baru"] == "" and r["alasan_bila_berbeda"] == "" and r["kind"] == "answerable" for r in rows)
    assert (info["n"], info["asli"], info["mutasi"]) == (23, 11, 12) and info["blank_sha256"] == _sha(env.out / "sheet.csv")
    where = {}
    for k, r in enumerate(rows):
        where.setdefault(r["case_id"], []).append(k)
    gaps = [b - a for p in where.values() for a, b in zip(p, p[1:])]
    assert len(gaps) == 12 and min(gaps) >= IC.MIN_GAP and info["min_gap_observed"] == min(gaps)  # 10 kasus berpasangan + 2 jarak dari T11 (3 butir)
    assert info["attempt"] >= 1


def test_export_row_content_matches_records_and_rubric(env):
    env.export()
    rows = labeling._read_csv(env.out / "sheet.csv")
    items = _items(env)["items"]
    by = {r["answer_id"]: r for r in labeling._jsonl(env.labels)}
    cases = {c["case_id"]: c for c in labeling._jsonl(env.cases)}
    for r in rows:
        it, case = items[r["item_id"]], cases[r["case_id"]]
        assert r["case_id"] == it["case_id"] and r["answer"] == by[it["answer_id"]]["answer"]
        assert (r["question"], r["source_quote"], r["kind"]) == (case["question"], case["source_quote"], case["kind"])
        assert r["rubric"] == labeling._rubric(PROTO, "answerable")


def test_export_order_is_permutation_of_answer_id_sorted_base(env):
    env.export()
    doc = _items(env)
    base = sorted(it["answer_id"] for it in doc["items"].values())
    case_of = {it["answer_id"]: it["case_id"] for it in doc["items"].values()}
    perm, attempt = IC.order_items([case_of[a] for a in base], IC.CRITERIA_SHA256)
    assert [it["answer_id"] for it in doc["items"].values()] == [base[i] for i in perm]
    assert doc["meta"]["order"]["attempt"] == attempt


def test_export_items_and_metadata(env):
    env.export()
    doc = _items(env)
    meta, items = doc["meta"], doc["items"]
    assert meta["split"] == "test" and meta["created_at"] == "2026-11-27T12:00:00+00:00" and "KUNCI" in meta["note"]
    assert meta["criteria"] == {"path": str(env.crit), "sha256": IC.CRITERIA_SHA256}
    paths = dict(mutants_jsonl=env.mutants, labels_all_jsonl=env.labels, splits_json=env.splits, cases_jsonl=env.cases, protocol_json=env.protocol)
    assert meta["inputs"] == {k: {"path": str(p), "sha256": _sha(p)} for k, p in paths.items()}
    o = meta["order"]
    assert o["seed"] == IC.CRITERIA_SHA256 and o["min_gap"] == IC.MIN_GAP and isinstance(o["attempt"], int) and o["base_order"] == "answer_id" and o["python"] == sys.version
    assert meta["counts"] == {"asli": 11, "mutasi": 12} and meta["blank_sha256"] == _sha(env.out / "sheet.csv")
    assert list(items) == [f"P{k:02d}" for k in range(1, 24)]
    assert all(set(v) == {"answer_id", "jenis", "case_id", "family", "initial_label", "mutated_from_answer_id"} for v in items.values())
    asli = {v["answer_id"]: v for v in items.values() if v["jenis"] == "asli"}
    for v in items.values():
        if v["jenis"] == "asli":
            assert (v["family"], v["initial_label"], v["mutated_from_answer_id"]) == (None, "LAYAK", None)
        else:
            assert v["initial_label"] == "TIDAK_LAYAK" and v["family"] and v["mutated_from_answer_id"] in asli and asli[v["mutated_from_answer_id"]]["case_id"] == v["case_id"]
    assert Counter(v["family"] for v in items.values() if v["family"]) == {"numeric_value": 11, "negation": 1}


def test_export_deterministic_across_directories(env, tmp_path):
    env.export()
    other = tmp_path / "other"
    other.mkdir()
    env.export(out_csv=other / "s.csv", out_items_json=other / "i.json")
    assert (other / "s.csv").read_bytes() == (env.out / "sheet.csv").read_bytes()
    a, b = _items(env), json.loads((other / "i.json").read_text(encoding="utf-8"))
    assert a["items"] == b["items"] and a["meta"]["order"] == b["meta"]["order"] and a["meta"]["blank_sha256"] == b["meta"]["blank_sha256"]


def test_export_sheet_has_no_answer_id_origin_or_mutation_words(env):
    env.export()
    text = (env.out / "sheet.csv").read_text(encoding="utf-8-sig")
    low = text.casefold()
    assert "mutasi" not in low and "mutation" not in low
    for it in _items(env)["items"].values():
        assert it["answer_id"] not in text
    assert not ({"answer_id", "label", "origin", "family", "jenis"} & set(labeling._read_csv(env.out / "sheet.csv")[0]))


def test_export_refuses_changed_criteria(env):
    env.crit.write_text(CRIT + "tambahan\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash beku"):
        env.export()
    assert not (env.out / "sheet.csv").exists() and not (env.out / "items.json").exists()


def test_export_refuses_overwrite(env):
    env.export()
    before = (env.out / "sheet.csv").read_bytes()
    with pytest.raises(FileExistsError):
        env.export()
    assert (env.out / "sheet.csv").read_bytes() == before
    (env.out / "sheet.csv").unlink()  # hanya berkas butir yang tersisa: tetap tidak ditimpa dan lembar tidak dibuat
    with pytest.raises(FileExistsError):
        env.export()
    assert not (env.out / "sheet.csv").exists()


def test_export_refuses_mutant_not_labelled_tidak_layak(env):
    _rewrite(env.mutants, lambda r: {**r, "label": "LAYAK"} if r["answer_id"] == "M1:T03" else r)
    with pytest.raises(ValueError, match=r"M1:T03.*bukan TIDAK_LAYAK"):
        env.export()
    assert not (env.out / "sheet.csv").exists() and not (env.out / "items.json").exists()


@pytest.mark.parametrize("what,match", [("not_answerable", "bukan answerable"), ("no_quote", "source_quote kosong"), ("no_question", "question kosong"),
                                        ("lost_case", "tidak ada di berkas kasus"), ("empty_answer", "jawaban kosong")])
def test_export_refuses_bad_cases_or_answers(env, what, match):
    if what == "empty_answer":
        _rewrite(env.mutants, lambda r: {**r, "answer": "  "} if r["answer_id"] == "M1:T03" else r)
    elif what == "lost_case":
        _jl(env.cases, [c for c in labeling._jsonl(env.cases) if c["case_id"] != "T03"])
    else:
        edit = {"not_answerable": {"kind": "not_in_corpus"}, "no_quote": {"source_quote": ""}, "no_question": {"question": " "}}[what]
        _rewrite(env.cases, lambda c: {**c, **edit} if c["case_id"] == "T03" else c)
    with pytest.raises(ValueError, match=match):
        env.export()
    assert not (env.out / "sheet.csv").exists() and not (env.out / "items.json").exists()


@pytest.mark.parametrize("leak", ["Mutasi peserta", "mutation test", "run1:T03"])
def test_export_leak_guard_removes_partial_sheet(env, leak):
    _rewrite(env.cases, lambda c: {**c, "question": f"Apa itu {leak}?"} if c["case_id"] == "T03" else c)
    with pytest.raises(ValueError, match="lembar bocor"):
        env.export()
    assert not (env.out / "sheet.csv").exists() and not (env.out / "items.json").exists()  # tidak ada sisa


def test_export_leak_guard_catches_answer_id_inside_answer(env):
    _rewrite(env.mutants, lambda r: {**r, "answer": r["answer"] + " (lihat M2:T11)"} if r["answer_id"] == "M1:T03" else r)
    with pytest.raises(ValueError, match="lembar bocor"):
        env.export()
    assert not (env.out / "sheet.csv").exists()


def test_export_fails_when_order_constraint_unsatisfiable(env, monkeypatch):
    monkeypatch.setattr(IC, "MIN_GAP", 40)  # 23 butir tak mungkin
    monkeypatch.setattr(IC, "MAX_ATTEMPTS", 30)
    with pytest.raises(ValueError, match="tidak ada permutasi"):
        env.export()
    assert not (env.out / "sheet.csv").exists() and not (env.out / "items.json").exists()


def test_export_split_argument_selects_other_split(env):
    info = env.export(split="validation", out_csv=env.out / "v.csv", out_items_json=env.out / "v.json")
    assert (info["asli"], info["mutasi"]) == (10, 10)


# ------------------------------------------------------------------ pemilihan latihan

def _family_ranking(fam):
    return sorted((f"M1:{c}" for c, v in VAL.items() if v[0] == fam), key=_key)


def _original_ranking(excluded_cases=()):
    cases = [c for c in [*VAL, *VAL_ORIGINAL_ONLY] if c not in excluded_cases]
    return sorted((f"run1:{c}" for c in cases), key=_key)


def _edit_manifest(env, case, perubahan):
    with open(env.manifest, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    for r in rows[1:]:
        if r[1] == case:
            r[5] = perubahan
    with open(env.manifest, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(rows)


def test_select_training_min_key_per_family_then_originals(env):
    sel = _sel(env)
    muts = {fam: _family_ranking(fam)[0] for fam in IC.TRAIN_FAMILIES}
    mut_cases = {a.split(":")[1] for a in muts.values()}
    origs = _original_ranking(mut_cases)[:2]
    assert sel["skipped"] == [] and sel["excluded"] == []
    items = sel["items"]
    assert [it["answer_id"] for it in items] == sorted([*muts.values(), *origs], key=lambda a: _key(a, IC.TRAIN_SEED + ":order"))  # urutan akhir menurut kunci urutan
    by = {it["answer_id"]: it for it in items}
    for fam, aid in muts.items():
        it, (lama, baru) = by[aid], LAMA_BARU[fam]
        assert it["kunci"] == "TIDAK_LAYAK" and it["jenis_contoh"] == IC.FAMILY_LABEL[fam] and it["case_id"] == aid.split(":")[1]
        assert it["penjelasan"] == f"Halaman menyatakan «{lama}»; jawaban menyatakan «{baru}». Satu fakta tidak sesuai dengan halaman, sehingga TIDAK_LAYAK."
        assert it["answer"] == VAL[it["case_id"]][2]
    for aid in origs:
        it = by[aid]
        assert (it["kunci"], it["jenis_contoh"], it["case_id"]) == ("LAYAK", "jawaban benar", aid.split(":")[1]) and it["answer"]
        assert it["penjelasan"] == "Setiap klaim yang menjawab pertanyaan didukung kutipan pada halaman jangkar, sehingga LAYAK."
        assert it["case_id"] not in mut_cases


def test_select_training_originals_precondition_is_meaningful():
    # tes di atas bermakna hanya bila ada asli milik kasus mutasi terpilih yang kuncinya lebih kecil daripada asli ke-2 yang terpilih
    muts = {_family_ranking(fam)[0].split(":")[1] for fam in IC.TRAIN_FAMILIES}
    ranking = _original_ranking()
    chosen = _original_ranking(muts)[:2]
    assert any(a.split(":")[1] in muts for a in ranking[: ranking.index(chosen[1])])


def test_select_training_skips_candidate_failing_v2_and_records_it(env):
    first = _family_ranking("unit")[0]
    _edit_manifest(env, first.split(":")[1], "3 hari→ 9 bulan")  # penggantian menurut manifest tidak menghasilkan jawaban mutasi
    sel = _sel(env)
    assert [s["answer_id"] for s in sel["skipped"]] == [first]
    assert sel["skipped"][0]["reason"].startswith("V2 TIDAK: ") and "tidak menghasilkan" in sel["skipped"][0]["reason"]
    chosen = {it["answer_id"] for it in sel["items"]}
    assert first not in chosen and _family_ranking("unit")[1] in chosen


def test_select_training_exclude_mutation_candidate_replaces_with_next_and_records_reason(env):
    first = _family_ranking("numeric_value")[0]
    sel = _sel(env, exclude={first: "  halaman tidak cocok  "})
    assert sel["excluded"] == [{"answer_id": first, "reason": "halaman tidak cocok"}]
    chosen = {it["answer_id"] for it in sel["items"]}
    assert first not in chosen and _family_ranking("numeric_value")[1] in chosen and len(chosen) == 5


def test_select_training_exclude_original_replaces_with_next_original(env):
    base = _sel(env)["items"]
    picks = [it["answer_id"] for it in base if it["kunci"] == "LAYAK"]
    sel = _sel(env, exclude={picks[0]: "kutipan terpotong"})
    assert sel["excluded"] == [{"answer_id": picks[0], "reason": "kutipan terpotong"}]
    chosen = {it["answer_id"] for it in sel["items"]}
    assert picks[0] not in chosen and picks[1] in chosen and len(chosen) == 5 and sum(it["kunci"] == "LAYAK" for it in sel["items"]) == 2


def test_select_training_rejects_unknown_exclude_id_and_empty_reason(env):
    first = _family_ranking("negation")[0]
    with pytest.raises(ValueError, match="bukan calon latihan"):
        _sel(env, exclude={"M1:TXX": "salah ketik"})
    with pytest.raises(ValueError, match="bukan calon latihan"):
        _sel(env, exclude={_family_ranking("negation")[-1]: "calon ini tak pernah dicapai"})  # urutan kunci setelah calon terpilih
    for why in ("", "   ", None):
        with pytest.raises(ValueError, match="alasan pengecualian wajib"):
            _sel(env, exclude={first: why})


def test_select_training_fails_when_family_runs_out(env):
    with pytest.raises(ValueError, match="family numeric_value"):
        _sel(env, exclude={a: "x" for a in _family_ranking("numeric_value")})


def _distractor_id(prefix):
    """Id berawalan `prefix` yang kuncinya lebih kecil daripada semua asli yang sah: bila lolos saringan ia pasti terpilih."""
    floor = min(_key(a) for a in _original_ranking())
    return next(a for a in (f"{prefix}Z{n:04d}" for n in range(100_000)) if _key(a) < floor)


@pytest.mark.parametrize("how", ["valid_control", "split_test", "label_tidak_layak", "kind_probe", "origin_mutation", "prefix_run2", "case_of_chosen_mutation"])
def test_select_training_original_filters(env, how):
    base = [it["answer_id"] for it in _sel(env)["items"]]
    aid = _distractor_id("run2:" if how == "prefix_run2" else "run1:")
    case = next(it["case_id"] for it in _sel(env)["items"] if it["jenis_contoh"] == IC.FAMILY_LABEL["unit"]) if how == "case_of_chosen_mutation" else "Z01"
    rec = {"answer_id": aid, "case_id": case, "label": "LAYAK", "kind": "answerable", "origin": "natural", "validator": VALIDATOR, "answer": "Jawaban pengecoh."}
    rec.update({"label_tidak_layak": {"label": "TIDAK_LAYAK"}, "kind_probe": {"kind": "not_in_corpus"}, "origin_mutation": {"origin": "mutation"}}.get(how, {}))
    d = _load(env)
    d["labels_all"].append(rec)
    d["splits"][aid] = "test" if how == "split_test" else "validation"
    ids = [it["answer_id"] for it in IC.select_training(**d)["items"]]
    if how == "valid_control":  # kontrol: pengecoh yang sah dengan kunci terkecil memang terpilih, jadi pengecoh yang dilanggar-satu-saringan bermakna
        assert aid in ids and len(ids) == 5
    else:
        assert aid not in ids and ids == base


@pytest.mark.parametrize("how", ["split_test", "wrong_family", "label_layak", "original_missing", "original_not_layak"])
def test_select_training_mutation_candidate_filters_and_consistency(env, how):
    victim = _family_ranking("negation")[0]
    orig = f"run1:{victim.split(':')[1]}"
    d = _load(env)
    if how == "split_test":
        d["splits"][victim] = "test"
    elif how == "wrong_family":
        d["mutants"] = [{**m, "mutation_family": "clause_deletion"} if m["answer_id"] == victim else m for m in d["mutants"]]
    elif how == "label_layak":
        d["mutants"] = [{**m, "label": "LAYAK"} if m["answer_id"] == victim else m for m in d["mutants"]]
    elif how == "original_missing":
        d["labels_all"] = [r for r in d["labels_all"] if r["answer_id"] != orig]
    else:
        d["labels_all"] = [{**r, "label": "TIDAK_LAYAK"} if r["answer_id"] == orig else r for r in d["labels_all"]]
    if how in ("split_test", "wrong_family"):  # tersingkir secara sah: calon berikutnya dipakai
        ids = [it["answer_id"] for it in IC.select_training(**d)["items"]]
        assert victim not in ids and _family_ranking("negation")[1] in ids
    else:  # data tidak konsisten: galat keras, bukan dilewati diam-diam
        with pytest.raises(ValueError, match="tidak konsisten"):
            IC.select_training(**d)


def test_select_training_refuses_deletion_as_new_text(env):
    first = _family_ranking("numeric_value")[0]
    case = first.split(":")[1]
    d = _load(env)
    d["manifest"][(case, 1)] = {**d["manifest"][(case, 1)], "perubahan": "6 bulan→ (dihapus)"}
    d["mutants"] = [{**m, "answer": m["answer"].replace("12 bulan", "")} if m["answer_id"] == first else m for m in d["mutants"]]
    with pytest.raises(ValueError, match="lama→baru"):
        IC.select_training(**d)


# ------------------------------------------------------------------ halaman latihan

@needs_pdftoppm
def test_training_page_content_and_offline(env):
    info = env.training()
    text = (env.out / "latihan.html").read_text(encoding="utf-8")
    doc = json.loads((env.out / "latihan.json").read_text(encoding="utf-8"))
    assert (info["items"], info["skipped"], info["excluded"], info["bytes"]) == (5, 0, 0, len(text.encode("utf-8")))
    assert 1 <= info["images"] <= 3 and text.count("data:image/png;base64,") == 5  # satu gambar per contoh (halaman yang sama ditanam ulang)
    assert text.startswith("<!doctype html>") and '<html lang="id">' in text and 'name="viewport"' in text and "<title>Latihan pemeriksaan jawaban</title>" in text
    assert "<script" not in text.lower() and "http" not in text and text.count("<details>") == 5 and text.count("<summary>Kunci</summary>") == 5
    for k in range(1, 6):
        assert f"Contoh {k} dari 5" in text
    assert text.count("A.pdf hlm.") == 5
    for frag in ("lima contoh latihan", "sebelum membuka kunci", "INSUFFICIENT_EVIDENCE hanya bila kutipan dan halaman tidak cukup", "Jangan memakai alat AI",
                 "halaman pemeriksaan", "i. klaim didukung kutipan", "Abstain keliru gagal."):
        assert frag in text, frag
    plain = _strip_images(text)
    low = plain.casefold()
    assert not [w for w in ("mutasi", "mutation", "mutan", "track m", "numeric_value", "clause_deletion") if w in low]
    assert not [x for x in ("run1:", "M1:", "M2:") if x in plain]
    assert "&lt;b&gt;" in text and "<b>" not in text  # teks kasus diloloskan
    blocks = re.findall(r"<details>(.*?)</details>", plain, re.S)
    outside = re.sub(r"<details>.*?</details>", "", plain, flags=re.S)
    assert len(blocks) == 5
    for block, it in zip(blocks, doc["items"].values()):  # bagian k memuat kunci contoh Lk, dan hanya di dalam <details>
        assert it["answer_id"] not in text
        assert it["kunci"] in block and it["jenis_contoh"] in block and html.escape(it["penjelasan"], quote=True) in block
        assert it["jenis_contoh"] not in outside and html.escape(it["penjelasan"], quote=True) not in outside


@needs_pdftoppm
def test_training_json_is_key_file_with_selection_record(env):
    first = _family_ranking("numeric_value")[0]
    env.training(exclude={first: "kutipan tidak ada di halaman"})
    doc = json.loads((env.out / "latihan.json").read_text(encoding="utf-8"))
    meta, items = doc["meta"], doc["items"]
    assert list(items) == ["L1", "L2", "L3", "L4", "L5"] and all(set(v) == {"answer_id", "case_id", "kunci", "jenis_contoh", "penjelasan"} for v in items.values())
    assert [v["answer_id"] for v in items.values()] == [it["answer_id"] for it in _sel(env, exclude={first: "x"})["items"]]
    assert meta["created_at"] == "2026-11-27T12:00:00+00:00" and "KUNCI" in meta["note"] and meta["criteria"]["sha256"] == IC.CRITERIA_SHA256
    assert meta["excluded"] == [{"answer_id": first, "reason": "kutipan tidak ada di halaman"}] and meta["skipped"] == []
    paths = dict(mutants_jsonl=env.mutants, labels_all_jsonl=env.labels, splits_json=env.splits, manifest_csv=env.manifest, cases_jsonl=env.cases, protocol_json=env.protocol)
    assert meta["inputs"] == {k: {"path": str(p), "sha256": _sha(p)} for k, p in paths.items()}
    assert first not in {v["answer_id"] for v in items.values()}


@needs_pdftoppm
def test_training_json_records_candidates_skipped_by_machine_check(env):
    first = _family_ranking("unit")[0]
    _edit_manifest(env, first.split(":")[1], "3 hari→ 9 bulan")
    info = env.training()
    meta = json.loads((env.out / "latihan.json").read_text(encoding="utf-8"))["meta"]
    assert info["skipped"] == 1 and [s["answer_id"] for s in meta["skipped"]] == [first] and meta["skipped"][0]["reason"].startswith("V2 TIDAK: ")
    assert first not in (env.out / "latihan.json").read_text(encoding="utf-8").split('"items"')[1]  # contoh yang dilewati tidak ikut


@needs_pdftoppm
@pytest.mark.parametrize("leak", ["Mutasi peserta", "mutation", "mutant", "Track M", "numeric_value", "clause_deletion", "run1:Z99", "M1:Z99", "M2:Z99"])
def test_training_guard_refuses_forbidden_string_and_writes_nothing(env, leak):
    victim = _sel(env)["items"][0]["case_id"]
    _rewrite(env.cases, lambda c: {**c, "question": f"Apa itu {leak}?"} if c["case_id"] == victim else c)
    with pytest.raises(ValueError, match="halaman latihan bocor"):
        env.training()
    assert not (env.out / "latihan.html").exists() and not (env.out / "latihan.json").exists()


@needs_pdftoppm
def test_training_guard_catches_selected_answer_id_in_text(env):
    first = _sel(env)["items"][0]
    _rewrite(env.cases, lambda c: {**c, "source_quote": c["source_quote"] + f" ({first['answer_id']})"} if c["case_id"] == first["case_id"] else c)
    with pytest.raises(ValueError, match="halaman latihan bocor"):
        env.training()
    assert not (env.out / "latihan.html").exists() and not (env.out / "latihan.json").exists()


def test_training_refuses_changed_criteria_overwrite_and_pdf_sha(env):
    env.crit.write_text(CRIT + "x", encoding="utf-8")
    with pytest.raises(ValueError, match="hash beku"):
        env.training()
    env.crit.write_text(CRIT, encoding="utf-8")
    (env.out / "latihan.json").write_text("lama", encoding="utf-8")
    with pytest.raises(FileExistsError):
        env.training()
    assert (env.out / "latihan.json").read_text(encoding="utf-8") == "lama" and not (env.out / "latihan.html").exists()
    (env.out / "latihan.json").unlink()
    _rewrite(env.cases, lambda c: {**c, "source_pdf_sha256": "0" * 64})
    with pytest.raises(ValueError, match="SHA256 PDF tidak cocok"):
        env.training()
    assert not (env.out / "latihan.html").exists() and not (env.out / "latihan.json").exists()


def test_training_rejects_bad_source_page_and_nonanswerable_case(env):
    case = _sel(env)["items"][0]["case_id"]
    _rewrite(env.cases, lambda c: {**c, "source_page": None} if c["case_id"] == case else c)
    with pytest.raises(ValueError, match="source_page"):
        env.training()
    _rewrite(env.cases, lambda c: {**c, "source_page": 1, "kind": "not_in_corpus"} if c["case_id"] == case else c)
    with pytest.raises(ValueError, match="bukan answerable"):
        env.training()
    assert not (env.out / "latihan.html").exists() and not (env.out / "latihan.json").exists()


# ------------------------------------------------------------------ halaman pemeriksaan

@needs_pdftoppm
def test_page_title_hint_download_name_and_blindness(ex):
    info = _page(ex)
    text = (ex.out / "p.html").read_text(encoding="utf-8")
    assert info["items"] == 23 and info["images"] == 3 and info["sheet_sha256"] == _sha(ex.out / "sheet.csv")  # tiga halaman jangkar berbeda
    assert "<title>Halaman pemeriksaan jawaban</title>" in text and f'class="hint">{IC.REASON_HINT}</label>' in text
    d = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', text, re.S).group(1))
    assert d["download_name"] == IC.DOWNLOAD_NAME and d["not_before_ms"] is None and [r["item_id"] for r in d["rows"]] == [f"P{k:02d}" for k in range(1, 24)]
    assert "Alasan (opsional)" not in text and "Halaman relabel" not in text and "http" not in text
    stripped = _strip_images(text)
    assert "mutasi" not in stripped.casefold() and "mutation" not in stripped.casefold()
    for it in _items(ex)["items"].values():
        assert it["answer_id"] not in stripped


def test_page_refuses_sheet_other_than_exported_blank(ex):
    sheet = ex.out / "other.csv"
    sheet.write_bytes((ex.out / "sheet.csv").read_bytes().replace(b"Pertanyaan T01", b"Pertanyaan T01 diubah"))
    assert sheet.read_bytes() != (ex.out / "sheet.csv").read_bytes()
    with pytest.raises(ValueError, match="lembar kosong hasil ekspor"):
        _page(ex, sheet_csv=sheet)
    assert not (ex.out / "p.html").exists()


def test_page_refuses_changed_cases_wrong_criteria_and_existing_output(ex):
    cases = ex.d / "cases2.jsonl"
    cases.write_bytes(ex.cases.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="berkas kasus berubah"):
        _page(ex, cases_jsonl=cases)
    doc = _items(ex)
    doc["meta"]["criteria"]["sha256"] = "0" * 64
    bad = ex.out / "items_bad.json"
    bad.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="hash beku"):
        _page(ex, items_json=bad)
    (ex.out / "p.html").write_text("lama", encoding="utf-8")
    with pytest.raises(FileExistsError):
        _page(ex)
    assert (ex.out / "p.html").read_text(encoding="utf-8") == "lama"


# ------------------------------------------------------------------ impor lembar terisi

def test_import_writes_records_and_agreement(ex):
    filled = _filled(ex, over={"P03": {"alasan_bila_berbeda": "  alasan\ndua baris  "}})
    s = _import(ex, filled, rater="  Penilai Independen ", statement="  Saya mengisi\nsendiri.  ")
    recs = labeling._jsonl(ex.out / "rec.jsonl")
    items = _items(ex)["items"]
    assert [r["item_id"] for r in recs] == list(items) and len(recs) == 23
    for n, r in enumerate(recs):
        it = items[r["item_id"]]
        assert (r["answer_id"], r["jenis"], r["case_id"], r["family"], r["mutated_from_answer_id"], r["initial_label"]) == \
            (it["answer_id"], it["jenis"], it["case_id"], it["family"], it["mutated_from_answer_id"], it["initial_label"])
        assert r["rater_label"] == IC.LABELS[n % 3] and r["rater"] == "Penilai Independen" and r["ai_assistance"] == "none"
        assert r["statement"] == "  Saya mengisi\nsendiri.  " and r["imported_at"] == "2026-11-27T12:00:00+00:00"
        assert (r["sheet_sha256"], r["blank_sha256"], r["criteria_sha256"]) == (_sha(filled), _sha(ex.out / "sheet.csv"), IC.CRITERIA_SHA256)
        assert r["rater_reason"] == ("alasan\ndua baris" if r["item_id"] == "P03" else f"alasan {r['item_id']}")
    assert set(recs[0]) == {"item_id", "answer_id", "jenis", "case_id", "family", "mutated_from_answer_id", "initial_label", "rater_label", "rater_reason", "rater",
                            "ai_assistance", "statement", "imported_at", "sheet_sha256", "blank_sha256", "criteria_sha256"}
    assert s["n"] == 23 and s["rater"] == "Penilai Independen" and s["ai_assistance"] == "none" and s["eligible_as_independent"] is True
    assert s["labels"] == dict(Counter(r["rater_label"] for r in recs)) and (s["sheet_sha256"], s["blank_sha256"]) == (_sha(filled), _sha(ex.out / "sheet.csv"))
    assert s["imported_at"] == "2026-11-27T12:00:00+00:00"
    for jenis, n in (("asli", 11), ("mutasi", 12)):
        rs = [r for r in recs if r["jenis"] == jenis]
        diff = [r["item_id"] for r in rs if r["rater_label"] != r["initial_label"]]
        assert s["agreement"][jenis] == {"n": n, "agree": n - len(diff), "disagree": diff}
    assert 0 < len(s["agreement"]["asli"]["disagree"]) + len(s["agreement"]["mutasi"]["disagree"]) < 23  # label berputar: ada yang sepakat dan ada yang tidak


def test_import_stores_label_and_reason_without_edge_whitespace(ex):
    filled = _filled(ex, over={"P02": {"label_baru": "  TIDAK_LAYAK ", "alasan_bila_berbeda": "\talasan dengan spasi tepi \n"}})
    _import(ex, filled)
    rec = next(r for r in labeling._jsonl(ex.out / "rec.jsonl") if r["item_id"] == "P02")
    assert rec["rater_label"] == "TIDAK_LAYAK" and rec["rater_reason"] == "alasan dengan spasi tepi"


def test_import_ai_disclosed_is_not_eligible_as_independent(ex):
    assert _import(ex, _filled(ex), ai_assistance="disclosed")["eligible_as_independent"] is False


@pytest.mark.parametrize("bom", [True, False])
@pytest.mark.parametrize("nl", ["\r\n", "\n"])
def test_import_accepts_resaved_files(ex, bom, nl):
    assert _import(ex, _filled(ex, bom=bom, nl=nl, tail=nl))["n"] == 23  # baris kosong di ujung (sisa penyunting) diabaikan


@pytest.mark.parametrize("newline", ["\r\n", "\r"])
def test_import_accepts_newline_style_change_inside_cells(ex, newline):
    blank_multi = [r for r in labeling._read_csv(ex.out / "sheet.csv") if "\n" in r["answer"]]
    assert len(blank_multi) == 2  # jawaban asli dan mutasi T05 berbaris ganda

    def restyle(g):
        for r in g[1:]:
            r[3] = r[3].replace("\n", newline)
    assert _import(ex, _filled(ex, mutate=restyle))["n"] == 23


REJECT = [
    ("header", dict(mutate=lambda g: g[0].__setitem__(3, "answer_x")), "header lembar terisi"),
    ("baris_kurang", dict(mutate=lambda g: g.pop()), "jumlah baris"),
    ("baris_lebih", dict(mutate=lambda g: g.append(list(g[-1]))), "jumlah baris"),
    ("urutan", dict(mutate=lambda g: g.insert(1, g.pop(2))), "urutan"),
    ("item_id", dict(mutate=lambda g: g[3].__setitem__(0, "P99")), "item_id"),
    ("sel_answer_diubah", dict(mutate=lambda g: g[2].__setitem__(3, g[2][3] + " diubah")), r"P02\.answer"),
    ("sel_question_diubah", dict(mutate=lambda g: g[2].__setitem__(2, "lain")), r"P02\.question"),
    ("sel_case_id_diubah", dict(mutate=lambda g: g[2].__setitem__(1, "T99")), r"P02\.case_id"),
    ("sel_rubric_diubah", dict(mutate=lambda g: g[5].__setitem__(6, "")), r"P05\.rubric"),
    ("sel_kurang", dict(mutate=lambda g: g[2].pop()), "jumlah sel"),
    ("label_kecil", dict(over={"P02": {"label_baru": "layak"}}), r"P02\.label_baru"),
    ("label_bukan_putusan", dict(over={"P02": {"label_baru": "YA"}}), r"P02\.label_baru"),
    ("label_kosong", dict(over={"P02": {"label_baru": ""}}), r"P02\.label_baru"),
    ("alasan_kosong", dict(over={"P02": {"alasan_bila_berbeda": ""}}), r"P02\.alasan_bila_berbeda: alasan wajib"),
    ("alasan_spasi", dict(over={"P02": {"alasan_bila_berbeda": " \n "}}), r"P02\.alasan_bila_berbeda: alasan wajib"),
]


@pytest.mark.parametrize("name,kw,match", REJECT, ids=[r[0] for r in REJECT])
def test_import_rejects(ex, name, kw, match):
    filled = _filled(ex, **kw)
    with pytest.raises(ValueError, match=match):
        _import(ex, filled)
    assert not (ex.out / "rec.jsonl").exists()


def test_import_rejects_semicolon_resave(ex):
    filled = _filled(ex)
    filled.write_text(filled.read_text(encoding="utf-8-sig").replace(",", ";"), encoding="utf-8")
    with pytest.raises(ValueError, match="titik koma"):
        _import(ex, filled)


@pytest.mark.parametrize("rater", [VALIDATOR, "nama   VALIDATOR satu", "Nama Validator", "Validator Satu", "Nama Validator Satu Pramudya", "  ", "", None])
def test_import_rejects_rater_equal_containing_or_contained_in_first_validator(ex, rater):
    with pytest.raises(ValueError, match=r"rater\) kosong|nama validator pertama"):
        _import(ex, _filled(ex), rater=rater)
    assert not (ex.out / "rec.jsonl").exists()


def test_import_accepts_unrelated_rater_name(ex):
    assert _import(ex, _filled(ex), rater="Budi Santoso")["rater"] == "Budi Santoso"


def test_import_fails_closed_when_labels_all_has_no_validator_names(ex):
    _rewrite(ex.labels, lambda r: {k: v for k, v in r.items() if k != "validator"})
    with pytest.raises(ValueError, match="tidak memuat nama validator"):
        _import(ex, _filled(ex))


@pytest.mark.parametrize("kw,match", [(dict(ai_assistance="maybe"), "ai_assistance"), (dict(ai_assistance=None), "ai_assistance"),
                                     (dict(statement=""), "pernyataan"), (dict(statement="  "), "pernyataan")])
def test_import_rejects_bad_attestation(ex, kw, match):
    with pytest.raises(ValueError, match=match):
        _import(ex, _filled(ex), **kw)
    assert not (ex.out / "rec.jsonl").exists()


def test_import_rejects_blank_changed_after_export(ex):
    blank = ex.out / "sheet.csv"
    blank.write_bytes(blank.read_bytes().replace(b"Pertanyaan T01", b"Pertanyaan T01 diubah"))
    with pytest.raises(ValueError, match="lembar kosong"):
        _import(ex, _filled(ex))


def test_import_rejects_criteria_hash_in_items(ex):
    doc = _items(ex)
    doc["meta"]["criteria"]["sha256"] = "0" * 64
    (ex.out / "items.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA256 kriteria"):
        _import(ex, _filled(ex))


def test_import_reports_every_problem_and_caps_at_40_lines(ex):
    filled = _filled(ex, over={"P02": {"label_baru": "layak"}, "P03": {"alasan_bila_berbeda": ""}}, mutate=lambda g: g[4].__setitem__(3, "x"))
    with pytest.raises(ValueError) as e:
        _import(ex, filled, rater="", ai_assistance="x", statement="")
    msg = str(e.value)
    for part in ("rater) kosong", "ai_assistance", "pernyataan", r"P02.label_baru", r"P03.alasan_bila_berbeda", r"P04.answer"):
        assert part in msg
    many = _filled(ex, name="many.csv", mutate=lambda g: [(r.__setitem__(2, "x"), r.__setitem__(3, "y")) for r in g[1:]])  # 46 sel diubah
    with pytest.raises(ValueError) as e2:
        _import(ex, many)
    lines = str(e2.value).splitlines()
    assert "dan 6 masalah lain" in lines[-1] and len(lines) == 42  # judul + 40 masalah + ringkasan sisanya


def test_import_refuses_overwrite(ex):
    _import(ex, _filled(ex))
    before = (ex.out / "rec.jsonl").read_bytes()
    with pytest.raises(FileExistsError):
        _import(ex, _filled(ex, name="filled2.csv"))
    assert (ex.out / "rec.jsonl").read_bytes() == before


# ------------------------------------------------------------------ ujung ke ujung dengan pustaka JS halaman

@needs_node
def test_end_to_end_js_export_then_import(ex):
    rows = labeling._read_csv(ex.out / "sheet.csv")
    labels = {r["item_id"]: IC.LABELS[n % 3] for n, r in enumerate(rows)}
    reasons = {r["item_id"]: f'alasan "{r["item_id"]}", koma\nbaris dua' for r in rows}
    prelude = (f"const L = require({json.dumps(str(JS))}); const p = JSON.parse(require('fs').readFileSync(0, 'utf8')); let s = {{}};"
               "for (const id of Object.keys(p.labels)) {"
               " s = L.setField(s, id, 'label_baru', p.labels[id], 2000, null); s = L.setField(s, id, 'alasan_bila_berbeda', p.reasons[id], 2000, null); }"
               "process.stdout.write(L.toCSV(p.columns, L.fillRows(p.rows, s)));")
    r = subprocess.run(["node", "-e", prelude], input=json.dumps({"columns": IC.COLUMNS, "rows": rows, "labels": labels, "reasons": reasons}).encode("utf-8"),
                       capture_output=True, check=False)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")
    exported = ex.out / "dari_halaman.csv"
    exported.write_bytes(r.stdout)
    s = _import(ex, exported)
    recs = {x["item_id"]: x for x in labeling._jsonl(ex.out / "rec.jsonl")}
    assert s["n"] == 23 and all(recs[i]["rater_label"] == labels[i] and recs[i]["rater_reason"] == reasons[i] for i in labels)
    assert recs["P01"]["rater_reason"] == 'alasan "P01", koma\nbaris dua'


# ------------------------------------------------------------------ CLI

@needs_pdftoppm
def test_cli_roundtrip_and_exit_codes(env, capsys):
    exp = ["export", "--mutants", str(env.mutants), "--labels-all", str(env.labels), "--splits", str(env.splits), "--cases", str(env.cases),
           "--protocol", str(env.protocol), "--criteria", str(env.crit), "--out-csv", str(env.out / "sheet.csv"), "--out-items", str(env.out / "items.json")]
    assert IC.main(exp) == 0 and json.loads(capsys.readouterr().out)["n"] == 23
    assert IC.main(exp) == 2 and "GAGAL" in capsys.readouterr().err  # tidak menimpa
    first = _family_ranking("numeric_value")[0]
    trn = ["training", "--mutants", str(env.mutants), "--labels-all", str(env.labels), "--splits", str(env.splits), "--manifest", str(env.manifest),
           "--cases", str(env.cases), "--protocol", str(env.protocol), "--criteria", str(env.crit), "--pdf-dir", str(env.pdfs),
           "--out-json", str(env.out / "l.json"), "--out-html", str(env.out / "l.html"), "--dpi", "30"]
    assert IC.main(trn + ["--exclude", f"{first}=tidak cocok dengan halaman"]) == 0
    so = capsys.readouterr().out
    assert json.loads(so[: so.rindex("}") + 1])["excluded"] == 1 and IC.TRAIN_NOTE in so
    assert json.loads((env.out / "l.json").read_text(encoding="utf-8"))["meta"]["excluded"] == [{"answer_id": first, "reason": "tidak cocok dengan halaman"}]
    bad = [*trn[:-6], "--out-json", str(env.out / "l2.json"), "--out-html", str(env.out / "l2.html"), "--dpi", "30", "--exclude", "tanpa-tanda-sama-dengan"]
    assert IC.main(bad) == 2 and "ANSWER_ID=alasan" in capsys.readouterr().err and not (env.out / "l2.html").exists()
    pg = ["page", "--sheet", str(env.out / "sheet.csv"), "--items", str(env.out / "items.json"), "--cases", str(env.cases), "--pdf-dir", str(env.pdfs),
          "--out", str(env.out / "p.html"), "--dpi", "30"]
    assert IC.main(pg) == 0
    so = capsys.readouterr().out
    assert json.loads(so[: so.rindex("}") + 1])["items"] == 23 and relabel_page.NOTE in so
    filled = _filled(env)
    imp = ["import", "--filled", str(filled), "--blank", str(env.out / "sheet.csv"), "--items", str(env.out / "items.json"), "--labels-all", str(env.labels),
           "--rater", "Penilai Independen", "--ai-assistance", "none", "--statement", "S", "--out", str(env.out / "rec.jsonl")]
    assert IC.main(imp) == 0 and json.loads(capsys.readouterr().out)["eligible_as_independent"] is True
    assert IC.main(imp) == 2 and "GAGAL" in capsys.readouterr().err
    imp_bad = [*imp]
    imp_bad[imp_bad.index("--ai-assistance") + 1], imp_bad[imp_bad.index("--out") + 1] = "maybe", str(env.out / "rec3.jsonl")
    with pytest.raises(SystemExit) as e:
        IC.main(imp_bad)
    assert e.value.code == 2 and not (env.out / "rec3.jsonl").exists()


def test_parse_exclude():
    assert IC._parse_exclude(["a:1=alasan = satu", "b:2="]) == {"a:1": "alasan = satu", "b:2": ""}
    for bad in (["tanpa"], ["=alasan"], ["a=1", "a=2"]):
        with pytest.raises(ValueError):
            IC._parse_exclude(bad)


# ------------------------------------------------------------------ data nyata (hanya dibaca; keluaran ke tmp)

REAL = {"mutants_jsonl": "data/labels/mutants.jsonl", "labels_all_jsonl": "data/labels/labels_all.jsonl", "splits_json": "data/results/I/splits.json",
        "cases_jsonl": "data/cases/questions_draft.jsonl", "protocol_json": "config/protocol.json", "criteria_md": "docs/kriteria_pemeriksaan_independen_20261127.md"}
needs_real = pytest.mark.skipif(not all((REPO / p).exists() for p in [*REAL.values(), "data/labels/mutants_manifest.csv"]), reason="data nyata tidak ada")


@needs_real
def test_real_export_facts(tmp_path):
    real = {k: REPO / v for k, v in REAL.items()}
    info = IC.export_sheet(**real, out_csv=tmp_path / "s.csv", out_items_json=tmp_path / "i.json", now=NOW)
    assert (info["n"], info["asli"], info["mutasi"]) == (53, 19, 34) and info["min_gap_observed"] >= IC.MIN_GAP
    doc = json.loads((tmp_path / "i.json").read_text(encoding="utf-8"))
    assert list(doc["items"]) == [f"P{k:02d}" for k in range(1, 54)] and doc["meta"]["order"]["seed"] == FROZEN
    # urutan = fungsi murni dari masukan beku dan random.Random.shuffle (Python 3.12.15); berubah berarti masukan beku atau Python berubah
    assert info["attempt"] == 13499 and [doc["items"][f"P0{k}"]["answer_id"] for k in (1, 2, 3)] == ["M2:T25", "M1:T24", "M2:T33"]
    text = (tmp_path / "s.csv").read_text(encoding="utf-8-sig").casefold()
    assert "mutasi" not in text and "mutation" not in text


@needs_real
def test_real_training_selection_shape():
    d = dict(mutants=labeling._jsonl(REPO / REAL["mutants_jsonl"]), labels_all=labeling._jsonl(REPO / REAL["labels_all_jsonl"]),
             splits=json.loads((REPO / REAL["splits_json"]).read_text(encoding="utf-8")), manifest=IC._load_manifest(REPO / "data" / "labels" / "mutants_manifest.csv"))
    sel = IC.select_training(**d)
    assert len(sel["items"]) == 5 and Counter(it["kunci"] for it in sel["items"]) == {"TIDAK_LAYAK": 3, "LAYAK": 2}
    assert sorted(it["jenis_contoh"] for it in sel["items"] if it["kunci"] == "TIDAK_LAYAK") == ["angka salah", "negasi salah", "satuan salah"]
    assert all(d["splits"][it["answer_id"]] == "validation" for it in sel["items"])
