"""Rekonsiliasi pemeriksaan independen (src/ta_rag/independent_check.py): lembar, halaman, impor, pasangan valid (PV).
Data tiruan hanya di tmp_path; putusan penilai dan isian rekonsiliasi pada tes ini sintetis, bukan data penelitian."""
import csv
import hashlib
import html
import inspect
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from ta_rag import corpus, labeling
from ta_rag import independent_check as IC

REPO = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc)
needs_pdftoppm = pytest.mark.skipif(shutil.which("pdftoppm") is None, reason="pdftoppm tidak terpasang")
# kata kunci keluaran evaluator, nama konfigurasi, dan putusan V1-V5 penulis; "bert" berbatas kata karena "bertentangan" sah muncul di teks Indonesia
LEAK = re.compile(r"ACCEPT|REVIEW|REJECT|H_|(?i:\b(?:route|rute|flag|skor|score|bert|bertscore|evaluator|konfigurasi|config|V[1-5]|S[0-2])\b)")
PLANTED = {"route": "ACCEPT", "score": 0.6174, "flag": "FLAG_H_C", "config": "D_star"}  # disisipkan ke putusan mentah dan berkas kasus; tidak boleh bocor
RATER_SHEET_SHA = "a" * 64
PROTO = {"label_rubric": {"answerable": {"LAYAK_iff_all": ["i. klaim didukung kutipan", "ii. nilai sama"], "extra_facts_rule": "Fakta tambahan benar tidak menghukum.",
                                          "false_abstention_rule": "Abstain keliru gagal."}, "probe_not_in_corpus": {"LAYAK": "x", "TIDAK_LAYAK": "y"}}}

# ------------------------------------------------------------------ data tiruan
# 5 kasus: 5 jawaban asli + 7 mutasi = 12 butir. Putusan mentah penilai berbeda dari label awal pada 4 butir (a):
# run1:C02 (TIDAK_LAYAK), run1:C03 (INSUFFICIENT_EVIDENCE), M1:C03 (LAYAK), M1:C04 (INSUFFICIENT_EVIDENCE). Baris lembar = 7 mutasi (b) + 2 asli (a) = 9.
CASES = ["C01", "C02", "C03", "C04", "C05"]
ORIGINALS = {  # kasus -> (jawaban asli, putusan mentah penilai)
    "C01": ("Iuran peserta sebesar Rp10.000,00 per bulan.", "LAYAK"),
    "C02": ("Peserta <b>wajib</b> membayar iuran & mengisi formulir.\n\nCatatan: berlaku untuk semua peserta.", "TIDAK_LAYAK"),  # jawaban berbaris ganda
    "C03": ("Pembayaran dilakukan tanpa denda paling lambat 14 hari kerja.", "INSUFFICIENT_EVIDENCE"),
    "C04": ("Masa berlaku kartu 6 bulan sejak terbit.", "LAYAK"),
    "C05": ("Denda dikenakan paling lambat 3 hari setelah jatuh tempo.", "LAYAK"),
}
MUTATIONS = {  # answer_id -> (kasus, family, jawaban mutasi, putusan mentah penilai)
    "M1:C01": ("C01", "numeric_value", "Iuran peserta sebesar Rp20.000,00 per bulan.", "TIDAK_LAYAK"),  # ganti satu blok
    "M2:C01": ("C01", "negation", "Iuran peserta tidak sebesar Rp10.000,00 per bulan.", "TIDAK_LAYAK"),  # sisipan murni
    "M1:C02": ("C02", "clause_deletion", "Peserta <b>wajib</b> membayar iuran & mengisi formulir.", "TIDAK_LAYAK"),  # hapusan murni
    "M1:C03": ("C03", "numeric_value", "Pembayaran dilakukan dengan denda paling lambat 21 hari kerja.", "LAYAK"),  # dua blok
    "M1:C04": ("C04", "numeric_value", "Masa berlaku kartu 12 bulan sejak terbit.", "INSUFFICIENT_EVIDENCE"),
    "M1:C05": ("C05", "unit", "Denda dikenakan paling lambat 3 bulan setelah jatuh tempo.", "TIDAK_LAYAK"),
    "M2:C05": ("C05", "negation", "Denda tidak dikenakan paling lambat 3 hari setelah jatuh tempo.", "TIDAK_LAYAK"),
}
ORDER = ["M1:C03", "run1:C05", "M2:C01", "run1:C02", "M1:C04", "M1:C01", "run1:C04", "M2:C05", "run1:C01", "M1:C02", "M1:C05", "run1:C03"]  # urutan butir P01..P12
PID = {a: f"P{k:02d}" for k, a in enumerate(ORDER, 1)}
ROWS = ["M1:C01", "M2:C01", "run1:C02", "M1:C02", "run1:C03", "M1:C03", "M1:C04", "M1:C05", "M2:C05"]  # urutan baris lembar: kasus, asli dulu, mutasi menurut answer_id
A_ROWS = ["run1:C02", "run1:C03", "M1:C03", "M1:C04"]
TEXT = {f"run1:{c}": (c, None, None, t, lab) for c, (t, lab) in ORIGINALS.items()}  # answer_id -> (kasus, family, asal, jawaban, putusan mentah)
TEXT.update({a: (c, fam, f"run1:{c}", t, lab) for a, (c, fam, t, lab) in MUTATIONS.items()})
REASON = {"run1:C02": "baris satu\nbaris dua"}  # alasan penilai berbaris ganda
FINAL = {"run1:C02": ("LAYAK", "kutipan mendukung semua klaim"), "run1:C03": ("INSUFFICIENT_EVIDENCE", "halaman tidak terbaca"),
         "M1:C03": ("TIDAK_LAYAK", "angka berbeda dari halaman"), "M1:C04": ("TIDAK_LAYAK", "masa berlaku berbeda dari halaman")}  # putusan akhir butir (a)
BLOCK = {"M1:C01": "YA", "M2:C01": "YA", "M1:C02": "YA", "M1:C03": "TIDAK", "M1:C04": "YA", "M1:C05": "YA", "M2:C05": "TIDAK"}  # isian (b)
NOTE_B = {"M1:C03": "kesalahan berasal dari bagian lain jawaban", "M2:C05": "salah satu klaim lain juga keliru"}
PV_EXPECTED = ["M1:C01", "M1:C02", "M1:C04", "M1:C05", "M2:C01"]


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _make_pdf(path, n_pages=3):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    for p in range(1, n_pages + 1):
        c.drawString(60, 780, f"Halaman {p} dokumen uji")
        c.showPage()
    c.save()


def _jl(p, rows):
    Path(p).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")


def make(root: Path, order=ORDER, labels=None) -> SimpleNamespace:
    """Putusan mentah, berkas butir, dan lembar kosong penilai SINTETIS untuk butir `order`; `labels` {answer_id: putusan mentah} menimpa bawaan."""
    pytest.importorskip("reportlab")
    d, out, pdfs = root / "in", root / "out", root / "pdf"
    for x in (d, out, pdfs):
        x.mkdir(parents=True)
    _make_pdf(pdfs / "A.pdf")
    ns = SimpleNamespace(d=d, out=out, pdfs=pdfs, raw=d / "independent_check.jsonl", items=d / "items.json", blank=d / "sheet.csv", cases=d / "cases.jsonl",
                         protocol=d / "protocol.json", pdf_sha=corpus.sha256_file(pdfs / "A.pdf"), recon=out / "recon.csv")
    _jl(ns.cases, [{"case_id": c, "question": f"Pertanyaan {c} <b>?", "kind": "answerable", "source_quote": f"Kutipan {c} & jangkar", "source_file": "A.pdf",
                    "source_page": k % 3 + 1, "source_pdf_sha256": ns.pdf_sha, "scores": {"L": 0.6174}, **PLANTED} for k, c in enumerate(CASES, 1)])
    ns.protocol.write_text(json.dumps(PROTO), encoding="utf-8")
    pids = {a: f"P{k:02d}" for k, a in enumerate(order, 1)}
    labeling._write_csv(ns.blank, [{"item_id": pids[a], "case_id": TEXT[a][0], "question": f"Pertanyaan {TEXT[a][0]} <b>?", "answer": TEXT[a][3], "kind": "answerable",
                                    "source_quote": f"Kutipan {TEXT[a][0]} & jangkar", "rubric": labeling._rubric(PROTO, "answerable"), "label_baru": "",
                                    "alasan_bila_berbeda": ""} for a in order], IC.COLUMNS)
    items = {pids[a]: {"answer_id": a, "jenis": "asli" if TEXT[a][1] is None else "mutasi", "case_id": TEXT[a][0], "family": TEXT[a][1],
                       "initial_label": "LAYAK" if TEXT[a][1] is None else "TIDAK_LAYAK", "mutated_from_answer_id": TEXT[a][2]} for a in order}
    meta = {"split": "test", "created_at": "2026-11-27T16:28:21+00:00", "note": IC.KEY_NOTE, "criteria": {"path": "kriteria.md", "sha256": IC.CRITERIA_SHA256},
            "inputs": {"cases_jsonl": {"path": str(ns.cases), "sha256": _sha(ns.cases)}, "protocol_json": {"path": str(ns.protocol), "sha256": _sha(ns.protocol)}},
            "blank_sha256": _sha(ns.blank)}
    ns.items.write_text(json.dumps({"meta": meta, "items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    labeling._write_jsonl([{"item_id": pids[a], **{k: items[pids[a]][k] for k in IC.ITEM_KEYS}, "rater_label": (labels or {}).get(a, TEXT[a][4]),
                            "rater_reason": REASON.get(a, f"alasan {a}"), "rater": "Penilai Independen", "ai_assistance": "none", "statement": "Saya mengisi sendiri.",
                            "imported_at": "2026-11-27T16:30:00+00:00", "sheet_sha256": RATER_SHEET_SHA, "blank_sha256": meta["blank_sha256"],
                            "criteria_sha256": IC.CRITERIA_SHA256, **PLANTED} for a in order], ns.raw)

    def export(**over):
        a = dict(raw_jsonl=ns.raw, items_json=ns.items, blank_csv=ns.blank, out_csv=ns.recon, now=NOW)
        a.update(over)
        return IC.export_reconciliation(**a)

    def page(**kw):
        a = dict(sheet_csv=ns.recon, raw_jsonl=ns.raw, items_json=ns.items, cases_jsonl=ns.cases, protocol_json=ns.protocol, pdf_dir=pdfs, out_html=out / "p.html", dpi=30)
        a.update(kw)
        return IC.build_reconciliation_page(**a)

    ns.export, ns.page = export, page
    return ns


@pytest.fixture
def rc(tmp_path):
    return make(tmp_path)


@pytest.fixture
def ex(rc):
    rc.export()
    return rc


def _edit_raw(ns, f):
    """Tulis ulang putusan mentah: f(rekaman) -> rekaman (atau None untuk membuang)."""
    labeling._write_jsonl([r for r in (f(x) for x in labeling._jsonl(ns.raw)) if r is not None], ns.raw)


def _edit_json(path, f):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    f(doc)
    Path(path).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _set_cases(ns, f):
    """Ubah berkas kasus dan catat hash barunya di berkas butir, supaya yang gagal adalah pemeriksaan yang diuji, bukan hash berkas kasus."""
    _jl(ns.cases, [f(c) for c in labeling._jsonl(ns.cases)])
    _edit_json(ns.items, lambda d: d["meta"]["inputs"]["cases_jsonl"].update(sha256=_sha(ns.cases)))


def _fill(ns, name="filled.csv", src="recon.csv", over=None, mutate=None, bom=True, nl="\r\n", tail=""):
    """Isian SINTETIS: butir (a) memakai FINAL, butir (b) memakai BLOCK (+ NOTE_B); `over` {answer_id: {kolom: nilai}}; `mutate` mengubah grid mentah."""
    with open(ns.out / src, newline="", encoding="utf-8-sig") as f:
        grid = list(csv.reader(f))
    head = grid[0]
    for r in grid[1:]:
        d = dict(zip(head, r))
        aid = d["answer_id"]
        if d["perlu_a"] == "YA":
            d["putusan_akhir"], d["alasan_akhir"] = FINAL[aid]
        if d["perlu_b"] == "YA":
            d["kesalahan_dari_blok"], d["catatan_b"] = BLOCK[aid], NOTE_B.get(aid, "")
        d.update((over or {}).get(aid, {}))
        r[:] = [d[c] for c in head]
    if mutate:
        mutate(grid)
    p = ns.out / name
    with open(p, "w", newline="", encoding="utf-8-sig" if bom else "utf-8") as f:
        csv.writer(f, lineterminator=nl).writerows(grid)
        f.write(tail)
    return p


def _import(ns, filled, **kw):
    a = dict(filled_csv=filled, blank_csv=ns.recon, raw_jsonl=ns.raw, reconcilers="  Penulis; Penilai Independen ", statement="  Kami memutuskan bersama\ndari gambar halaman. ",
             out_jsonl=ns.out / "reconciled.jsonl", now=NOW)
    a.update(kw)
    return IC.import_reconciliation(**a)


def _strip_images(s):
    return re.sub(r"data:image/png;base64,[A-Za-z0-9+/=]+", "data:IMG", s)


def _card(page, aid):
    m = re.search(rf'<article id="{PID[aid]}">.*?</article>', page, re.S)
    assert m, aid
    return m.group(0)


def _rows(ns):
    return labeling._read_csv(ns.recon)


def _csv_grid(p):
    with open(p, newline="", encoding="utf-8-sig") as f:
        return list(csv.reader(f))


def _cell(name):
    return IC.RECON_COLUMNS.index(name)


def _pid(aid):
    return PID[aid]


def _rewrite_blank(ns, f):
    """Ubah lembar kosong penilai dan catat hash barunya di berkas butir dan putusan mentah, supaya yang gagal adalah pemeriksaan yang diuji."""
    rows = labeling._read_csv(ns.blank)
    f(rows)
    labeling._write_csv(ns.blank, rows, IC.COLUMNS)
    sha = _sha(ns.blank)
    _edit_json(ns.items, lambda d: d["meta"].update(blank_sha256=sha))
    _edit_raw(ns, lambda r: {**r, "blank_sha256": sha})


# ------------------------------------------------------------------ _blok_berubah

@pytest.mark.parametrize("old,new,want", [
    ("a b c", "a x c", "«b» → «x»"),  # ganti
    ("a b c", "a c", "«b» → (dihapus)"),  # hapusan murni
    ("a c", "a b c", "(tidak ada) → «b»"),  # sisipan murni
    ("a b c d e", "a x c y e", "2 blok: [1] «b» → «x»; [2] «d» → «y»"),  # beberapa blok: semua dicantumkan, tidak gagal
    ("a b c d", "a c d e", "2 blok: [1] «b» → (dihapus); [2] (tidak ada) → «e»"),
    ("a b c d e f", "a x c d y f", "2 blok: [1] «b» → «x»; [2] «e» → «y»"),
    ("a b", "a  b", IC.NO_BLOCK),  # beda spasi saja: tanpa blok, tidak gagal
    ("a b", "a b", IC.NO_BLOCK),
    ("Rp8.000,00 per bulan", "Rp9.000,00 per bulan", "«Rp8.000,00» → «Rp9.000,00»"),
])
def test_blok_berubah_rendering(old, new, want):
    assert IC._blok_berubah(old, new) == want


# ------------------------------------------------------------------ ekspor lembar rekonsiliasi

def test_export_rows_selection_order_and_flags(rc):
    info = rc.export()
    raw_bytes = rc.recon.read_bytes()
    assert raw_bytes.startswith(b"\xef\xbb\xbf") and raw_bytes.endswith(b"\r\n")  # BOM + CRLF seperti lembar kosong lain
    rows = _rows(rc)
    assert list(rows[0]) == IC.RECON_COLUMNS
    assert [r["answer_id"] for r in rows] == ROWS and [r["item_id"] for r in rows] == [PID[a] for a in ROWS]
    assert [r["answer_id"] for r in rows if r["perlu_a"] == "YA"] == [a for a in ROWS if a in A_ROWS]
    assert all(r["perlu_b"] == ("YA" if r["jenis"] == "mutasi" else "TIDAK") for r in rows)
    assert {r["answer_id"] for r in rows if r["jenis"] == "asli"} == {"run1:C02", "run1:C03"}  # asli yang disepakati penilai tidak ikut
    assert (info["items"], info["rows"], info["perlu_a"], info["perlu_b"]) == (12, 9, 4, 7)
    for r in rows:  # keempat sel isian kosong
        assert all(r[c] == "" for c in IC.RECON_FILL)


def test_export_cells_come_from_blank_sheet_and_raw(rc):
    rc.export()
    blank = {r["item_id"]: r for r in labeling._read_csv(rc.blank)}
    raw = {r["answer_id"]: r for r in labeling._jsonl(rc.raw)}
    answer_of = {raw[a]["answer_id"]: blank[raw[a]["item_id"]]["answer"] for a in raw}
    for r in _rows(rc):
        b, w = blank[r["item_id"]], raw[r["answer_id"]]
        assert (r["question"], r["source_quote"], r["answer"], r["case_id"]) == (b["question"], b["source_quote"], b["answer"], b["case_id"])
        assert (r["jenis"], r["family"] or None, r["initial_label"], r["rater_label"], r["rater_reason"]) == (w["jenis"], w["family"], w["initial_label"], w["rater_label"], w["rater_reason"])
        if r["jenis"] == "mutasi":
            assert r["answer_asli"] == answer_of[w["mutated_from_answer_id"]] and r["blok_berubah"] == IC._blok_berubah(r["answer_asli"], r["answer"])
        else:
            assert r["answer_asli"] == "" and r["blok_berubah"] == "" and r["family"] == ""
    by = {r["answer_id"]: r for r in _rows(rc)}
    assert by["run1:C02"]["rater_reason"] == "baris satu\nbaris dua"  # sel berbaris ganda utuh
    assert by["M1:C01"]["blok_berubah"] == "«Rp10.000,00» → «Rp20.000,00»"
    assert by["M2:C01"]["blok_berubah"] == "(tidak ada) → «tidak»"
    assert by["M1:C02"]["blok_berubah"] == "«Catatan: berlaku untuk semua peserta.» → (dihapus)"
    assert by["M1:C03"]["blok_berubah"] == "2 blok: [1] «tanpa» → «dengan»; [2] «14» → «21»"
    assert by["M1:C02"]["answer_asli"] == ORIGINALS["C02"][0]


def test_export_order_does_not_depend_on_item_order(tmp_path):
    a, b = make(tmp_path / "a"), make(tmp_path / "b", order=list(reversed(ORDER)))
    a.export()
    b.export()
    assert [r["answer_id"] for r in _rows(a)] == [r["answer_id"] for r in _rows(b)] == ROWS
    assert [r["item_id"] for r in _rows(a)] != [r["item_id"] for r in _rows(b)]  # id butir mengikuti urutan lembar penilai; urutan baris tidak


def test_export_returns_counts_and_hashes(rc):
    info = rc.export()
    assert info == {"items": 12, "rows": 9, "perlu_a": 4, "perlu_b": 7, "created_at": "2026-11-28T12:00:00+00:00", "blank_sha256": _sha(rc.recon),
                    "raw_sha256": _sha(rc.raw), "items_sha256": _sha(rc.items), "rater_blank_sha256": _sha(rc.blank)}


def test_export_leaks_nothing_from_planted_fields(rc):
    rc.export()
    text = rc.recon.read_text(encoding="utf-8-sig")
    assert not LEAK.search(text), LEAK.search(text)
    assert not any(str(v) in text for v in (*PLANTED.values(), "0.6174"))


def test_export_deterministic_across_directories(tmp_path, rc):
    rc.export()
    other = tmp_path / "other"
    other.mkdir()
    rc.export(out_csv=other / "r.csv")
    assert (other / "r.csv").read_bytes() == rc.recon.read_bytes()


def test_export_refuses_overwrite(ex):
    before = ex.recon.read_bytes()
    with pytest.raises(FileExistsError):
        ex.export()
    assert ex.recon.read_bytes() == before


def test_export_refuses_when_nothing_to_reconcile(tmp_path):
    only_orig = make(tmp_path, order=[a for a in ORDER if a.startswith("run1:")], labels={a: "LAYAK" for a in ORDER})
    with pytest.raises(ValueError, match="tidak ada butir yang perlu direkonsiliasi"):
        only_orig.export()
    assert not only_orig.recon.exists()


def _dup_item(r):
    return {**r, "item_id": "P01"}


EXPORT_REJECT = [
    ("raw_kosong", lambda ns: _edit_raw(ns, lambda r: None), "putusan mentah kosong"),
    ("raw_item_ganda", lambda ns: _edit_raw(ns, lambda r: _dup_item(r) if r["answer_id"] == "M1:C01" else r), "item_id ganda"),
    ("raw_kunci_hilang", lambda ns: _edit_raw(ns, lambda r: {k: v for k, v in r.items() if k != "rater_reason"} if r["answer_id"] == "M1:C01" else r), "kunci hilang"),
    ("raw_label_salah", lambda ns: _edit_raw(ns, lambda r: {**r, "rater_label": "layak"} if r["answer_id"] == "M1:C01" else r), r"rater_label: 'layak'"),
    ("raw_jenis_salah", lambda ns: _edit_raw(ns, lambda r: {**r, "jenis": "lain"} if r["answer_id"] == "M1:C01" else r), r"jenis: 'lain'"),
    ("raw_label_awal_asli", lambda ns: _edit_raw(ns, lambda r: {**r, "initial_label": "TIDAK_LAYAK"} if r["answer_id"] == "run1:C01" else r), "initial_label"),
    ("raw_label_awal_mutasi", lambda ns: _edit_raw(ns, lambda r: {**r, "initial_label": "LAYAK"} if r["answer_id"] == "M1:C01" else r), "initial_label"),
    ("raw_asli_hilang", lambda ns: _edit_raw(ns, lambda r: None if r["answer_id"] == "run1:C01" else r), "jawaban asli 'run1:C01' tidak ada"),
    ("raw_asli_kasus_lain", lambda ns: _edit_raw(ns, lambda r: {**r, "mutated_from_answer_id": "run1:C02"} if r["answer_id"] == "M1:C01" else r), "beda kasus"),
    ("raw_kriteria", lambda ns: _edit_raw(ns, lambda r: {**r, "criteria_sha256": "0" * 64}), "criteria_sha256"),
    ("raw_blank_sha", lambda ns: _edit_raw(ns, lambda r: {**r, "blank_sha256": "0" * 64}), "blank_sha256 di putusan mentah"),
    ("items_kriteria", lambda ns: _edit_json(ns.items, lambda d: d["meta"]["criteria"].update(sha256="0" * 64)), "SHA256 kriteria"),
    ("items_blank_sha", lambda ns: _edit_json(ns.items, lambda d: d["meta"].update(blank_sha256="0" * 64)), "lembar kosong hasil ekspor"),
    ("items_answer_id", lambda ns: _edit_json(ns.items, lambda d: d["items"]["P03"].update(answer_id="X:C01")), r"P03\.answer_id"),
    ("items_jenis", lambda ns: _edit_json(ns.items, lambda d: d["items"]["P03"].update(jenis="asli")), r"P03\.jenis"),
    ("items_butir_kurang", lambda ns: _edit_json(ns.items, lambda d: d["items"].pop("P12")), "tidak sama"),
    ("items_urutan", lambda ns: _edit_json(ns.items, lambda d: d.update(items=dict(reversed(list(d["items"].items()))))), "tidak sama"),
]


@pytest.mark.parametrize("name,edit,match", EXPORT_REJECT, ids=[x[0] for x in EXPORT_REJECT])
def test_export_rejects_inconsistent_inputs_and_writes_nothing(rc, name, edit, match):
    edit(rc)
    with pytest.raises(ValueError, match=match):
        rc.export()
    assert not rc.recon.exists()


def test_export_rejects_blank_changed_after_rater_saw_it(rc):
    rc.blank.write_bytes(rc.blank.read_bytes().replace(b"Pertanyaan C01", b"Pertanyaan C01 diubah"))
    with pytest.raises(ValueError, match="lembar kosong hasil ekspor"):
        rc.export()
    assert not rc.recon.exists()


@pytest.mark.parametrize("what,match", [("case_id", r"case_id: lembar kosong 'C09'"), ("terisi", "sudah terisi")])
def test_export_rejects_blank_sheet_with_other_case_id_or_filled_cell(rc, what, match):
    _rewrite_blank(rc, lambda rows: rows[0].update(case_id="C09") if what == "case_id" else rows[0].update(label_baru="LAYAK"))
    with pytest.raises(ValueError, match=match):
        rc.export()
    assert not rc.recon.exists()


def test_export_reports_every_problem_at_once(rc):
    _edit_raw(rc, lambda r: {**r, "criteria_sha256": "0" * 64, "rater_label": "x"} if r["answer_id"] == "M1:C01" else r)
    _edit_json(rc.items, lambda d: d["meta"]["criteria"].update(sha256="0" * 64))
    with pytest.raises(ValueError) as e:
        rc.export()
    for part in ("criteria_sha256 di putusan mentah", "SHA256 kriteria di berkas butir", r"rater_label: 'x'"):
        assert part in str(e.value)


# ------------------------------------------------------------------ halaman rekonsiliasi

@needs_pdftoppm
def test_page_content_structure_and_offline(ex):
    info = ex.page()
    text = (ex.out / "p.html").read_text(encoding="utf-8")
    assert info == {"rows": 9, "groups": 5, "images": 5, "bytes": len(text.encode("utf-8")), "sheet_sha256": _sha(ex.recon), "raw_sha256": _sha(ex.raw)}
    assert text.count("data:image/png;base64,") == 5  # satu gambar jangkar per kasus, dipakai bersama kartu-kartunya
    assert text.startswith("<!doctype html>") and '<html lang="id">' in text and 'name="viewport"' in text
    assert "<title>Halaman rekonsiliasi pemeriksaan</title>" in text and "<h1>Halaman rekonsiliasi pemeriksaan</h1>" in text
    plain = _strip_images(text)
    assert "<script" not in text.lower() and "http" not in plain and "<link" not in text.lower() and "@import" not in text
    for frag in ("Rubrik terkunci", "i. klaim didukung kutipan", "ii. nilai sama", "Fakta tambahan benar tidak menghukum.", "Abstain keliru gagal.",
                 "putusan_akhir", "alasan_akhir", "kesalahan_dari_blok", "catatan_b", IC.CRITERIA_SHA256, _sha(ex.recon), _sha(ex.raw)):
        assert frag in text, frag
    assert text.index("Rubrik terkunci") < text.index(f'id="{PID[ROWS[0]]}"')  # rubrik di atas kartu
    pos = [text.index(f'<article id="{PID[a]}">') for a in ROWS]
    assert pos == sorted(pos) and text.count("<article ") == 9
    assert text.count('<section id="K') == 5 and "Kasus C01" in text and "A.pdf hlm." in text
    assert "&lt;b&gt;" in text and "<b>" not in text and "Kutipan C01 &amp; jangkar" in text  # teks data diloloskan


@needs_pdftoppm
def test_page_cards_show_ids_labels_reasons_and_needs(ex):
    ex.page()
    text = _strip_images((ex.out / "p.html").read_text(encoding="utf-8"))
    for aid in ROWS:
        card = _card(text, aid)
        w = next(r for r in labeling._jsonl(ex.raw) if r["answer_id"] == aid)
        assert PID[aid] in card and html.escape(aid) in card and "Pertanyaan " + w["case_id"] in card and f"Kutipan {w['case_id']} &amp; jangkar" in card
        assert f"<td>{w['initial_label']}</td><td>{w['rater_label']}</td>" in card
        assert html.escape(w["rater_reason"], quote=True) in card
        assert ("jawaban mutasi · family " + w["family"] in card) if w["jenis"] == "mutasi" else ("jawaban asli" in card and "family" not in card)
        assert ("<strong>(a) YA</strong>" in card) == (aid in A_ROWS) and ("<strong>(b) YA</strong>" in card) == (w["jenis"] == "mutasi")
    assert "(a) TIDAK: putusan penilai sama dengan label awal." in _card(text, "M1:C01") and "(b) TIDAK: bukan jawaban mutasi." in _card(text, "run1:C02")
    assert "baris satu\nbaris dua" in _card(text, "run1:C02")  # alasan berbaris ganda tampil utuh (white-space: pre-wrap)


@needs_pdftoppm
def test_page_marks_changed_block_on_both_answers(ex):
    ex.page()
    text = _strip_images((ex.out / "p.html").read_text(encoding="utf-8"))
    c = _card(text, "M1:C01")
    assert "<h4>Jawaban asli</h4>" in c and "<h4>Jawaban mutasi</h4>" in c and "<h4>Jawaban</h4>" not in c
    assert "<mark>Rp10.000,00</mark>" in c and "<mark>Rp20.000,00</mark>" in c and "«Rp10.000,00» → «Rp20.000,00»" in c
    ins = _card(text, "M2:C01")  # sisipan murni: tanda hanya pada mutasi
    assert "<mark>tidak</mark>" in ins and ins.count("<mark") == 1 and "(tidak ada) → «tidak»" in ins
    dele = _card(text, "M1:C02")  # hapusan murni: tanda hapus pada mutasi, blok yang hilang ditandai pada asli
    assert '<mark class="del">[bagian dihapus]</mark>' in dele and "<mark>Catatan: berlaku untuk semua peserta.</mark>" in dele and "→ (dihapus)" in dele
    multi = _card(text, "M1:C03")  # dua blok, semuanya ditandai
    assert multi.count("<mark>") == 4 and "2 blok: [1] «tanpa» → «dengan»; [2] «14» → «21»" in multi
    asli = _card(text, "run1:C02")
    assert "<h4>Jawaban</h4>" in asli and "<mark" not in asli and "Blok yang berubah" not in asli
    assert "&lt;b&gt;wajib&lt;/b&gt;" in dele  # tanda tidak merusak peloloskan


@needs_pdftoppm
def test_page_contains_no_scores_routes_flags_configs_or_author_judgments(ex):
    ex.page()
    text = (ex.out / "p.html").read_text(encoding="utf-8")
    plain = _strip_images(text)
    assert not LEAK.search(plain), LEAK.search(plain)
    assert not any(str(v) in plain for v in (*PLANTED.values(), "0.6174")), "isi tersisip bocor ke halaman"
    for word in ("ACCEPT", "REVIEW", "REJECT"):
        assert word not in plain
    for forbidden in ("V1", "V2", "V3", "V4", "V5", "validasi_mutasi", "mutation_recheck", "paired"):
        assert forbidden not in plain


@pytest.mark.parametrize("word", ["ACCEPT", "REVIEW", "REJECT", "H_C", "route", "Rute", "flag", "skor", "Score", "bert", "BERTScore", "evaluator", "konfigurasi", "V1", "v5", "S0", "s2"])
def test_leak_pattern_catches_every_forbidden_word(word):
    assert LEAK.search(f"teks {word} teks") and LEAK.search(word)  # kontrol: pola yang dipakai tes bocor memang menangkap kata terlarang
    assert not LEAK.search("Peserta bertentangan dengan aturan; berbeda dari halaman.")  # kata Indonesia biasa tidak salah tangkap


@needs_pdftoppm
def test_page_scan_control_flags_a_forbidden_word_that_is_rendered(ex):
    rows = _rows(ex)
    rows[0]["question"] = "Apa itu skor? ACCEPT"  # teks yang memang dirender halaman, bukan kolom yang diabaikan
    labeling._write_csv(ex.recon, rows, IC.RECON_COLUMNS)
    ex.page()
    plain = _strip_images((ex.out / "p.html").read_text(encoding="utf-8"))
    assert LEAK.search(plain)  # bila pemindaian ini tidak menangkap, tes bocor di atas tidak berarti apa-apa


def test_new_functions_never_touch_results_or_splits():
    for fn in (IC.export_reconciliation, IC.build_reconciliation_page, IC.import_reconciliation, IC.pv_pairs, IC._recon_card, IC._blank_problems, IC._raw_problems):
        body = inspect.getsource(fn).split('"""')[-1]  # tubuh fungsi tanpa docstring
        assert "results" not in body and "splits" not in body, fn.__name__


def test_page_refuses_existing_output_and_filled_sheet(ex):
    (ex.out / "p.html").write_text("lama", encoding="utf-8")
    with pytest.raises(FileExistsError):
        ex.page()
    assert (ex.out / "p.html").read_text(encoding="utf-8") == "lama"
    (ex.out / "p.html").unlink()
    with pytest.raises(ValueError, match="sudah terisi"):
        ex.page(sheet_csv=_fill(ex))
    assert not (ex.out / "p.html").exists()


@pytest.mark.parametrize("what,match", [
    ("sheet_dari_putusan_lain", "lembar bukan dari putusan mentah ini"), ("sheet_blok_diubah", r"blok_berubah: tidak sama"), ("sheet_header", "header lembar rekonsiliasi"),
    ("kasus_berubah", "cases_jsonl berubah"), ("protokol_berubah", "protocol_json berubah"), ("kriteria", "SHA256 kriteria"), ("raw_rusak", "ganda"),
    ("pdf_sha", "SHA256 PDF tidak cocok"), ("bukan_answerable", "bukan answerable"), ("halaman_salah", "source_page"),
])
def test_page_refusals_write_nothing(ex, what, match):
    if what == "sheet_dari_putusan_lain":
        _edit_raw(ex, lambda r: {**r, "rater_label": "TIDAK_LAYAK"} if r["answer_id"] == "run1:C04" else r)  # butir (a) baru: himpunan baris berubah
    elif what == "sheet_blok_diubah":
        rows = _rows(ex)
        rows[0]["blok_berubah"] = "«x» → «y»"
        labeling._write_csv(ex.recon, rows, IC.RECON_COLUMNS)
    elif what == "sheet_header":
        ex.recon.write_bytes(ex.recon.read_bytes().replace(b"blok_berubah", b"blok_lain", 1))
    elif what == "kasus_berubah":
        ex.cases.write_bytes(ex.cases.read_bytes() + b"\n")
    elif what == "protokol_berubah":
        ex.protocol.write_text(json.dumps({**PROTO, "tambahan": 1}), encoding="utf-8")
    elif what == "kriteria":
        _edit_json(ex.items, lambda d: d["meta"]["criteria"].update(sha256="0" * 64))
    elif what == "raw_rusak":
        _edit_raw(ex, lambda r: {**r, "answer_id": "run1:C01"} if r["answer_id"] == "M1:C01" else r)
    elif what == "pdf_sha":
        _set_cases(ex, lambda c: {**c, "source_pdf_sha256": "0" * 64})
    elif what == "bukan_answerable":
        _set_cases(ex, lambda c: {**c, "kind": "not_in_corpus"} if c["case_id"] == "C03" else c)
    else:
        _set_cases(ex, lambda c: {**c, "source_page": None} if c["case_id"] == "C03" else c)
    with pytest.raises(ValueError, match=match):
        ex.page()
    assert not (ex.out / "p.html").exists()


# ------------------------------------------------------------------ impor lembar rekonsiliasi terisi

COLLIDING = ("statement", "sheet_sha256", "blank_sha256")


def test_import_writes_all_items_with_final_and_raw_fields(ex):
    filled = _fill(ex)
    s = _import(ex, filled)
    recs, raw = labeling._jsonl(ex.out / "reconciled.jsonl"), labeling._jsonl(ex.raw)
    assert [r["item_id"] for r in recs] == [r["item_id"] for r in raw] == [PID[a] for a in ORDER] and len(recs) == 12  # semua butir, bukan hanya baris lembar
    for r, w in zip(recs, raw):
        aid = w["answer_id"]
        assert {k: r[k] for k in w if k not in COLLIDING} == {k: w[k] for k in w if k not in COLLIDING}  # semua field mentah utuh, termasuk yang tersisip
        assert (r["rater_statement"], r["rater_sheet_sha256"], r["rater_blank_sha256"]) == (w["statement"], w["sheet_sha256"], w["blank_sha256"])
        a = aid in FINAL
        assert r["reconciled_a"] is a and r["final_label"] == (FINAL[aid][0] if a else w["rater_label"]) and r["final_reason"] == (FINAL[aid][1] if a else w["rater_reason"])
        if w["jenis"] == "mutasi":
            assert r["error_from_changed_block"] == BLOCK[aid] and r["note_b"] == NOTE_B.get(aid, "")
        else:
            assert r["error_from_changed_block"] is None and r["note_b"] is None
        assert (r["reconcilers"], r["statement"], r["reconciled_at"]) == ("Penulis; Penilai Independen", "  Kami memutuskan bersama\ndari gambar halaman. ", "2026-11-28T12:00:00+00:00")
        assert (r["sheet_sha256"], r["blank_sha256"], r["raw_sha256"], r["criteria_sha256"]) == (_sha(filled), _sha(ex.recon), _sha(ex.raw), IC.CRITERIA_SHA256)
    assert set(recs[0]) == {*raw[0], "rater_statement", "rater_sheet_sha256", "rater_blank_sha256", "final_label", "final_reason", "reconciled_a", "error_from_changed_block",
                            "note_b", "reconcilers", "reconciled_at", "raw_sha256"}
    assert s["n"] == 12 and s["rows"] == 9 and s["reconcilers"] == "Penulis; Penilai Independen" and s["reconciled_at"] == "2026-11-28T12:00:00+00:00"
    assert (s["sheet_sha256"], s["blank_sha256"], s["raw_sha256"]) == (_sha(filled), _sha(ex.recon), _sha(ex.raw))


def test_import_summary_counts_differences_blocks_and_pv(ex):
    s = _import(ex, _fill(ex))
    by_pid = lambda ids: [PID[a] for a in ORDER if a in ids]  # urutan putusan mentah
    assert s["by_jenis"]["asli"] == {"n": 5, "final_labels": {"LAYAK": 4, "INSUFFICIENT_EVIDENCE": 1}, "n_differ_from_rater": 1, "differ_from_rater": by_pid({"run1:C02"}),
                                     "n_differ_from_initial": 1, "differ_from_initial": by_pid({"run1:C03"})}
    assert s["by_jenis"]["mutasi"] == {"n": 7, "final_labels": {"TIDAK_LAYAK": 7}, "n_differ_from_rater": 2, "differ_from_rater": by_pid({"M1:C03", "M1:C04"}),
                                       "n_differ_from_initial": 0, "differ_from_initial": []}
    assert s["block_check"] == {"YA": 5, "TIDAK": 2}
    assert s["pv"]["pv"] == PV_EXPECTED and s["pv"]["n_pv"] == 5 and s["pv"]["n_clusters"] == 4 and s["pv"]["n_excluded_insufficient_evidence"] == 1
    assert s["pv"]["exclusion_reasons"] == {"M1:C03": ["original_not_layak", "block_tidak", "insufficient_evidence"], "M2:C05": ["block_tidak"]}
    recs = labeling._jsonl(ex.out / "reconciled.jsonl")
    assert IC.pv_pairs(recs) == s["pv"]  # perintah pv atas berkas keluaran memberi hasil yang sama


def test_import_final_may_equal_rater_or_initial_or_insufficient_evidence(ex):
    s = _import(ex, _fill(ex, over={"run1:C02": {"putusan_akhir": "TIDAK_LAYAK"}, "M1:C03": {"putusan_akhir": "LAYAK"}, "M1:C04": {"putusan_akhir": "INSUFFICIENT_EVIDENCE"}}))
    recs = {r["answer_id"]: r for r in labeling._jsonl(ex.out / "reconciled.jsonl")}
    assert [recs[a]["final_label"] for a in ("run1:C02", "M1:C03", "M1:C04")] == ["TIDAK_LAYAK", "LAYAK", "INSUFFICIENT_EVIDENCE"]
    assert s["pv"]["pv"] == ["M1:C01", "M1:C05", "M2:C01"]  # M1:C02 gugur: asli akhir TIDAK_LAYAK; M1:C04 gugur: mutasi akhir INSUFFICIENT_EVIDENCE
    assert s["pv"]["exclusion_reasons"]["M1:C04"] == ["mutation_not_tidak_layak", "insufficient_evidence"] and s["pv"]["exclusion_reasons"]["M1:C02"] == ["original_not_layak"]


def test_import_stores_values_without_edge_whitespace(ex):
    _import(ex, _fill(ex, over={"M1:C01": {"kesalahan_dari_blok": " YA ", "catatan_b": "  catatan tambahan \n"}, "run1:C02": {"putusan_akhir": " LAYAK ", "alasan_akhir": "\talasan\n"}}))
    recs = {r["answer_id"]: r for r in labeling._jsonl(ex.out / "reconciled.jsonl")}
    assert (recs["M1:C01"]["error_from_changed_block"], recs["M1:C01"]["note_b"]) == ("YA", "catatan tambahan")
    assert (recs["run1:C02"]["final_label"], recs["run1:C02"]["final_reason"]) == ("LAYAK", "alasan")


@pytest.mark.parametrize("bom", [True, False])
@pytest.mark.parametrize("nl", ["\r\n", "\n"])
def test_import_accepts_resaved_files(ex, bom, nl):
    assert _import(ex, _fill(ex, bom=bom, nl=nl, tail=nl))["n"] == 12  # baris kosong di ujung (sisa penyunting) diabaikan


@pytest.mark.parametrize("newline", ["\r\n", "\r"])
def test_import_accepts_newline_style_change_inside_cells(ex, newline):
    cols = [IC.RECON_COLUMNS.index(c) for c in ("answer", "answer_asli", "rater_reason")]

    def restyle(g):
        for r in g[1:]:
            for k in cols:
                r[k] = r[k].replace("\n", newline)
    assert any("\n" in r[k] for r in _csv_grid(ex.recon)[1:] for k in cols)
    assert _import(ex, _fill(ex, mutate=restyle))["n"] == 12


IMPORT_REJECT = [
    # struktur lembar terisi
    ("header", dict(mutate=lambda g: g[0].__setitem__(3, "family_x")), "header lembar terisi"),
    ("baris_kurang", dict(mutate=lambda g: g.pop()), "jumlah baris"),
    ("baris_lebih", dict(mutate=lambda g: g.append(list(g[-1]))), "jumlah baris"),
    ("urutan", dict(mutate=lambda g: g.insert(1, g.pop(2))), "urutan"),
    ("item_id", dict(mutate=lambda g: g[3].__setitem__(0, "P99")), "item_id"),
    ("sel_kurang", dict(mutate=lambda g: g[2].pop()), "jumlah sel"),
    # sel bukan isian tidak boleh berubah
    ("sel_answer", dict(mutate=lambda g: g[1].__setitem__(_cell("answer"), g[1][_cell("answer")] + " diubah")), rf"{_pid('M1:C01')}\.answer: sel bukan isian diubah"),
    ("sel_answer_asli", dict(mutate=lambda g: g[1].__setitem__(_cell("answer_asli"), "lain")), r"answer_asli: sel bukan isian diubah"),
    ("sel_blok", dict(mutate=lambda g: g[1].__setitem__(_cell("blok_berubah"), "x")), r"blok_berubah: sel bukan isian diubah"),
    ("sel_rater_label", dict(mutate=lambda g: g[1].__setitem__(_cell("rater_label"), "LAYAK")), r"rater_label: sel bukan isian diubah"),
    ("sel_rater_reason", dict(mutate=lambda g: g[1].__setitem__(_cell("rater_reason"), "lain")), r"rater_reason: sel bukan isian diubah"),
    ("sel_perlu_a", dict(mutate=lambda g: g[1].__setitem__(_cell("perlu_a"), "YA")), r"perlu_a: sel bukan isian diubah"),
    ("sel_perlu_b", dict(mutate=lambda g: g[1].__setitem__(_cell("perlu_b"), "TIDAK")), r"perlu_b: sel bukan isian diubah"),
    ("sel_answer_id", dict(mutate=lambda g: g[1].__setitem__(_cell("answer_id"), "M9:C01")), r"answer_id: sel bukan isian diubah"),
    # butir (a): putusan_akhir dan alasan_akhir
    ("putusan_kecil", dict(over={"M1:C03": {"putusan_akhir": "layak"}}), rf"{_pid('M1:C03')}\.putusan_akhir: harus salah satu"),
    ("putusan_bukan_label", dict(over={"M1:C03": {"putusan_akhir": "YA"}}), rf"{_pid('M1:C03')}\.putusan_akhir: harus salah satu"),
    ("putusan_kosong", dict(over={"run1:C02": {"putusan_akhir": ""}}), rf"{_pid('run1:C02')}\.putusan_akhir: harus salah satu"),
    ("alasan_kosong", dict(over={"M1:C04": {"alasan_akhir": ""}}), rf"{_pid('M1:C04')}\.alasan_akhir: alasan wajib"),
    ("alasan_spasi", dict(over={"M1:C04": {"alasan_akhir": " \n "}}), rf"{_pid('M1:C04')}\.alasan_akhir: alasan wajib"),
    ("putusan_diisi_bukan_a", dict(over={"M1:C01": {"putusan_akhir": "LAYAK"}}), rf"{_pid('M1:C01')}: putusan_akhir dan alasan_akhir harus kosong"),
    ("alasan_diisi_bukan_a", dict(over={"M1:C01": {"alasan_akhir": "x"}}), rf"{_pid('M1:C01')}: putusan_akhir dan alasan_akhir harus kosong"),
    # butir (b): kesalahan_dari_blok dan catatan_b
    ("blok_kecil", dict(over={"M1:C01": {"kesalahan_dari_blok": "ya"}}), rf"{_pid('M1:C01')}\.kesalahan_dari_blok: harus YA atau TIDAK"),
    ("blok_kosong", dict(over={"M1:C01": {"kesalahan_dari_blok": ""}}), rf"{_pid('M1:C01')}\.kesalahan_dari_blok: harus YA atau TIDAK"),
    ("blok_label", dict(over={"M1:C01": {"kesalahan_dari_blok": "TIDAK_LAYAK"}}), rf"{_pid('M1:C01')}\.kesalahan_dari_blok: harus YA atau TIDAK"),
    ("tidak_tanpa_catatan", dict(over={"M1:C03": {"catatan_b": ""}}), rf"{_pid('M1:C03')}\.catatan_b: catatan wajib bila kesalahan_dari_blok TIDAK"),
    ("tidak_catatan_spasi", dict(over={"M2:C05": {"catatan_b": " \t"}}), rf"{_pid('M2:C05')}\.catatan_b: catatan wajib"),
    ("asli_blok_diisi", dict(over={"run1:C02": {"kesalahan_dari_blok": "YA"}}), rf"{_pid('run1:C02')}: kesalahan_dari_blok dan catatan_b harus kosong"),
    ("asli_catatan_diisi", dict(over={"run1:C03": {"catatan_b": "x"}}), rf"{_pid('run1:C03')}: kesalahan_dari_blok dan catatan_b harus kosong"),
]


@pytest.mark.parametrize("name,kw,match", IMPORT_REJECT, ids=[r[0] for r in IMPORT_REJECT])
def test_import_rejects(ex, name, kw, match):
    filled = _fill(ex, **kw)
    with pytest.raises(ValueError, match=match):
        _import(ex, filled)
    assert not (ex.out / "reconciled.jsonl").exists()


def test_import_rejects_semicolon_resave(ex):
    filled = _fill(ex)
    filled.write_text(filled.read_text(encoding="utf-8-sig").replace(",", ";"), encoding="utf-8")
    with pytest.raises(ValueError, match="titik koma"):
        _import(ex, filled)


@pytest.mark.parametrize("kw,match", [(dict(reconcilers=""), "reconcilers"), (dict(reconcilers="  "), "reconcilers"), (dict(reconcilers=None), "reconcilers"),
                                     (dict(statement=""), "pernyataan"), (dict(statement=" \n"), "pernyataan"), (dict(statement=None), "pernyataan")])
def test_import_rejects_missing_reconcilers_or_statement(ex, kw, match):
    with pytest.raises(ValueError, match=match):
        _import(ex, _fill(ex), **kw)
    assert not (ex.out / "reconciled.jsonl").exists()


def test_import_rejects_blank_that_does_not_belong_to_raw(ex):
    filled = _fill(ex)
    _edit_raw(ex, lambda r: {**r, "rater_label": "TIDAK_LAYAK"} if r["answer_id"] == "run1:C04" else r)  # penilai kini berbeda pada satu butir lagi: himpunan baris berubah
    with pytest.raises(ValueError, match="lembar bukan dari putusan mentah ini"):
        _import(ex, filled)
    assert not (ex.out / "reconciled.jsonl").exists()


def test_import_rejects_blank_cell_differing_from_raw(ex):
    filled = _fill(ex)
    _edit_raw(ex, lambda r: {**r, "rater_reason": "alasan lain"} if r["answer_id"] == "M1:C01" else r)
    with pytest.raises(ValueError, match=rf"{_pid('M1:C01')}\.rater_reason: lembar kosong != putusan mentah"):
        _import(ex, filled)


def test_import_rejects_blank_that_is_already_filled_or_inconsistent(ex):
    with pytest.raises(ValueError, match="lembar kosong sudah terisi"):
        _import(ex, _fill(ex), blank_csv=_fill(ex, name="f2.csv"))  # lembar terisi dipakai sebagai lembar kosong
    rows = _rows(ex)
    rows[0]["blok_berubah"] = "«x» → «y»"
    labeling._write_csv(ex.out / "recon2.csv", rows, IC.RECON_COLUMNS)
    with pytest.raises(ValueError, match="blok_berubah: tidak sama dengan hasil hitung"):
        _import(ex, _fill(ex, name="f3.csv", src="recon2.csv"), blank_csv=ex.out / "recon2.csv")
    rows = _rows(ex)
    rows[2]["answer_asli"] = "tidak boleh ada"  # jawaban asli (run1:C02) tak punya answer_asli
    labeling._write_csv(ex.out / "recon3.csv", rows, IC.RECON_COLUMNS)
    with pytest.raises(ValueError, match="answer_asli dan blok_berubah harus kosong"):
        _import(ex, _fill(ex, name="f4.csv", src="recon3.csv"), blank_csv=ex.out / "recon3.csv")


@pytest.mark.parametrize("what,match", [("ganda", "ganda"), ("label", "rater_label"), ("kriteria", "criteria_sha256"), ("kosong", "putusan mentah kosong")])
def test_import_rejects_broken_raw(ex, what, match):
    filled = _fill(ex)
    edit = {"ganda": lambda r: {**r, "answer_id": "run1:C01"} if r["answer_id"] == "M1:C01" else r, "label": lambda r: {**r, "rater_label": "x"} if r["answer_id"] == "M1:C01" else r,
            "kriteria": lambda r: {**r, "criteria_sha256": "0" * 64}, "kosong": lambda r: None}[what]
    _edit_raw(ex, edit)
    with pytest.raises(ValueError, match=match):
        _import(ex, filled)
    assert not (ex.out / "reconciled.jsonl").exists()


def test_import_reports_every_problem_and_caps_at_40_lines(ex):
    filled = _fill(ex, over={"M1:C03": {"putusan_akhir": "layak"}, "M1:C04": {"alasan_akhir": ""}, "M1:C01": {"kesalahan_dari_blok": "ya"}},
                   mutate=lambda g: g[1].__setitem__(_cell("answer"), "x"))
    with pytest.raises(ValueError) as e:
        _import(ex, filled, reconcilers="", statement="")
    msg = str(e.value)
    for part in ("reconcilers", "pernyataan", rf"{_pid('M1:C03')}.putusan_akhir", rf"{_pid('M1:C04')}.alasan_akhir", rf"{_pid('M1:C01')}.kesalahan_dari_blok", rf"{_pid('M1:C01')}.answer"):
        assert part in msg
    many = _fill(ex, name="many.csv", mutate=lambda g: [(r.__setitem__(_cell("question"), "x"), r.__setitem__(_cell("answer"), "y")) for r in g[1:]])  # 18 sel diubah
    with pytest.raises(ValueError) as e2:
        _import(ex, many)
    assert len(str(e2.value).splitlines()) == 1 + 18  # judul + 18 masalah (di bawah batas 40)
    cols = ("question", "source_quote", "answer", "blok_berubah", "rater_reason")
    cap = _fill(ex, name="cap.csv", mutate=lambda g: [r.__setitem__(_cell(c), "x") for r in g[1:] for c in cols])  # 5 sel x 9 baris = 45 masalah
    with pytest.raises(ValueError) as e3:
        _import(ex, cap)
    lines = str(e3.value).splitlines()
    assert lines[-1] == "... dan 5 masalah lain" and len(lines) == 42  # judul + 40 masalah + ringkasan sisanya


def test_import_refuses_overwrite(ex):
    _import(ex, _fill(ex))
    before = (ex.out / "reconciled.jsonl").read_bytes()
    with pytest.raises(FileExistsError):
        _import(ex, _fill(ex, name="filled2.csv"))
    assert (ex.out / "reconciled.jsonl").read_bytes() == before


# ------------------------------------------------------------------ pv_pairs

def _r(item, aid, jenis, case, final, frm=None, block=None):
    return {"item_id": item, "answer_id": aid, "jenis": jenis, "case_id": case, "mutated_from_answer_id": frm, "final_label": final, "error_from_changed_block": block}


def _pair(o_final="LAYAK", m_final="TIDAK_LAYAK", block="YA", case="C01", n=1):
    return [_r(f"P{n}0", f"run1:{case}", "asli", case, o_final), _r(f"P{n}1", f"M1:{case}", "mutasi", case, m_final, f"run1:{case}", block)]


def test_pv_valid_pair_and_all_fields():
    out = IC.pv_pairs(_pair())
    assert out == {"pv": ["M1:C01"], "pairs": [["run1:C01", "M1:C01"]], "n_pv": 1, "n_clusters": 1, "n_mutations": 1, "exclusion_reasons": {}, "excluded_by_reason": {},
                   "n_excluded_insufficient_evidence": 0}


@pytest.mark.parametrize("kw,reasons", [
    (dict(o_final="TIDAK_LAYAK"), ["original_not_layak"]),
    (dict(m_final="LAYAK"), ["mutation_not_tidak_layak"]),
    (dict(block="TIDAK"), ["block_tidak"]),
    (dict(o_final="INSUFFICIENT_EVIDENCE"), ["original_not_layak", "insufficient_evidence"]),
    (dict(m_final="INSUFFICIENT_EVIDENCE"), ["mutation_not_tidak_layak", "insufficient_evidence"]),
    (dict(o_final="INSUFFICIENT_EVIDENCE", m_final="INSUFFICIENT_EVIDENCE"), ["original_not_layak", "mutation_not_tidak_layak", "insufficient_evidence"]),
    (dict(o_final="TIDAK_LAYAK", m_final="LAYAK", block="TIDAK"), ["original_not_layak", "mutation_not_tidak_layak", "block_tidak"]),
    (dict(o_final="INSUFFICIENT_EVIDENCE", m_final="LAYAK", block="TIDAK"), ["original_not_layak", "mutation_not_tidak_layak", "block_tidak", "insufficient_evidence"]),
])
def test_pv_every_exclusion_reason_and_combinations(kw, reasons):
    out = IC.pv_pairs(_pair(**kw))
    assert out["pv"] == [] and out["pairs"] == [] and out["n_pv"] == 0 and out["n_clusters"] == 0 and out["n_mutations"] == 1
    assert out["exclusion_reasons"] == {"M1:C01": reasons} and out["excluded_by_reason"] == dict.fromkeys(reasons, 1)
    assert out["n_excluded_insufficient_evidence"] == int("insufficient_evidence" in reasons)


def test_pv_counts_clusters_pairs_and_sorts_by_mutation_answer_id():
    recs = [*_pair(case="C02", n=2), *_pair(case="C01", n=1), _r("P30", "M2:C01", "mutasi", "C01", "TIDAK_LAYAK", "run1:C01", "YA"),
            _r("P40", "M3:C01", "mutasi", "C01", "TIDAK_LAYAK", "run1:C01", "TIDAK")]
    out = IC.pv_pairs(recs)
    assert out["pv"] == ["M1:C01", "M1:C02", "M2:C01"] and out["pairs"] == [["run1:C01", "M1:C01"], ["run1:C02", "M1:C02"], ["run1:C01", "M2:C01"]]
    assert (out["n_pv"], out["n_clusters"], out["n_mutations"]) == (3, 2, 4) and out["exclusion_reasons"] == {"M3:C01": ["block_tidak"]}
    assert IC.pv_pairs(list(reversed(recs))) == out  # tidak bergantung pada urutan rekaman


def test_pv_counts_insufficient_evidence_exclusions_once_per_mutation():
    recs = [*_pair(o_final="INSUFFICIENT_EVIDENCE", case="C01", n=1), _r("P50", "M2:C01", "mutasi", "C01", "TIDAK_LAYAK", "run1:C01", "YA"), *_pair(m_final="INSUFFICIENT_EVIDENCE", case="C02", n=2),
            *_pair(case="C03", n=3)]
    out = IC.pv_pairs(recs)
    assert out["n_excluded_insufficient_evidence"] == 3 and out["pv"] == ["M1:C03"] and out["excluded_by_reason"]["insufficient_evidence"] == 3  # asli IE menggugurkan kedua mutasinya


@pytest.mark.parametrize("what,match", [("asli_hilang", "jawaban asli"), ("asli_salah_jenis", "jawaban asli"), ("blok_kosong", "error_from_changed_block harus YA atau TIDAK"),
                                       ("blok_lain", "error_from_changed_block harus YA atau TIDAK"), ("bukan_rekonsiliasi", "bukan rekaman rekonsiliasi")])
def test_pv_rejects_malformed_records(what, match):
    recs = _pair()
    if what == "asli_hilang":
        recs = recs[1:]
    elif what == "asli_salah_jenis":
        recs[0]["jenis"] = "mutasi"
    elif what == "blok_kosong":
        recs[1]["error_from_changed_block"] = None
    elif what == "blok_lain":
        recs[1]["error_from_changed_block"] = "ya"
    else:
        recs = [{k: v for k, v in r.items() if k != "final_label"} for r in recs]  # putusan mentah, bukan hasil rekonsiliasi
    with pytest.raises(ValueError, match=match):
        IC.pv_pairs(recs)


# ------------------------------------------------------------------ CLI

@needs_pdftoppm
def test_cli_reconcile_roundtrip_and_exit_codes(rc, capsys):
    exp = ["reconcile-export", "--raw", str(rc.raw), "--items", str(rc.items), "--blank", str(rc.blank), "--out", str(rc.recon)]
    assert IC.main(exp) == 0 and json.loads(capsys.readouterr().out)["rows"] == 9
    before = rc.recon.read_bytes()
    assert IC.main(exp) == 2 and "GAGAL" in capsys.readouterr().err and rc.recon.read_bytes() == before  # tidak menimpa
    pg = ["reconcile-page", "--sheet", str(rc.recon), "--raw", str(rc.raw), "--items", str(rc.items), "--cases", str(rc.cases), "--protocol", str(rc.protocol),
          "--pdf-dir", str(rc.pdfs), "--out", str(rc.out / "p.html"), "--dpi", "30"]
    assert IC.main(pg) == 0
    so = capsys.readouterr().out
    assert json.loads(so[: so.rindex("}") + 1])["groups"] == 5 and "alat tampilan" in so
    assert IC.main(pg) == 2 and "GAGAL" in capsys.readouterr().err
    filled = _fill(rc)
    base = ["reconcile-import", "--filled", str(filled), "--blank", str(rc.recon), "--raw", str(rc.raw), "--reconcilers", "Penulis; Penilai"]
    assert IC.main([*base, "--statement", "", "--out", str(rc.out / "bad.jsonl")]) == 2 and "pernyataan" in capsys.readouterr().err and not (rc.out / "bad.jsonl").exists()
    imp = [*base, "--statement", "Putusan bersama.", "--out", str(rc.out / "reconciled.jsonl")]
    assert IC.main(imp) == 0
    s = json.loads(capsys.readouterr().out)
    assert s["n"] == 12 and s["pv"]["n_pv"] == 5 and (rc.out / "reconciled.jsonl").exists()
    assert IC.main(imp) == 2 and "GAGAL" in capsys.readouterr().err
    assert IC.main(["pv", "--records", str(rc.out / "reconciled.jsonl")]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["pv"] == PV_EXPECTED and out == s["pv"]
    assert IC.main(["pv", "--records", str(rc.raw)]) == 2 and "bukan rekaman rekonsiliasi" in capsys.readouterr().err  # putusan mentah bukan masukan pv
    with pytest.raises(SystemExit) as e:  # semua jalur wajib eksplisit
        IC.main(["reconcile-export", "--raw", str(rc.raw)])
    assert e.value.code == 2


# ------------------------------------------------------------------ data nyata (hanya dibaca; keluaran ke tmp)

REAL = {"raw_jsonl": "data/labels/independent_check.jsonl", "items_json": "data/labels/independent_check_items.json", "blank_csv": "data/labels/independent_check_sheet.csv"}
needs_real = pytest.mark.skipif(not all((REPO / p).exists() for p in REAL.values()), reason="data nyata tidak ada")


@needs_real
def test_real_reconcile_export_facts(tmp_path):
    info = IC.export_reconciliation(**{k: REPO / v for k, v in REAL.items()}, out_csv=tmp_path / "r.csv", now=NOW)
    assert (info["items"], info["rows"], info["perlu_a"], info["perlu_b"]) == (53, 39, 7, 34)
    rows = labeling._read_csv(tmp_path / "r.csv")
    assert Counter(r["jenis"] for r in rows) == {"mutasi": 34, "asli": 5}
    assert sorted(r["item_id"] for r in rows if r["perlu_a"] == "YA") == ["P07", "P14", "P20", "P21", "P43", "P50", "P53"]
    assert all(r["blok_berubah"] and not r["blok_berubah"].startswith("(tidak ada blok") for r in rows if r["jenis"] == "mutasi")
    assert [r["case_id"] for r in rows] == sorted(r["case_id"] for r in rows)
    text = (tmp_path / "r.csv").read_text(encoding="utf-8-sig")
    assert not LEAK.search(text), LEAK.search(text)
