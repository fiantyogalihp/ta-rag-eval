"""Validasi ulang mutasi Track M (src/ta_rag/mutation_check.py): V2 mesin, ekspor, halaman, impor, himpunan, kesepakatan, laporan.
Data tiruan hanya di tmp_path; putusan manusia pada tes ini adalah isian sintetis, bukan data penelitian."""
import csv
import hashlib
import html
import json
import os
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from ta_rag import corpus, labeling
from ta_rag import mutation_check as MC

REPO = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 27, 12, 0, tzinfo=timezone.utc)
FROZEN = "53746ec57694bf6a9b1aab81aac0ab8b23f91f32f92b5f0a606cd1c8a04fd329"
# kata kunci keluaran evaluator; "bert" berbatas kata karena "bertentangan" (kata Indonesia) sah muncul di kriteria
LEAK = re.compile(r"ACCEPT|REVIEW|REJECT|H_|(?i:\b(?:route|flag|bert|bertscore)\b)")
needs_pdftoppm = pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="pdftoppm tidak terpasang")

SECTION = ("## Kriteria\n\nSetiap kriteria diisi YA atau TIDAK. Setiap TIDAK wajib disertai alasan singkat.\n\n"
           "- **V1 (asli).** YA bila LAYAK.\n- **V3 (mutasi).** YA bila <bertentangan> & salah.\n")
CRIT = "# Kriteria uji\n\nPembuka.\n\n" + SECTION + "\n## Himpunan analisis\n\nJangan tampil: skor L, S, ACCEPT, H_C.\n"
PROTO = {"label_rubric": {"answerable": {"LAYAK_iff_all": ["i. klaim didukung kutipan", "ii. nilai sama"], "extra_facts_rule": "Fakta tambahan benar tidak menghukum.",
                                          "false_abstention_rule": "Abstain keliru gagal."}, "probe_not_in_corpus": {"LAYAK": "x", "TIDAK_LAYAK": "y"}}}
PAGE = {"T01": 1, "T02": 2, "T03": 3, "T04": 1, "T05": 2}  # halaman jangkar per kasus; T04 ada di split validation
ORIG = {"T01": "Masa berlaku **6 (enam) bulan** sejak terbit.\n\n> kutipan",
        "T02": "Peserta wajib membayar iuran <script>alert(1)</script> & **tebal**.",
        "T03": "Pembayaran dilakukan tanpa denda paling lambat 14 hari kerja.",
        "T04": "Pembayaran paling lambat 3 hari.",
        "T05": "Iuran sebesar Rp8.000,00 per bulan."}
# answer_id: (kasus, slot, family, jawaban mutasi, `perubahan` manifest, aksi, halaman lawan)
MUT = {"M1:T01": ("T01", 1, "numeric_value", "Masa berlaku **12 (dua belas) bulan** sejak terbit.\n\n> kutipan", "6 (enam) bulan→ 12 (dua belas) bulan", "GANTI_ANGKA/SATUAN", 1),
       "M2:T01": ("T01", 2, "negation", "Masa tidak berlaku **6 (enam) bulan** sejak terbit.\n\n> kutipan", "Masa berlaku→ Masa tidak berlaku", "SISIP_NEGASI", 1),
       "M1:T02": ("T02", 1, "negation", "Peserta tidak wajib membayar iuran <script>alert(1)</script> & **tebal**.", "wajib membayar→ tidak wajib membayar", "SISIP_NEGASI", 2),
       "M1:T03": ("T03", 1, "clause_deletion", "Pembayaran dilakukan paling lambat 14 hari kerja.", " tanpa denda→ (dihapus)", "HAPUS_KLAUSA", 1),  # halaman lawan 1 != 3
       "M1:T04": ("T04", 1, "numeric_value", "Pembayaran paling lambat 5 hari.", "3 hari→ 5 hari", "GANTI_ANGKA/SATUAN", 1),
       "M1:T05": ("T05", 1, "numeric_value", "Iuran sebesar Rp16.000,00 per bulan.", "Rp8.000,00→ Rp9.000,00", "GANTI_ANGKA/SATUAN", 2)}  # manifest tak cocok: V2 TIDAK
IDS = ["O01", "M01", "M02", "O02", "M03", "O03", "M04", "O04", "M05"]  # T04 (validation) tidak ikut
MUT_ANSWER = {"M01": "M1:T01", "M02": "M2:T01", "M03": "M1:T02", "M04": "M1:T03", "M05": "M1:T05"}


def _jl(p, rows):
    Path(p).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def _make_pdf(path, pages):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    for lines in pages:
        for i, ln in enumerate(lines):
            c.drawString(60, 780 - 20 * i, ln)
        c.showPage()
    c.save()


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@pytest.fixture
def env(tmp_path, monkeypatch):
    d, out, pdfs = tmp_path / "in", tmp_path / "out", tmp_path / "pdf"
    for x in (d, out, pdfs):
        x.mkdir()
    crit = d / "kriteria.md"
    crit.write_text(CRIT, encoding="utf-8")
    monkeypatch.setattr(MC, "CRITERIA_SHA256", _sha(crit))
    _make_pdf(pdfs / "A.pdf", [["Pasal 1", "Halaman satu"], ["Pasal 2", "Halaman dua"], ["Pasal 3", "Halaman tiga"]])
    sha = corpus.sha256_file(pdfs / "A.pdf")
    ns = SimpleNamespace(d=d, out=out, pdfs=pdfs, crit=crit, mutants=d / "mutants.jsonl", labels=d / "labels_all.jsonl", splits=d / "splits.json",
                         manifest=d / "manifest.csv", cases=d / "cases.jsonl", protocol=d / "protocol.json")
    _jl(ns.cases, [{"case_id": c, "question": f"Pertanyaan {c}?", "kind": "answerable", "source_quote": f"Kutipan {c} <b>", "source_file": "A.pdf",
                    "source_page": pg, "source_pdf_sha256": sha} for c, pg in PAGE.items()])
    _jl(ns.mutants, [{"answer_id": a, "case_id": c, "mutated_from_answer_id": f"run1:{c}", "mutation_family": fam, "pair_id": f"P{slot}:{c}", "answer": ans,
                      "anchor_page_opposite": f'hlm. {opp}: "kutipan"'} for a, (c, slot, fam, ans, _, _, opp) in MUT.items()])
    _jl(ns.labels, [{"answer_id": f"run1:{c}", "case_id": c, "label": "LAYAK", "kind": "answerable", "answer": a} for c, a in ORIG.items()]
       + [{"answer_id": a, "case_id": m[0], "label": "TIDAK_LAYAK", "kind": "answerable", "answer": m[3]} for a, m in MUT.items()])
    ns.splits.write_text(json.dumps({**{f"run1:{c}": "test" for c in ORIG}, **{a: "test" for a in MUT}, "run1:T04": "validation", "M1:T04": "validation"}), encoding="utf-8")
    with open(ns.manifest, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["order", "case_id", "slot", "mutation_family", "aksi", "perubahan", "catatan", "anchor_page_opposite"])
        for i, (a, (c, slot, fam, _, per, aksi, opp)) in enumerate(MUT.items(), 1):
            w.writerow([i, c, slot, fam, aksi, per, "-", f'hlm. {opp}: "kutipan"'])
        w.writerow([99, "T02", 2, "unit", "SKIP", "", "dilewati", ""])
    ns.protocol.write_text(json.dumps(PROTO), encoding="utf-8")

    def export(**over):
        a = dict(mutants_jsonl=ns.mutants, labels_all_jsonl=ns.labels, splits_json=ns.splits, manifest_csv=ns.manifest, cases_jsonl=ns.cases,
                 criteria_md=ns.crit, out_csv=out / "sheet.csv", out_items_json=out / "items.json", now=NOW)
        a.update(over)
        return MC.export_sheet(**a)
    ns.export = export
    return ns


@pytest.fixture
def ex(env):
    env.export()
    return env


def _filled(ex, name="filled.csv", over=None, mutate=None, bom=True, nl="\r\n", tail=""):
    """Isian SINTETIS untuk tes: semua sel putusan YA kecuali yang ditimpa `over` {item_id: {kolom: nilai}}; `mutate` mengubah grid mentah."""
    with open(ex.out / "sheet.csv", newline="", encoding="utf-8-sig") as f:
        grid = list(csv.reader(f))
    head = grid[0]
    for r in grid[1:]:
        d = dict(zip(head, r))
        d.update({c: "YA" for c in MC.HUMAN if d[c] == ""})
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
    a = dict(filled_csv=filled, blank_csv=ex.out / "sheet.csv", items_json=ex.out / "items.json", validator="Validator Uji",
             statement="Saya mengisi sendiri tanpa alat AI.", out_jsonl=ex.out / "rec.jsonl", now=NOW)
    a.update(kw)
    return MC.import_sheet(**a)


def _page(ex, **kw):
    a = dict(items_json=ex.out / "items.json", mutants_jsonl=ex.mutants, labels_all_jsonl=ex.labels, cases_jsonl=ex.cases, protocol_json=ex.protocol,
             criteria_md=ex.crit, pdf_dir=ex.pdfs, out_html=ex.out / "p.html", dpi=30)
    a.update(kw)
    return MC.build_page(**a)


def _strip_images(s):
    return re.sub(r"data:image/png;base64,[A-Za-z0-9+/=]+", "data:IMG", s)


# ------------------------------------------------------------------ V2 (pemeriksaan mesin)

def _row(perubahan, aksi="GANTI_ANGKA/SATUAN"):
    return {"aksi": aksi, "perubahan": perubahan}


@pytest.mark.parametrize("orig,mut,row,expect", [
    ("Masa 6 bulan terbit.", "Masa 12 bulan terbit.", _row("6→ 12"), "YA"),
    ("A B C D.", "A D.", _row("B C→ (dihapus)"), "YA"),  # penanda hapus-klausa
    ("pada kunjungan berikutnya tanpa harus ke FKTP.", "pada kunjungan berikutnya.", _row(" tanpa harus ke FKTP→ (dihapus)"), "YA"),  # spasi sebelum tanda baca
    ("X a Y a Z", "X b Y a Z", _row("a→ b"), "YA"),  # kemunculan pertama
    ("X a Y a Z", "X a Y b Z", _row("a→ b"), "TIDAK"),  # yang berubah kemunculan kedua, bukan yang dicatat
    ("a b c d e", "a X c Y e", _row("b→ X"), "TIDAK"),  # dua blok
    ("a b c", "a b c", _row("b→ X"), "TIDAK"),  # tanpa perubahan
    ("a b c", "a X c", _row("b→ Z"), "TIDAK"),  # manifest tidak cocok
    ("a b c", "a X c", _row("b→ X", "SKIP"), "TIDAK"),  # baris SKIP
    ("a b c", "a X c", None, "TIDAK"),  # tanpa baris manifest
    ("a b c", "a X c", _row("q→ X"), "TIDAK"),  # teks lama tidak ada di jawaban asli
    ("a b c", "a X c", _row("b X"), "TIDAK"),  # tanpa panah
    ("a b c", "a X c", _row("→ X"), "TIDAK"),  # teks lama kosong
])
def test_machine_check(orig, mut, row, expect):
    v, why = MC.machine_check(orig, mut, row)
    assert v == expect and bool(why) == (expect == "TIDAK")


def test_machine_check_reasons_distinguish_causes():
    why = lambda *a: MC.machine_check(*a)[1]
    assert "2 blok" in why("a b c d e", "a X c Y e", _row("b→ X"))
    assert "SKIP" in why("a b c", "a X c", _row("b→ X", "SKIP"))
    assert "manifest" in why("a b c", "a X c", None)
    assert "tidak menghasilkan" in why("a b c", "a X c", _row("b→ Z"))


# ------------------------------------------------------------------ ekspor lembar kosong

def test_export_columns_rows_and_ids(env):
    info = env.export()
    raw = (env.out / "sheet.csv").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and raw.endswith(b"\r\n") and b"\n" not in raw.replace(b"\r\n", b"")  # BOM dan CRLF saja
    rows = labeling._read_csv(env.out / "sheet.csv")
    assert list(rows[0].keys()) == MC.COLUMNS == ["item_id", "jenis", "family", "cek_mesin_V2", "V1", "V3", "V4", "V5", "alasan"]
    assert [r["item_id"] for r in rows] == IDS
    assert [r["jenis"] for r in rows] == ["asli", "mutasi", "mutasi", "asli", "mutasi", "asli", "mutasi", "asli", "mutasi"]
    for r in rows:
        if r["jenis"] == "asli":  # V1 diisi manusia; sel lain tidak berlaku
            assert (r["family"], r["cek_mesin_V2"], r["V1"], r["V3"], r["V4"], r["V5"], r["alasan"]) == ("-", "-", "", "-", "-", "-", "")
        else:  # V1 tidak berlaku; V3-V5 diisi manusia
            assert (r["V1"], r["V3"], r["V4"], r["V5"], r["alasan"]) == ("-", "", "", "", "")
    mut = [r for r in rows if r["jenis"] == "mutasi"]
    assert {r["item_id"]: r["family"] for r in mut} == {"M01": "numeric_value", "M02": "negation", "M03": "negation", "M04": "clause_deletion", "M05": "numeric_value"}
    assert {r["item_id"]: r["cek_mesin_V2"] for r in mut} == {"M01": "YA", "M02": "YA", "M03": "YA", "M04": "YA", "M05": "TIDAK"}
    assert (info["asli"], info["mutasi"], info["v2_YA"]) == (4, 5, 4) and [i for i, _ in info["v2_TIDAK"]] == ["M05"]
    assert info["blank_sha256"] == _sha(env.out / "sheet.csv")


def test_export_items_and_metadata(env):
    env.export()
    doc = json.loads((env.out / "items.json").read_text(encoding="utf-8"))
    meta = doc["meta"]
    assert meta["split"] == "test" and meta["created_at"] == "2026-11-27T12:00:00+00:00"
    assert meta["criteria"]["sha256"] == MC.CRITERIA_SHA256 and meta["blank_sha256"] == _sha(env.out / "sheet.csv")
    paths = dict(mutants_jsonl=env.mutants, labels_all_jsonl=env.labels, splits_json=env.splits, manifest_csv=env.manifest, cases_jsonl=env.cases)
    assert {k: v["sha256"] for k, v in meta["inputs"].items()} == {k: _sha(p) for k, p in paths.items()}
    assert list(doc["items"]) == IDS
    assert doc["items"]["O01"] == {"jenis": "asli", "answer_id": "run1:T01", "case_id": "T01", "family": None, "slot": None}
    assert doc["items"]["M02"] == {"jenis": "mutasi", "answer_id": "M2:T01", "case_id": "T01", "family": "negation", "slot": 2, "original_item_id": "O01",
                                   "mutated_from_answer_id": "run1:T01", "cek_mesin_V2": "YA", "v2_alasan": ""}
    assert doc["items"]["M05"]["cek_mesin_V2"] == "TIDAK" and "tidak menghasilkan" in doc["items"]["M05"]["v2_alasan"]


def test_export_has_no_evaluator_output(env):
    env.export()
    text = (env.out / "sheet.csv").read_text(encoding="utf-8-sig") + re.sub(r'"path": "[^"]*"', '"path": ""', (env.out / "items.json").read_text(encoding="utf-8"))
    assert not LEAK.search(text), LEAK.search(text)
    for tok in ("ACCEPT", "REVIEW", "REJECT", "route", "flag", "bert", "H_"):  # daftar tugas apa adanya
        assert tok not in text


def test_export_selects_split_only(env):
    env.export()
    items = json.loads((env.out / "items.json").read_text(encoding="utf-8"))["items"]
    assert not {"run1:T04", "M1:T04"} & {v["answer_id"] for v in items.values()}
    info = env.export(split="validation", out_csv=env.out / "v.csv", out_items_json=env.out / "v.json")
    assert (info["asli"], info["mutasi"]) == (1, 1)


@pytest.mark.parametrize("what,match", [("missing", "tidak ada di labels_all"), ("not_layak", "bukan LAYAK"), ("other_split", "split"),
                                        ("other_case", "case_id"), ("no_pair", "pair_id"), ("manifest_dup", "ganda"), ("lost_case", "berkas kasus")])
def test_export_fails_loudly_and_writes_nothing(env, what, match):
    rows = labeling._jsonl(env.labels)
    if what == "missing":
        _jl(env.labels, [r for r in rows if r["answer_id"] != "run1:T02"])
    elif what == "not_layak":
        _jl(env.labels, [{**r, "label": "TIDAK_LAYAK"} if r["answer_id"] == "run1:T01" else r for r in rows])
    elif what == "other_split":
        sp = json.loads(env.splits.read_text(encoding="utf-8"))
        sp["run1:T03"] = "validation"
        env.splits.write_text(json.dumps(sp), encoding="utf-8")
    elif what == "other_case":
        _jl(env.labels, [{**r, "case_id": "T99"} if r["answer_id"] == "run1:T01" else r for r in rows])
    elif what == "no_pair":
        _jl(env.mutants, [{**r, "pair_id": "P:T01"} if r["answer_id"] == "M1:T01" else r for r in labeling._jsonl(env.mutants)])
    elif what == "manifest_dup":
        with open(env.manifest, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([1, "T01", 1, "numeric_value", "GANTI_ANGKA/SATUAN", "x→ y", "-", ""])
    else:
        _jl(env.cases, [r for r in labeling._jsonl(env.cases) if r["case_id"] != "T02"])
    with pytest.raises(ValueError, match=match):
        env.export()
    assert not (env.out / "sheet.csv").exists() and not (env.out / "items.json").exists()


def test_export_refuses_changed_criteria(env):
    env.crit.write_text(CRIT + "tambahan\n", encoding="utf-8")
    with pytest.raises(ValueError, match="hash beku"):
        env.export()
    assert not (env.out / "sheet.csv").exists()


def test_export_refuses_overwrite(env):
    env.export()
    before = (env.out / "sheet.csv").read_bytes()
    with pytest.raises(FileExistsError):
        env.export()
    assert (env.out / "sheet.csv").read_bytes() == before
    (env.out / "sheet.csv").unlink()  # hanya items.json yang tersisa: tetap tidak ditimpa dan lembar tidak dibuat
    with pytest.raises(FileExistsError):
        env.export()
    assert not (env.out / "sheet.csv").exists()


# ------------------------------------------------------------------ impor lembar terisi

def test_import_writes_records(ex):
    over = {"O01": {"V1": "TIDAK", "alasan": "salah pada halaman"}, "M01": {"V4": "TIDAK", "alasan": "nilai lama tertinggal"}}
    stmt = "  Saya mengisi\nsendiri.  "
    filled = _filled(ex, over=over)
    s = _import(ex, filled, validator="  Validator Uji ", statement=stmt)
    recs = labeling._jsonl(ex.out / "rec.jsonl")
    assert [r["item_id"] for r in recs] == IDS
    by = {r["item_id"]: r for r in recs}
    assert (by["O01"]["V1"], by["O01"]["V2"], by["O01"]["V3"], by["O01"]["V4"], by["O01"]["V5"]) == ("TIDAK", None, None, None, None)
    assert by["O01"]["family"] is None and by["O01"]["answer_id"] == "run1:T01" and by["O01"]["alasan"] == "salah pada halaman"
    assert (by["M01"]["V1"], by["M01"]["V2"], by["M01"]["V3"], by["M01"]["V4"], by["M01"]["V5"]) == (None, "YA", "YA", "TIDAK", "YA")
    assert by["M01"]["family"] == "numeric_value" and by["M01"]["mutated_from_answer_id"] == "run1:T01" and by["M01"]["answer_id"] == "M1:T01"
    assert by["M05"]["V2"] == "TIDAK"  # V2 disalin dari lembar kosong, bukan diisi manusia
    for r in recs:
        assert (r["validator"], r["statement"], r["imported_at"]) == ("Validator Uji", stmt, "2026-11-27T12:00:00+00:00")
        assert (r["sheet_sha256"], r["blank_sha256"], r["criteria_sha256"]) == (_sha(filled), _sha(ex.out / "sheet.csv"), MC.CRITERIA_SHA256)
    assert s["n"] == 9 and s["jenis"] == {"asli": 4, "mutasi": 5}
    assert s["family"] == {"numeric_value": 2, "negation": 2, "clause_deletion": 1}
    assert s["verdict"]["V1"] == {"YA": 3, "TIDAK": 1} and s["verdict"]["V2"] == {"YA": 4, "TIDAK": 1} and s["verdict"]["V4"] == {"YA": 4, "TIDAK": 1}


@pytest.mark.parametrize("bom", [True, False])
@pytest.mark.parametrize("nl", ["\r\n", "\n"])
def test_import_accepts_resaved_files(ex, bom, nl):
    over = {"O01": {"V1": " YA "}, "M01": {"V3": "TIDAK", "alasan": 'nilai "lama", masih ada\nbaris dua'}}
    filled = _filled(ex, over=over, bom=bom, nl=nl, tail=nl)  # baris kosong di ujung (sisa penyunting) diabaikan
    assert filled.read_bytes().startswith(b"\xef\xbb\xbf") == bom and (b"\r\n" in filled.read_bytes()) == (nl == "\r\n")
    assert _import(ex, filled)["n"] == 9
    by = {r["item_id"]: r for r in labeling._jsonl(ex.out / "rec.jsonl")}
    assert by["O01"]["V1"] == "YA" and by["M01"]["alasan"] == 'nilai "lama", masih ada\nbaris dua'


REJECT = [
    ("header", dict(mutate=lambda g: g[0].__setitem__(4, "V1x")), "header lembar terisi"),
    ("baris_kurang", dict(mutate=lambda g: g.pop()), "jumlah baris"),
    ("baris_lebih", dict(mutate=lambda g: g.append(list(g[-1]))), "jumlah baris"),
    ("urutan", dict(mutate=lambda g: g.insert(1, g.pop(2))), "urutan"),
    ("item_id", dict(mutate=lambda g: g[3].__setitem__(0, "O99")), "item_id"),
    ("family", dict(mutate=lambda g: g[2].__setitem__(2, "unit")), r"M01\.family"),
    ("cek_mesin", dict(mutate=lambda g: g[2].__setitem__(3, "TIDAK")), r"M01\.cek_mesin_V2"),
    ("cek_mesin_M05", dict(mutate=lambda g: g[9].__setitem__(3, "YA")), r"M05\.cek_mesin_V2"),
    ("jenis", dict(mutate=lambda g: g[1].__setitem__(1, "mutasi")), r"O01\.jenis"),
    ("strip_asli", dict(mutate=lambda g: g[1].__setitem__(5, "YA")), r"O01\.V3"),
    ("strip_mutasi", dict(mutate=lambda g: g[2].__setitem__(4, "YA")), r"M01\.V1"),
    ("strip_dikosongkan", dict(mutate=lambda g: g[1].__setitem__(6, "")), r"O01\.V4"),
    ("sel_kurang", dict(mutate=lambda g: g[2].pop()), "jumlah sel"),
    ("ya_kecil", dict(over={"O01": {"V1": "ya"}}), r"O01\.V1"),
    ("kosong", dict(over={"O01": {"V1": ""}}), r"O01\.V1"),
    ("bukan_ya_tidak", dict(over={"M01": {"V3": "YES"}}), r"M01\.V3"),
    ("tidak_tanpa_alasan", dict(over={"M01": {"V3": "TIDAK"}}), "alasan kosong"),
    ("tidak_alasan_spasi", dict(over={"O01": {"V1": "TIDAK", "alasan": "  "}}), "alasan kosong"),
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


@pytest.mark.parametrize("kw,match", [(dict(validator="  "), "validator kosong"), (dict(validator=None), "validator kosong"),
                                     (dict(statement=""), "pernyataan")])
def test_import_rejects_missing_attestation(ex, kw, match):
    with pytest.raises(ValueError, match=match):
        _import(ex, _filled(ex), **kw)
    assert not (ex.out / "rec.jsonl").exists()


def test_import_rejects_criteria_hash_in_items(ex):
    doc = json.loads((ex.out / "items.json").read_text(encoding="utf-8"))
    doc["meta"]["criteria"]["sha256"] = "0" * 64
    (ex.out / "items.json").write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA256 kriteria"):
        _import(ex, _filled(ex))


def test_import_rejects_blank_changed_after_export(ex):
    blank = ex.out / "sheet.csv"
    blank.write_bytes(blank.read_bytes().replace(b"M05,mutasi,numeric_value,TIDAK", b"M05,mutasi,numeric_value,YA"))  # V2 diubah di lembar kosong
    assert b"M05,mutasi,numeric_value,YA" in blank.read_bytes()
    with pytest.raises(ValueError, match="lembar kosong"):
        _import(ex, _filled(ex))


def test_import_reports_every_problem(ex):
    filled = _filled(ex, over={"O01": {"V1": "ya"}, "M01": {"V3": "TIDAK"}}, mutate=lambda g: g[2].__setitem__(2, "unit"))
    with pytest.raises(ValueError) as e:
        _import(ex, filled, validator="")
    msg = str(e.value)
    for part in ("validator kosong", r"O01.V1", "M01: ada TIDAK", "M01.family"):
        assert part in msg


def test_import_refuses_overwrite(ex):
    _import(ex, _filled(ex))
    before = (ex.out / "rec.jsonl").read_bytes()
    with pytest.raises(FileExistsError):
        _import(ex, _filled(ex, name="filled2.csv"))
    assert (ex.out / "rec.jsonl").read_bytes() == before


# ------------------------------------------------------------------ himpunan analisis dan kesepakatan

def _rec(item_id, answer_id, **v):
    r = {"item_id": item_id, "jenis": "asli" if item_id.startswith("O") else "mutasi", "answer_id": answer_id, "V1": None, "V2": None, "V3": None, "V4": None, "V5": None}
    r.update(v)
    return r


def _records(v1=None, mut=None):
    """O01(M01, M02), O02(M03), O03(M04), O04(M05); semua YA kecuali yang ditimpa."""
    v1, mut = v1 or {}, mut or {}
    recs = [_rec(f"O0{i}", f"run1:T0{i}", V1=v1.get(f"O0{i}", "YA")) for i in range(1, 5)]
    parent = {"M01": "O01", "M02": "O01", "M03": "O02", "M04": "O03", "M05": "O04"}
    for i, a in MUT_ANSWER.items():
        base = dict(V2="YA", V3="YA", V4="YA", V5="YA")
        recs.append(_rec(i, a, mutated_from_answer_id=f"run1:T0{int(parent[i][1:])}", **{**base, **mut.get(i, {})}))
    return recs


def test_analysis_sets_all_yes():
    s = MC.analysis_sets(_records())
    assert s["S0"] == s["S1"] == s["S2"] == sorted(MUT_ANSWER.values())


def test_analysis_sets_original_not_layak_removes_both_mutants():
    s = MC.analysis_sets(_records(v1={"O01": "TIDAK"}))
    assert s["S0"] == sorted(MUT_ANSWER.values())  # S0 tetap semua mutasi
    assert "M1:T01" not in s["S1"] and "M2:T01" not in s["S1"] and "M1:T01" not in s["S2"] and "M2:T01" not in s["S2"]
    assert s["S1"] == ["M1:T02", "M1:T03", "M1:T05"]


@pytest.mark.parametrize("item,col,in_s1,in_s2", [("M03", "V2", False, False), ("M03", "V3", False, False), ("M03", "V4", True, False), ("M03", "V5", True, False)])
def test_analysis_sets_each_criterion(item, col, in_s1, in_s2):
    s = MC.analysis_sets(_records(mut={item: {col: "TIDAK"}}))
    assert ("M1:T02" in s["S1"]) == in_s1 and ("M1:T02" in s["S2"]) == in_s2 and "M1:T02" in s["S0"]
    assert set(s["S2"]) <= set(s["S1"]) <= set(s["S0"])


def test_analysis_sets_missing_original_is_error():
    with pytest.raises(ValueError, match="tidak ada di rekaman"):
        MC.analysis_sets([r for r in _records() if r["item_id"] != "O02"])


def test_analysis_sets_through_import(ex):
    over = {"O01": {"V1": "TIDAK", "alasan": "x"}, "M04": {"V4": "TIDAK", "alasan": "y"}}
    _import(ex, _filled(ex, over=over))
    s = MC.analysis_sets(labeling._jsonl(ex.out / "rec.jsonl"))
    assert s["S0"] == sorted(MUT_ANSWER.values()) and s["S1"] == ["M1:T02", "M1:T03"] and s["S2"] == ["M1:T02"]  # M05: V2 TIDAK dari mesin


def test_agreement_counts():
    a = _records()
    b = _records(v1={"O02": "TIDAK"}, mut={"M01": {"V3": "TIDAK"}, "M02": {"V3": "TIDAK", "V5": "TIDAK"}, "M05": {"V4": "TIDAK"}})
    r = MC.agreement(a, b)
    assert r["V1"] == {"n": 4, "agree": 3, "disagree": ["O02"]}
    assert r["V3"] == {"n": 5, "agree": 3, "disagree": ["M01", "M02"]}
    assert r["V4"] == {"n": 5, "agree": 4, "disagree": ["M05"]} and r["V5"] == {"n": 5, "agree": 4, "disagree": ["M02"]}
    assert r["disagreeing_items"] == ["M01", "M02", "M05", "O02"]
    assert MC.agreement(a, a)["disagreeing_items"] == []


def test_agreement_counts_only_items_both_rated_and_rejects_other_items():
    a, b = _records(), _records()
    b[0]["V1"] = None  # penilai kedua tidak menilai O01
    assert MC.agreement(a, b)["V1"] == {"n": 3, "agree": 3, "disagree": []}
    with pytest.raises(ValueError, match="tidak sama"):
        MC.agreement(a, b[:-1])


# ------------------------------------------------------------------ laporan Markdown (rekaman SINTETIS, bukan data penelitian)

REP_PROV = {"validator": "Validator Uji", "statement": 'Saya mengisi sendiri "tanpa" alat AI.', "imported_at": "2026-11-27T12:00:00+00:00",
            "sheet_sha256": "a" * 64, "blank_sha256": "b" * 64, "criteria_sha256": FROZEN}
# (item_id, answer_id, kasus, family, asal, V1, V2, V3, V4, V5, alasan): O01(M01, M02), O02(M03), O03 dengan V1 TIDAK (M04, M05)
REP_ROWS = [("O01", "A1", "C1", None, None, "YA", None, None, None, None, ""),
            ("M01", "B1", "C1", "negation", "A1", None, "YA", "YA", "YA", "YA", ""),
            ("M02", "B2", "C1", "numeric_value", "A1", None, "YA", "YA", "TIDAK", "YA", "V4: nilai lama tertinggal"),
            ("O02", "A2", "C1", None, None, "YA", None, None, None, None, ""),
            ("M03", "B3", "C1", "numeric_value", "A2", None, "YA", "YA", "YA", "TIDAK", "V5: tidak\r\nwajar"),
            ("O03", "A3", "C2", None, None, "TIDAK", None, None, None, None, "V1: fakta tidak ada di halaman"),
            ("M04", "B4", "C2", "negation", "A3", None, "TIDAK", "TIDAK", "TIDAK", "YA", "V3: kata | salah\nV4: lain"),
            ("M05", "B5", "C2", "clause_deletion", "A3", None, "TIDAK", "YA", "YA", "YA", "")]
REP_V2 = {"M04": "2 blok token berubah (harus 1)", "M05": "baris manifest berstatus SKIP"}  # alasan mesin; butir lain ""


def _rep(over=None):
    """(rekaman, berkas butir) berbentuk keluaran import_sheet/export_sheet; `over` {item_id: {kolom: nilai}} menimpa kolom rekaman."""
    cols = ("item_id", "answer_id", "case_id", "family", "mutated_from_answer_id", "V1", "V2", "V3", "V4", "V5", "alasan")
    recs = [{**dict(zip(cols, row)), "jenis": "asli" if row[0][0] == "O" else "mutasi", **REP_PROV, **(over or {}).get(row[0], {})} for row in REP_ROWS]
    return recs, {"meta": {}, "items": {r["item_id"]: {"v2_alasan": REP_V2.get(r["item_id"], "")} for r in recs}}


def _tbl(md, heading):
    """(kolom, baris) tabel Markdown di bawah `heading`; sel dipisah `|` yang tidak diloloskan, jadi `\\|` tetap utuh di dalam sel."""
    lines = [x for x in md.split(heading, 1)[1].split("\n## ", 1)[0].splitlines() if x.startswith("|")]
    cells = [[c.strip() for c in re.split(r"(?<!\\)\|", x)[1:-1]] for x in lines]
    return cells[0], cells[2:]


def test_report_header_provenance_and_verdict_table():
    recs, doc = _rep()
    before = json.dumps([recs, doc], sort_keys=True)
    md = MC.report_md(recs, doc)
    assert json.dumps([recs, doc], sort_keys=True) == before  # hanya membaca
    assert md.startswith("# Validasi ulang mutasi Track M (split test; pasca-uji)\n")
    heads = [md.index(h) for h in ("## 1. Putusan per kriteria", "## 2. Himpunan analisis per family", "## 3. Mutasi yang keluar dari S1 atau S2",
                                   "## 4. Butir dengan putusan TIDAK beserta alasan")]
    assert heads == sorted(heads) and md.index("- Validator:") < heads[0]
    assert f"(SHA256 `{FROZEN}`)" in md and "`docs/kriteria_validasi_mutasi_20261127.md`" in md and "tidak mengubah Tabel 11 maupun H1–H4" in md
    lines = md.splitlines()
    for line in ("- Validator: Validator Uji", f'- Pernyataan validator: "{REP_PROV["statement"]}"', "- Waktu impor: 2026-11-27T12:00:00+00:00",
                 f"- SHA256 lembar terisi: {'a' * 64}", f"- SHA256 lembar kosong: {'b' * 64}", "- Penilai kedua: tidak ada (dicatat sebagai keterbatasan)"):
        assert line in lines
    cols, rows = _tbl(md, "## 1.")
    assert cols == ["kriteria", "pemeriksa", "n", "YA", "TIDAK"]
    assert rows == [["V1", "manusia", "3", "2", "1"], ["V2", "mesin", "5", "3", "2"], ["V3", "manusia", "5", "4", "1"],
                    ["V4", "manusia", "5", "3", "2"], ["V5", "manusia", "5", "4", "1"]]


def test_report_sets_per_family():
    recs, doc = _rep()
    md = MC.report_md(recs, doc)
    cols, rows = _tbl(md, "## 2.")
    assert cols == ["family", "S0", "S1", "S2"]
    assert rows == [["clause_deletion", "1", "0", "0"], ["negation", "2", "1", "1"], ["numeric_value", "2", "2", "0"], ["total", "5", "3", "1"],
                    ["jawaban asli", "3", "2", "1"], ["klaster (pertanyaan)", "2", "1", "1"]]
    assert {k: len(v) for k, v in MC.analysis_sets(recs).items()} == {"S0": 5, "S1": 3, "S2": 1}  # sama dengan himpunan resmi


def test_report_lists_every_failing_condition_of_mutants_outside_s2():
    cols, rows = _tbl(MC.report_md(*_rep()), "## 3.")
    assert cols == ["item_id", "answer_id", "family", "keluar_dari", "sebab"]
    assert rows == [["M02", "B2", "numeric_value", "S2", "V4 TIDAK"], ["M03", "B3", "numeric_value", "S2", "V5 TIDAK"],
                    ["M04", "B4", "negation", "S1", "V1 asli TIDAK (O03); V2 TIDAK; V3 TIDAK; V4 TIDAK"],
                    ["M05", "B5", "clause_deletion", "S1", "V1 asli TIDAK (O03); V2 TIDAK"]]


def test_report_tidak_table_has_machine_reason_and_escapes_cells():
    md = MC.report_md(*_rep())
    cols, rows = _tbl(md, "## 4.")
    assert cols == ["item_id", "jenis", "answer_id", "family", "TIDAK pada", "alasan"]
    assert rows == [["M02", "mutasi", "B2", "numeric_value", "V4", "V4: nilai lama tertinggal"],
                    ["M03", "mutasi", "B3", "numeric_value", "V5", "V5: tidak wajar"],  # \r\n -> satu spasi
                    ["O03", "asli", "A3", "-", "V1", "V1: fakta tidak ada di halaman"],
                    ["M04", "mutasi", "B4", "negation", "V2, V3, V4", r"V3: kata \| salah V4: lain; V2 (mesin): 2 blok token berubah (harus 1)"],
                    ["M05", "mutasi", "B5", "clause_deletion", "V2", "V2 (mesin): baris manifest berstatus SKIP"]]  # alasan validator kosong: hanya alasan mesin
    assert r"kata \| salah" in md and "kata | salah" not in md


def test_report_sections_without_rows_say_so():
    recs, doc = _rep()
    recs, doc["items"] = recs[:2], {k: doc["items"][k] for k in ("O01", "M01")}  # satu asli + satu mutasi, semua YA
    s3, s4 = MC.report_md(recs, doc).split("## 3.")[1].split("## 4.")
    assert "Tidak ada." in s3 and "Tidak ada." in s4 and "|" not in s3 + s4


@pytest.mark.parametrize("key", list(REP_PROV))
def test_report_rejects_nonuniform_provenance(key):
    recs, doc = _rep(over={"M05": {key: "lain"}})
    with pytest.raises(ValueError, match=f"{key} tidak seragam"):
        MC.report_md(recs, doc)


def test_report_rejects_empty_records_and_wrong_criteria_hash():
    with pytest.raises(ValueError, match="tidak seragam"):
        MC.report_md([], {"items": {}})
    recs, doc = _rep(over={r[0]: {"criteria_sha256": "0" * 64} for r in REP_ROWS})  # seragam, tetapi bukan hash beku
    with pytest.raises(ValueError, match="hash beku"):
        MC.report_md(recs, doc)


@pytest.mark.parametrize("what", ["rekaman_kurang", "butir_kurang", "urutan_beda", "id_beda"])
def test_report_rejects_item_list_mismatch(what):
    recs, doc = _rep()
    if what == "rekaman_kurang":
        recs = recs[:-1]
    elif what == "butir_kurang":
        doc["items"].pop("M05")
    elif what == "urutan_beda":
        recs[0], recs[1] = recs[1], recs[0]
    else:
        doc["items"]["O09"] = doc["items"].pop("M05")  # urutan sama, id berbeda
    with pytest.raises(ValueError, match="butir rekaman"):
        MC.report_md(recs, doc)


def _report_cmd(tmp_path, recs, doc):
    _jl(tmp_path / "rec.jsonl", recs)
    (tmp_path / "items.json").write_text(json.dumps(doc), encoding="utf-8")
    out = tmp_path / "sub" / "laporan.md"
    return ["report", "--records", str(tmp_path / "rec.jsonl"), "--items", str(tmp_path / "items.json"), "--out", str(out)], out


def test_cli_report_writes_file_prints_counts_and_refuses_overwrite(tmp_path, capsys):
    recs, doc = _rep()
    cmd, out = _report_cmd(tmp_path, recs, doc)
    assert MC.main(cmd) == 0
    assert json.loads(capsys.readouterr().out) == {"out": str(out), "n": {"S0": 5, "S1": 3, "S2": 1}}
    assert out.read_text(encoding="utf-8") == MC.report_md(recs, doc)
    out.write_text("lama", encoding="utf-8")
    assert MC.main(cmd) == 2 and "GAGAL" in capsys.readouterr().err
    assert out.read_text(encoding="utf-8") == "lama"  # tidak ditimpa


def test_cli_report_inconsistent_records_fail_without_writing(tmp_path, capsys):
    cmd, out = _report_cmd(tmp_path, *_rep(over={"M05": {"sheet_sha256": "lain"}}))
    assert MC.main(cmd) == 2 and "sheet_sha256 tidak seragam" in capsys.readouterr().err
    assert not out.exists()


# ------------------------------------------------------------------ halaman HTML offline

@needs_pdftoppm
def test_page_content_escaping_and_offline(ex):
    info = _page(ex)
    page = (ex.out / "p.html").read_text(encoding="utf-8")
    assert (info["groups"], info["items"], info["images"], info["bytes"]) == (4, 9, 5, (ex.out / "p.html").stat().st_size)  # T03 + halaman lawan = 2 gambar
    assert page.count("data:image/png;base64,") == 5 and page.count("(halaman lawan)") == 1
    assert "http" not in page and "<script" not in page.lower() and "<link" not in page.lower() and "@import" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt; &amp; **tebal**" in page and "&lt;b&gt;" in page and "<b>" not in page  # data diloloskan
    assert page.count('lang="id"') == 1 and "Cek mesin V2" in page and page.count("Cek mesin V2") == 5
    assert html.escape(SECTION.strip()) in page and "&lt;bertentangan&gt; &amp; salah" in page  # kriteria verbatim, diloloskan
    assert "Himpunan analisis" not in page and "ACCEPT" not in page  # bagian analisis tidak ikut
    assert "i. klaim didukung kutipan" in page and "Abstain keliru gagal." in page and MC.CRITERIA_SHA256 in page
    assert "<mark>" in page and '<mark class="del">[bagian dihapus]</mark>' in page  # blok berubah dan blok yang dihapus
    pos = [page.index(f'id="{i}"') for i in IDS]
    assert pos == sorted(pos)
    assert "tidak menghasilkan jawaban mutasi" in page  # alasan V2 TIDAK untuk M05 tampak
    for aid in ("run1:T01", "M1:T01"):
        assert aid not in page
    assert not LEAK.search(_strip_images(page)), LEAK.search(_strip_images(page))


@needs_pdftoppm
def test_page_shows_changed_and_original_block_side_by_side(ex):
    _page(ex)
    page = _strip_images((ex.out / "p.html").read_text(encoding="utf-8"))
    m01 = page[page.index('id="M01"'):page.index('id="M02"')]
    assert "<mark>**12 (dua belas)</mark> bulan**" in m01  # blok token yang berubah (bulan** tidak berubah)
    assert '<td class="txt">**6 (enam)</td><td class="txt">**12 (dua belas)</td>' in m01  # blok asli di sampingnya
    assert "Blok asli" in m01 and "Blok mutasi" in m01 and "anchor_page_opposite" in m01 and 'hlm. 1: &quot;kutipan&quot;' in m01
    m02 = page[page.index('id="M02"'):page.index('id="O02"')]
    assert "<mark>tidak</mark>" in m02 and "<em>(tidak ada)</em>" in m02  # penyisipan murni: blok asli kosong


def test_page_refuses_pdf_sha_mismatch(env):
    _jl(env.cases, [{**r, "source_pdf_sha256": "0" * 64} for r in labeling._jsonl(env.cases)])
    env.export()  # berkas butir merekam hash kasus yang sudah diubah, jadi yang gagal adalah pemeriksaan PDF
    with pytest.raises(ValueError, match="SHA256 PDF tidak cocok"):
        _page(env)
    assert not (env.out / "p.html").exists()


@pytest.mark.parametrize("which", ["mutants", "labels", "cases"])
def test_page_refuses_inputs_changed_since_export(ex, which):
    p = getattr(ex, which)
    p.write_text(p.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="berubah sejak lembar diekspor"):
        _page(ex)
    assert not (ex.out / "p.html").exists()


def test_page_refuses_changed_criteria_and_overwrite(ex):
    ex.crit.write_text(CRIT + "x", encoding="utf-8")
    with pytest.raises(ValueError, match="hash beku"):
        _page(ex)
    ex.crit.write_text(CRIT, encoding="utf-8")
    (ex.out / "p.html").write_text("lama", encoding="utf-8")
    with pytest.raises(FileExistsError):
        _page(ex)
    assert (ex.out / "p.html").read_text(encoding="utf-8") == "lama"


def test_page_needs_kriteria_section(env, monkeypatch):
    other = env.d / "lain.md"
    other.write_text("# Judul\n\nTanpa bagian itu.\n", encoding="utf-8")
    monkeypatch.setattr(MC, "CRITERIA_SHA256", _sha(other))
    env.export(criteria_md=other)
    with pytest.raises(ValueError, match="Kriteria"):
        _page(env, criteria_md=other)


def test_page_rejects_bad_source_page(env):
    _jl(env.cases, [{**r, "source_page": None} if r["case_id"] == "T01" else r for r in labeling._jsonl(env.cases)])
    env.export()
    with pytest.raises(ValueError, match="source_page"):
        _page(env)


# ------------------------------------------------------------------ CLI

@needs_pdftoppm
def test_cli_roundtrip_and_exit_codes(env, capsys):
    exp = ["export", "--mutants", str(env.mutants), "--labels-all", str(env.labels), "--splits", str(env.splits), "--manifest", str(env.manifest),
           "--cases", str(env.cases), "--criteria", str(env.crit), "--out-csv", str(env.out / "sheet.csv"), "--out-items", str(env.out / "items.json")]
    assert MC.main(exp) == 0 and json.loads(capsys.readouterr().out)["mutasi"] == 5
    assert MC.main(exp) == 2 and "GAGAL" in capsys.readouterr().err  # tidak menimpa
    pg = ["page", "--items", str(env.out / "items.json"), "--mutants", str(env.mutants), "--labels-all", str(env.labels), "--cases", str(env.cases),
          "--protocol", str(env.protocol), "--criteria", str(env.crit), "--pdf-dir", str(env.pdfs), "--out", str(env.out / "p.html"), "--dpi", "30"]
    assert MC.main(pg) == 0
    so = capsys.readouterr().out
    assert json.loads(so[: so.rindex("}") + 1])["images"] == 5 and MC.NOTE in so
    filled = _filled(env)
    imp = ["import", "--filled", str(filled), "--blank", str(env.out / "sheet.csv"), "--items", str(env.out / "items.json"), "--validator", "V",
           "--statement", "S", "--out", str(env.out / "rec.jsonl")]
    assert MC.main(imp) == 0 and json.loads(capsys.readouterr().out)["n"] == 9
    assert MC.main(imp) == 2 and "GAGAL" in capsys.readouterr().err
    assert MC.main(["sets", "--records", str(env.out / "rec.jsonl")]) == 0
    sets = json.loads(capsys.readouterr().out)
    assert sets["n"] == {"S0": 5, "S1": 4, "S2": 4}
    assert MC.main(["import", "--filled", str(filled), "--blank", str(env.out / "sheet.csv"), "--items", str(env.out / "items.json"), "--validator", "",
                    "--statement", "S", "--out", str(env.out / "rec2.jsonl")]) == 2 and "validator kosong" in capsys.readouterr().err


# ------------------------------------------------------------------ data nyata (hanya dibaca; keluaran ke tmp)

REAL = {"mutants_jsonl": "data/labels/mutants.jsonl", "labels_all_jsonl": "data/labels/labels_all.jsonl", "splits_json": "data/results/I/splits.json",
        "manifest_csv": "data/labels/mutants_manifest.csv", "cases_jsonl": "data/cases/questions_draft.jsonl", "criteria_md": "docs/kriteria_validasi_mutasi_20261127.md"}
needs_real = pytest.mark.skipif(not all((REPO / p).exists() for p in REAL.values()), reason="data nyata tidak ada")


def test_frozen_hash_constant():
    assert MC.CRITERIA_SHA256 == FROZEN
    p = REPO / REAL["criteria_md"]
    if p.exists():
        assert _sha(p) == FROZEN


@needs_real
def test_real_split_facts(tmp_path):
    real = {k: REPO / v for k, v in REAL.items()}
    info = MC.export_sheet(**real, out_csv=tmp_path / "s.csv", out_items_json=tmp_path / "i.json", now=NOW)
    assert (info["asli"], info["mutasi"]) == (19, 34)
    items = json.loads((tmp_path / "i.json").read_text(encoding="utf-8"))["items"]
    assert Counter(Counter(v["original_item_id"] for v in items.values() if v["jenis"] == "mutasi").values()) == {2: 15, 1: 4}
    by = {r["answer_id"]: r for r in labeling._jsonl(real["labels_all_jsonl"])}
    muts = {r["answer_id"]: r for r in labeling._jsonl(real["mutants_jsonl"])}
    for v in items.values():
        if v["jenis"] == "mutasi":  # syarat V2 (a): tepat satu blok token berdekatan, pada ke-34 mutasi
            assert len(MC._opcodes(by[v["mutated_from_answer_id"]]["answer"], muts[v["answer_id"]]["answer"])) == 1
    # V2 (b): dua baris manifest tidak cocok dengan mutasi yang dijalankan (cacat pencatatan `perubahan`, bukan cacat mutasi)
    assert sorted(v["answer_id"] for v in items.values() if v.get("cek_mesin_V2") == "TIDAK") == ["M1:T49", "M1:T52"] and info["v2_YA"] == 32
    text = (tmp_path / "s.csv").read_text(encoding="utf-8-sig") + re.sub(r'"path": "[^"]*"', '"path": ""', (tmp_path / "i.json").read_text(encoding="utf-8"))
    assert not LEAK.search(text)


@needs_real
@pytest.mark.skipif(not os.environ.get("TA_RAG_PDF_DIR") or shutil.which("pdftoppm") is None, reason="set TA_RAG_PDF_DIR dan pasang pdftoppm")
def test_real_page(tmp_path):
    real = {k: REPO / v for k, v in REAL.items()}
    MC.export_sheet(**real, out_csv=tmp_path / "s.csv", out_items_json=tmp_path / "i.json", now=NOW)
    info = MC.build_page(tmp_path / "i.json", real["mutants_jsonl"], real["labels_all_jsonl"], real["cases_jsonl"], REPO / "config" / "protocol.json",
                         real["criteria_md"], os.environ["TA_RAG_PDF_DIR"], tmp_path / "p.html", dpi=30)
    assert (info["groups"], info["items"], info["images"]) == (19, 53, 19)
    page = _strip_images((tmp_path / "p.html").read_text(encoding="utf-8"))
    assert not LEAK.search(page) and "http" not in page and "<script" not in page.lower()
