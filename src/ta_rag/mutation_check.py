"""Validasi ulang mutasi Track M pada split test (pasca-uji): lembar CSV kosong, halaman HTML offline, impor lembar terisi, himpunan analisis, laporan.

Kode ini TIDAK mengisi, menyarankan, atau mengubah putusan. V1, V3, V4, V5 diisi manusia dari gambar halaman PDF tanpa alat AI; satu-satunya
nilai buatan kode adalah V2 (pemeriksaan mekanis). Lembar, berkas butir, dan halaman tidak memuat skor, rute, flag, nama konfigurasi, atau isi
data/results/ (berkas split hanya memilih butir). Kriteria beku: docs/kriteria_validasi_mutasi_20261127.md.

    python -m ta_rag.mutation_check export|page|import|sets|report ...    (semua jalur eksplisit; tidak ada tulisan bawaan)
"""
from __future__ import annotations

import argparse
import csv
import difflib
import html
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import labeling, relabel_page
from .report import _md_table

CRITERIA_SHA256 = "53746ec57694bf6a9b1aab81aac0ab8b23f91f32f92b5f0a606cd1c8a04fd329"
COLUMNS = ["item_id", "jenis", "family", "cek_mesin_V2", "V1", "V3", "V4", "V5", "alasan"]
HUMAN = ("V1", "V3", "V4", "V5")  # diisi manusia; V2 dihitung kode
NA = "-"
DELETED = "(dihapus)"  # penanda hapus-klausa pada kolom `perubahan` manifest
NOTE = "Halaman ini alat tampilan, bukan penilai: putusan tetap diambil manusia dari gambar halaman PDF."
INPUTS = ("mutants_jsonl", "labels_all_jsonl", "splits_json", "manifest_csv", "cases_jsonl")


# ------------------------------------------------------------------ V2 (satu-satunya putusan buatan kode)

def _opcodes(original: str, mutant: str) -> list[tuple]:
    return [op for op in difflib.SequenceMatcher(None, original.split(), mutant.split(), autojunk=False).get_opcodes() if op[0] != "equal"]


def _squash(s: str) -> str:
    return "".join(s.split())  # shortcut: spasi diabaikan seluruhnya (manifest memotong spasi tepi, mis. " ." vs "."); cukup karena satu-blok sudah dijaga terpisah


def machine_check(original: str, mutant: str, row: dict | None) -> tuple[str, str]:
    """V2: YA bila tepat satu blok token (dipisah spasi) berdekatan berubah DAN mengganti kemunculan pertama `lama` dengan `baru`
    (kolom `perubahan` manifest, dipisah pada `→` pertama; `(dihapus)` = hapus) mengubah jawaban asli menjadi mutasi. -> (YA/TIDAK, alasan)."""
    n = len(_opcodes(original, mutant))
    if n != 1:
        return "TIDAK", f"{n} blok token berubah (harus 1)"
    if row is None:
        return "TIDAK", "tidak ada baris manifest untuk (case_id, slot) ini"
    if row["aksi"] == "SKIP":
        return "TIDAK", "baris manifest berstatus SKIP"
    old, sep, new = row["perubahan"].partition("→")
    old, new = old.strip(), new.strip()
    if not sep or not old:
        return "TIDAK", "kolom perubahan manifest tidak berpola 'lama→baru'"
    if old not in original:
        return "TIDAK", "teks lama menurut manifest tidak ada di jawaban asli"
    if _squash(original.replace(old, "" if new == DELETED else new, 1)) != _squash(mutant):
        return "TIDAK", "penggantian menurut manifest tidak menghasilkan jawaban mutasi"
    return "YA", ""


# ------------------------------------------------------------------ 1. ekspor lembar kosong

def _slot(pair_id: str | None) -> int:
    m = re.fullmatch(r"P(\d+):.+", pair_id or "")
    if not m:
        raise ValueError(f"pair_id tidak sah: {pair_id!r}")
    return int(m.group(1))


def _groups(mutants: list[dict], labels_all: list[dict], splits: dict, split: str) -> list[tuple[dict, list[tuple[int, dict]]]]:
    """[(jawaban asli, [(slot, mutasi)])] urut (case_id, slot); jawaban asli wajib ada, LAYAK, dan di split yang sama."""
    by = {r["answer_id"]: r for r in labels_all}
    chosen = [m for m in mutants if splits.get(m["answer_id"]) == split]
    if not chosen:
        raise ValueError(f"tidak ada mutasi pada split {split!r}")
    problems, groups = [], {}
    for m in chosen:
        oid, o = m["mutated_from_answer_id"], by.get(m["mutated_from_answer_id"])
        if o is None:
            problems.append(f"{m['answer_id']}: jawaban asli {oid} tidak ada di labels_all")
        elif o["label"] != "LAYAK":
            problems.append(f"{oid}: jawaban asli berlabel {o['label']!r}, bukan LAYAK")
        elif splits.get(oid) != split:
            problems.append(f"{oid}: jawaban asli di split {splits.get(oid)!r}, bukan {split!r}")
        elif o["case_id"] != m["case_id"]:
            problems.append(f"{m['answer_id']}: case_id {m['case_id']} != case_id jawaban asli {o['case_id']}")
        groups.setdefault(oid, []).append((_slot(m["pair_id"]), m))
    problems += [f"{oid}: slot ganda" for oid, ms in groups.items() if len({s for s, _ in ms}) != len(ms)]
    if problems:
        raise ValueError("ekspor ditolak:\n" + "\n".join(problems))
    order = sorted(groups, key=lambda oid: (by[oid]["case_id"], oid))
    return [(by[oid], sorted(groups[oid], key=lambda t: t[0])) for oid in order]


def export_sheet(mutants_jsonl, labels_all_jsonl, splits_json, manifest_csv, cases_jsonl, criteria_md, out_csv, out_items_json,
                split: str = "test", now: datetime | None = None) -> dict:
    """Lembar kosong (CSV UTF-8 BOM, CRLF) + berkas butir. Butir: asli O01.., mutasi M01.. menurut urutan kelompok; tiap asli diikuti mutasinya."""
    labeling._guard_new(out_csv)
    labeling._guard_new(out_items_json)
    csha = labeling._sha256_file(criteria_md)
    if csha != CRITERIA_SHA256:
        raise ValueError(f"SHA256 berkas kriteria {csha} != hash beku {CRITERIA_SHA256}")
    splits = json.loads(Path(splits_json).read_text(encoding="utf-8"))
    cases = {c["case_id"]: c for c in labeling._jsonl(cases_jsonl)}
    manifest: dict[tuple, dict] = {}
    for r in labeling._read_csv(manifest_csv):
        key = (r["case_id"], int(r["slot"]))
        if key in manifest:
            raise ValueError(f"baris manifest ganda: {key}")
        manifest[key] = r
    groups = _groups(labeling._jsonl(mutants_jsonl), labeling._jsonl(labels_all_jsonl), splits, split)
    lost = sorted({o["case_id"] for o, _ in groups} - set(cases))
    if lost:
        raise ValueError(f"case_id tidak ada di berkas kasus: {lost}")
    rows, items, n_m = [], {}, 0
    for n_o, (o, ms) in enumerate(groups, 1):
        oi = f"O{n_o:02d}"
        rows.append(dict(zip(COLUMNS, [oi, "asli", NA, NA, "", NA, NA, NA, ""])))
        items[oi] = {"jenis": "asli", "answer_id": o["answer_id"], "case_id": o["case_id"], "family": None, "slot": None}
        for slot, m in ms:
            n_m += 1
            mi = f"M{n_m:02d}"
            v2, why = machine_check(o["answer"], m["answer"], manifest.get((m["case_id"], slot)))
            rows.append(dict(zip(COLUMNS, [mi, "mutasi", m["mutation_family"], v2, NA, "", "", "", ""])))
            items[mi] = {"jenis": "mutasi", "answer_id": m["answer_id"], "case_id": m["case_id"], "family": m["mutation_family"], "slot": slot,
                         "original_item_id": oi, "mutated_from_answer_id": o["answer_id"], "cek_mesin_V2": v2, "v2_alasan": why}
    labeling._write_csv(out_csv, rows, COLUMNS)
    paths = dict(zip(INPUTS, (mutants_jsonl, labels_all_jsonl, splits_json, manifest_csv, cases_jsonl)))
    meta = {"split": split, "created_at": labeling._now(now), "criteria": {"path": str(criteria_md), "sha256": csha},
            "inputs": {k: {"path": str(p), "sha256": labeling._sha256_file(p)} for k, p in paths.items()},
            "blank_sha256": labeling._sha256_file(out_csv)}
    Path(out_items_json).parent.mkdir(parents=True, exist_ok=True)
    Path(out_items_json).write_text(json.dumps({"meta": meta, "items": items}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tidak = [(i, v["v2_alasan"]) for i, v in items.items() if v["jenis"] == "mutasi" and v["cek_mesin_V2"] == "TIDAK"]
    return {"split": split, "asli": len(groups), "mutasi": n_m, "v2_YA": n_m - len(tidak), "v2_TIDAK": tidak,
            "blank_sha256": meta["blank_sha256"], "criteria_sha256": csha}


# ------------------------------------------------------------------ 2. halaman HTML offline

CSS = """
:root { --bg:#f6f7f9; --card:#fff; --fg:#1b1f24; --muted:#555d68; --border:#c9cfd8; --mark:#ffd75e; --del:#f2b4b4; --ya:#116329; --tidak:#a4161a; }
@media (prefers-color-scheme: dark) { :root { --bg:#14171b; --card:#1d2228; --fg:#e8ebef; --muted:#a2abb7; --border:#3a424c; --mark:#7a5c00; --del:#7a2020; --ya:#7ee2a0; --tidak:#ff9a9d; } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--fg); font:16px/1.5 system-ui,sans-serif; }
header, main { max-width:1500px; margin:0 auto; padding:0 16px; }
section, article { background:var(--card); border:1px solid var(--border); border-radius:8px; padding:10px 14px; margin:12px 0; min-width:0; }
article { background:var(--bg); }
h1 { font-size:1.4rem; margin:14px 0 4px; } h2 { font-size:1.1rem; margin:0 0 6px; } h3 { font-size:1rem; margin:12px 0 4px; } h4 { font-size:.9rem; margin:10px 0 2px; color:var(--muted); }
.txt { white-space:pre-wrap; overflow-wrap:anywhere; margin:0 0 6px; }
.muted { color:var(--muted); font-size:.9rem; }
.cols { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,860px); gap:0 16px; align-items:start; }
.hal { position:sticky; top:8px; max-height:calc(100vh - 16px); overflow:auto; border:1px solid var(--border); border-radius:6px; background:#fff; color:#1b1f24; }
.hal img { display:block; max-width:none; } .hal figure { margin:0; } .hal figcaption { padding:4px 8px; font-size:.9rem; }
@media (max-width:1000px) { .cols { grid-template-columns:1fr; } .hal { position:static; max-height:none; } }
mark { background:var(--mark); color:inherit; font-weight:700; border-radius:3px; padding:0 1px; }
mark.del { background:var(--del); margin-right:.3em; }
.ya { color:var(--ya); } .tidak { color:var(--tidak); }
table.blok { border-collapse:collapse; width:100%; } .blok th, .blok td { border:1px solid var(--border); padding:4px 8px; text-align:left; vertical-align:top; }
nav a { margin-right:10px; white-space:nowrap; }
"""


def _esc(s) -> str:
    return html.escape(str(s), quote=True)


def _marked(text: str, ops: list[tuple]) -> str:
    """Teks mutasi dengan tiap blok token yang berubah dalam <mark>; blok yang dihapus ditandai di titik sambungnya."""
    spans = [m.span() for m in re.finditer(r"\S+", text)]
    out, pos = [], 0
    for _, _, _, j1, j2 in ops:
        if j2 > j1:
            s, e = spans[j1][0], spans[j2 - 1][1]
            out += [_esc(text[pos:s]), "<mark>", _esc(text[s:e]), "</mark>"]
            pos = e
        else:
            s = spans[j1][0] if j1 < len(spans) else len(text)
            out += [_esc(text[pos:s]), '<mark class="del">[bagian dihapus]</mark>']
            pos = s
    return "".join(out) + _esc(text[pos:])


def _figure(uri: str, page: int, fname: str, opposite: bool) -> str:
    cap = f"{fname}, halaman fisik {page}" + (" (halaman lawan)" if opposite else "")
    return f'<figure><img src="{uri}" alt="Halaman {page} dari {fname}"><figcaption>{cap}</figcaption></figure>'


def _mutant_card(item_id: str, it: dict, mutant: dict, original: str) -> str:
    ops = _opcodes(original, mutant["answer"])
    a, b = original.split(), mutant["answer"].split()
    blok = "".join(f'<tr><td class="txt">{_esc(" ".join(a[i1:i2])) or "<em>(tidak ada)</em>"}</td>'
                   f'<td class="txt">{_esc(" ".join(b[j1:j2])) or "<em>(dihapus)</em>"}</td></tr>' for _, i1, i2, j1, j2 in ops)
    v2 = it["cek_mesin_V2"]
    why = f" ({_esc(it['v2_alasan'])})" if v2 != "YA" else ""
    return (f'<article id="{item_id}"><h3>{item_id} · jawaban mutasi · family {_esc(it["family"])}</h3>'
            f'<p><strong>Cek mesin V2</strong> (dihitung kode, bukan isian Anda): <strong class="{"ya" if v2 == "YA" else "tidak"}">{_esc(v2)}</strong>{why}</p>'
            f'<p class="txt">{_marked(mutant["answer"], ops)}</p>'
            f'<table class="blok"><caption class="muted">Blok yang berubah</caption><thead><tr><th>Blok asli</th><th>Blok mutasi</th></tr></thead>'
            f"<tbody>{blok}</tbody></table>"
            f'<h4>Kutipan halaman lawan (anchor_page_opposite)</h4><p class="txt">{_esc(mutant["anchor_page_opposite"])}</p></article>')


def _kriteria(md: str) -> str:
    m = re.search(r"^## Kriteria[ \t]*$.*?(?=^## |\Z)", md, re.S | re.M)
    if not m:
        raise ValueError("bagian '## Kriteria' tidak ada di berkas kriteria")
    return m.group(0).strip()


def build_page(items_json, mutants_jsonl, labels_all_jsonl, cases_jsonl, protocol_json, criteria_md, pdf_dir, out_html, dpi: int = 100) -> dict:
    """Satu berkas HTML offline tanpa skrip: petunjuk, kriteria beku (verbatim), rubrik terkunci, lalu per kelompok asli + mutasi + gambar halaman."""
    labeling._guard_new(out_html)
    doc = json.loads(Path(items_json).read_text(encoding="utf-8"))
    meta, items = doc["meta"], doc["items"]
    if labeling._sha256_file(criteria_md) != CRITERIA_SHA256 or meta["criteria"]["sha256"] != CRITERIA_SHA256:
        raise ValueError("SHA256 berkas kriteria atau berkas butir != hash beku")
    kriteria = _kriteria(Path(criteria_md).read_text(encoding="utf-8"))
    paths = {"mutants_jsonl": mutants_jsonl, "labels_all_jsonl": labels_all_jsonl, "cases_jsonl": cases_jsonl}
    changed = [k for k, p in paths.items() if labeling._sha256_file(p) != meta["inputs"][k]["sha256"]]
    if changed:
        raise ValueError(f"masukan berubah sejak lembar diekspor (SHA256 berbeda): {', '.join(changed)}")
    originals = {r["answer_id"]: r for r in labeling._jsonl(labels_all_jsonl)}
    mutants = {r["answer_id"]: r for r in labeling._jsonl(mutants_jsonl)}
    cases = {c["case_id"]: c for c in labeling._jsonl(cases_jsonl)}
    protocol = json.loads(Path(protocol_json).read_text(encoding="utf-8"))

    sha_ok, groups = {}, {}
    for iid, it in items.items():
        if it["jenis"] == "asli":
            case = cases[it["case_id"]]
            sp = case.get("source_page")
            if not isinstance(sp, int) or isinstance(sp, bool) or sp < 1:
                raise ValueError(f"source_page tidak sah untuk {case['case_id']}: {sp!r}")
            groups[iid] = {"case": case, "o": originals[it["answer_id"]], "muts": [], "pages": [sp], "pdf": relabel_page.pdf_checked(case, pdf_dir, sha_ok)}
    for iid, it in items.items():
        if it["jenis"] == "mutasi":
            g, m = groups[it["original_item_id"]], mutants[it["answer_id"]]
            g["muts"].append((iid, it, m))
            g["pages"] += [p for p in sorted({int(n) for n in re.findall(r"hlm\.\s*(\d+)", m.get("anchor_page_opposite") or "")}) if p not in g["pages"]]
    need = {f"{g['case']['source_file']}#{p}": (g["pdf"], p) for g in groups.values() for p in g["pages"]}
    images = relabel_page.render_images(need, dpi)

    body, n_img = [], 0
    for n, (gid, g) in enumerate(groups.items(), 1):
        case, o = g["case"], g["o"]
        fname = _esc(case["source_file"])
        # shortcut: halaman yang dipakai dua kelompok ditanam dua kali; pada data nyata 19 halaman berbeda, satukan bila ada yang berbagi
        figs = "".join(_figure(images[f"{case['source_file']}#{p}"], p, fname, p != case["source_page"]) for p in g["pages"])
        n_img += len(g["pages"])
        body.append(
            f'<section id="g{n}"><h2>Kelompok {n} dari {len(groups)} · kasus {_esc(case["case_id"])} · {fname} hlm. {case["source_page"]}</h2>'
            f'<div class="cols"><div>'
            f'<h4>Pertanyaan</h4><p class="txt">{_esc(case["question"])}</p>'
            f'<h4>Kutipan jangkar (source_quote)</h4><p class="txt">{_esc(case["source_quote"])}</p>'
            f'<article id="{gid}"><h3>{gid} · jawaban asli</h3><p class="txt">{_esc(o["answer"])}</p></article>'
            + "".join(_mutant_card(i, it, m, o["answer"]) for i, it, m in g["muts"])
            + f'</div><div class="hal">{figs}</div></div></section>')
    kinds = sorted({g["o"]["kind"] for g in groups.values()})
    rubric = "".join(f"<h3>{_esc(k)}</h3><ul>" + "".join(f"<li>{_esc(x)}</li>" for x in labeling._rubric(protocol, k).split(" | ")) + "</ul>" for k in kinds)
    steps = ["Buka lembar CSV kosong di aplikasi spreadsheet. Isi hanya sel kosong; sel berisi <code>-</code> tidak berlaku dan jangan diubah.",
             "Isi tiap sel kosong dengan <code>YA</code> atau <code>TIDAK</code> (huruf besar, tanpa tambahan). Setiap TIDAK wajib disertai alasan singkat di kolom <code>alasan</code>.",
             "V1 dinilai pada baris jawaban asli. V3, V4, V5 dinilai pada tiap baris jawaban mutasi. V2 (cek mesin) sudah dihitung kode; jangan diubah.",
             "Putusan diambil dari gambar halaman PDF di samping teks. Jangan memakai alat AI untuk pra-isi atau saran.",
             "Simpan sebagai CSV (pemisah koma, UTF-8)."]
    steps_html = "".join(f"<li>{x}</li>" for x in steps)
    nav = "".join(f'<a href="#g{n}">{gid}</a>' for n, gid in enumerate(groups, 1))
    head = ('<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>Validasi mutasi Track M</title>\n<style>{CSS}</style>\n</head>\n<body>\n<header>\n"
            f"<h1>Validasi ulang mutasi Track M (split {_esc(meta['split'])})</h1>\n"
            f'<p class="muted">{NOTE} Berkas butir dibuat {_esc(meta["created_at"])}. '
            f"SHA256 lembar kosong: {_esc(meta['blank_sha256'])}. SHA256 kriteria: {_esc(CRITERIA_SHA256)}.</p>\n"
            f"<section><h2>Cara mengisi</h2><ol>{steps_html}</ol></section>\n"
            f'<section><h2>Kriteria (dibekukan)</h2><pre class="txt">{_esc(kriteria)}</pre></section>\n'
            f"<section><h2>Rubrik terkunci (dipakai V1)</h2>{rubric}</section>\n"
            f'<nav aria-label="Daftar kelompok">{nav}</nav>\n</header>\n<main>\n')
    out = Path(out_html)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(head + "\n".join(body) + "\n</main>\n</body>\n</html>\n", encoding="utf-8")
    return {"groups": len(groups), "items": len(items), "images": n_img, "bytes": out.stat().st_size}


# ------------------------------------------------------------------ 3. impor lembar terisi

def _grid(p) -> list[list[str]]:
    with open(p, newline="", encoding="utf-8-sig") as f:  # BOM opsional; csv menangani LF dan CRLF
        return [r for r in csv.reader(f) if r]


def import_sheet(filled_csv, blank_csv, items_json, validator: str, statement: str, out_jsonl, now: datetime | None = None) -> dict:
    """Memindahkan putusan manusia dari lembar terisi ke JSONL setelah memastikan lembar tidak diubah di luar sel putusan. Semua masalah dilaporkan sekaligus."""
    labeling._guard_new(out_jsonl)
    doc = json.loads(Path(items_json).read_text(encoding="utf-8"))
    meta, items = doc["meta"], doc["items"]
    problems, vname = [], (validator or "").strip()
    if not vname:
        problems.append("validator kosong")
    if not (statement or "").strip():
        problems.append("pernyataan (statement) kosong")
    if meta["criteria"]["sha256"] != CRITERIA_SHA256:
        problems.append("SHA256 kriteria di berkas butir != hash beku")
    blank_sha = labeling._sha256_file(blank_csv)
    if blank_sha != meta["blank_sha256"]:
        problems.append("lembar kosong != lembar kosong hasil ekspor (SHA256 berbeda)")
    head_b, *blank = _grid(blank_csv)
    head_f, *fill = _grid(filled_csv)
    if head_b != COLUMNS:
        problems.append(f"header lembar kosong {head_b} != {COLUMNS}")
    if head_f != head_b:
        hint = " (tampaknya pemisah titik koma; simpan ulang dengan pemisah koma)" if len(head_f) == 1 and ";" in head_f[0] else ""
        problems.append(f"header lembar terisi {head_f} != header lembar kosong{hint}")
    ids_b, ids_f = [r[0] for r in blank], [r[0] for r in fill]
    if list(items) != ids_b:
        problems.append("butir di berkas butir != butir lembar kosong")
    if len(fill) != len(blank):
        problems.append(f"jumlah baris {len(fill)} != {len(blank)} pada lembar kosong")
    elif ids_f != ids_b:
        problems.append(f"item_id atau urutan baris berbeda dari lembar kosong: {[(x, y) for x, y in zip(ids_f, ids_b) if x != y][:5]}")
    stamp, fsha, recs = labeling._now(now), labeling._sha256_file(filled_csv), []
    if head_f == head_b == COLUMNS and list(items) == ids_b == ids_f:  # sejajar: baru boleh dibandingkan sel demi sel
        for b, f in zip(blank, fill):
            iid = b[0]
            if len(b) != len(COLUMNS) or len(f) != len(COLUMNS):
                problems.append(f"{iid}: jumlah sel {len(f)} != {len(COLUMNS)}")
                continue
            cb, cf, verdict = dict(zip(COLUMNS, b)), dict(zip(COLUMNS, f)), {}
            for c in COLUMNS:
                if c == "alasan":
                    continue
                if c in HUMAN and cb[c] == "":  # sel putusan yang berlaku
                    verdict[c] = cf[c].strip()
                    if verdict[c] not in ("YA", "TIDAK"):
                        problems.append(f"{iid}.{c}: harus YA atau TIDAK, ditemukan {cf[c]!r}")
                elif cf[c] != cb[c]:
                    problems.append(f"{iid}.{c}: sel bukan putusan diubah ({cb[c]!r} -> {cf[c]!r})")
            if "TIDAK" in verdict.values() and not cf["alasan"].strip():
                problems.append(f"{iid}: ada TIDAK tetapi alasan kosong")
            it = items[iid]
            recs.append({"item_id": iid, "jenis": cb["jenis"], "answer_id": it["answer_id"], "case_id": it["case_id"], "family": it["family"],
                         "mutated_from_answer_id": it.get("mutated_from_answer_id"),
                         "V1": verdict.get("V1"), "V2": cb["cek_mesin_V2"] if cb["jenis"] == "mutasi" else None,
                         "V3": verdict.get("V3"), "V4": verdict.get("V4"), "V5": verdict.get("V5"), "alasan": cf["alasan"].strip(),
                         "validator": vname, "statement": statement, "imported_at": stamp,
                         "sheet_sha256": fsha, "blank_sha256": blank_sha, "criteria_sha256": meta["criteria"]["sha256"]})
    if problems:
        raise ValueError("impor ditolak:\n" + "\n".join(problems[:40]) + (f"\n... dan {len(problems) - 40} masalah lain" if len(problems) > 40 else ""))
    labeling._write_jsonl(recs, out_jsonl)
    return {"n": len(recs), "jenis": dict(Counter(r["jenis"] for r in recs)), "family": dict(Counter(r["family"] for r in recs if r["family"])),
            "verdict": {v: dict(Counter(r[v] for r in recs if r[v])) for v in ("V1", "V2", "V3", "V4", "V5")},
            "sheet_sha256": fsha, "blank_sha256": blank_sha, "criteria_sha256": meta["criteria"]["sha256"], "imported_at": stamp}


# ------------------------------------------------------------------ 4. himpunan analisis dan kesepakatan

def analysis_sets(records: list[dict]) -> dict:
    """S0 = semua mutasi; S1 = V1 aslinya YA, V2 dan V3 mutasi YA; S2 = anggota S1 dengan V4 dan V5 YA (kriteria beku). Isi: answer_id mutasi, terurut."""
    orig = {r["answer_id"]: r for r in records if r["jenis"] == "asli"}
    muts = [r for r in records if r["jenis"] == "mutasi"]
    s1, s2 = [], []
    for m in muts:
        o = orig.get(m["mutated_from_answer_id"])
        if o is None:
            raise ValueError(f"{m['item_id']}: jawaban asli {m['mutated_from_answer_id']} tidak ada di rekaman")
        if o["V1"] == "YA" and m["V2"] == "YA" and m["V3"] == "YA":
            s1.append(m["answer_id"])
            if m["V4"] == "YA" and m["V5"] == "YA":
                s2.append(m["answer_id"])
    return {"S0": sorted(r["answer_id"] for r in muts), "S1": sorted(s1), "S2": sorted(s2)}


def agreement(records_a: list[dict], records_b: list[dict]) -> dict:
    """Kesepakatan dua penilai per kriteria manusia: n = butir yang keduanya beri nilai, agree = yang sama, disagree = item_id yang berbeda."""
    a, b = {r["item_id"]: r for r in records_a}, {r["item_id"]: r for r in records_b}
    if a.keys() != b.keys():
        raise ValueError("butir kedua penilai tidak sama")
    out = {}
    for v in HUMAN:
        both = [i for i in a if a[i][v] is not None and b[i][v] is not None]
        bad = [i for i in both if a[i][v] != b[i][v]]
        out[v] = {"n": len(both), "agree": len(both) - len(bad), "disagree": bad}
    out["disagreeing_items"] = sorted({i for v in HUMAN for i in out[v]["disagree"]})
    return out


# ------------------------------------------------------------------ 5. laporan Markdown (hanya membaca rekaman)

VERDICTS = ("V1", "V2", "V3", "V4", "V5")
PROVENANCE = ("validator", "statement", "imported_at", "sheet_sha256", "blank_sha256", "criteria_sha256")  # harus satu nilai untuk seluruh rekaman


def _table(rows: list[dict]) -> str:
    """Tabel Markdown dengan sel yang aman: baris baru jadi satu spasi, `|` diloloskan (report._md_table tidak meloloskan). Tanpa baris: 'Tidak ada.'"""
    if not rows:
        return "Tidak ada.\n"
    return _md_table([{k: re.sub(r"[\r\n]+", " ", str(v)).replace("|", "\\|") for k, v in r.items()} for r in rows])


def report_md(records: list[dict], items_doc: dict) -> str:
    """Laporan Markdown dari rekaman impor + berkas butir. Hanya merangkum putusan yang sudah ada; tidak mengisi atau mengubahnya.
    Ditolak (ValueError) bila asal-usul rekaman tidak seragam, hash kriteria != hash beku, atau butir rekaman != butir berkas butir."""
    for k in PROVENANCE:
        n = len({r[k] for r in records})
        if n != 1:
            raise ValueError(f"{k} tidak seragam di seluruh rekaman ({n} nilai berbeda; harus 1)")
    r0 = records[0]
    if r0["criteria_sha256"] != CRITERIA_SHA256:
        raise ValueError(f"SHA256 kriteria rekaman {r0['criteria_sha256']} != hash beku {CRITERIA_SHA256}")
    items = items_doc["items"]
    if [r["item_id"] for r in records] != list(items):
        raise ValueError("butir rekaman != butir berkas butir (item_id atau urutannya berbeda)")
    sets = analysis_sets(records)
    orig = {r["answer_id"]: r for r in records if r["jenis"] == "asli"}
    muts = [r for r in records if r["jenis"] == "mutasi"]
    in1, in2 = set(sets["S1"]), set(sets["S2"])
    S = {"S0": muts, "S1": [m for m in muts if m["answer_id"] in in1], "S2": [m for m in muts if m["answer_id"] in in2]}

    putusan = []
    for v in VERDICTS:
        vals = [r[v] for r in records if r["jenis"] == ("asli" if v == "V1" else "mutasi") and r[v] is not None]
        putusan.append({"kriteria": v, "pemeriksa": "mesin" if v == "V2" else "manusia", "n": len(vals), "YA": vals.count("YA"), "TIDAK": vals.count("TIDAK")})

    per_family = [{"family": f, **{k: sum(m["family"] == f for m in ms) for k, ms in S.items()}} for f in sorted({m["family"] for m in muts})]
    per_family += [{"family": "total", **{k: len(ms) for k, ms in S.items()}},
                   {"family": "jawaban asli", **{k: len({m["mutated_from_answer_id"] for m in ms}) for k, ms in S.items()}},
                   {"family": "klaster (pertanyaan)", **{k: len({m["case_id"] for m in ms}) for k, ms in S.items()}}]

    def sebab(m):  # semua syarat yang gagal (nilainya bukan YA), urut: V1 asli, V2..V5
        o = orig[m["mutated_from_answer_id"]]
        return "; ".join(([f"V1 asli TIDAK ({o['item_id']})"] if o["V1"] != "YA" else []) + [f"{v} TIDAK" for v in VERDICTS[1:] if m[v] != "YA"])
    keluar = [{"item_id": m["item_id"], "answer_id": m["answer_id"], "family": m["family"], "keluar_dari": "S2" if m["answer_id"] in in1 else "S1", "sebab": sebab(m)}
              for m in sorted(muts, key=lambda m: m["item_id"]) if m["answer_id"] not in in2]

    tidak = []
    for r in records:
        pada = [v for v in VERDICTS if r[v] == "TIDAK"]
        if pada:
            alasan = ([r["alasan"]] if r["alasan"] else []) + ([f"V2 (mesin): {items[r['item_id']]['v2_alasan']}"] if r["V2"] == "TIDAK" else [])
            tidak.append({"item_id": r["item_id"], "jenis": r["jenis"], "answer_id": r["answer_id"], "family": r["family"] or NA,
                          "TIDAK pada": ", ".join(pada), "alasan": "; ".join(alasan)})

    info = [f"- Validator: {r0['validator']}", f"- Pernyataan validator: \"{r0['statement']}\"", f"- Waktu impor: {r0['imported_at']}",
            f"- SHA256 lembar terisi: {r0['sheet_sha256']}", f"- SHA256 lembar kosong: {r0['blank_sha256']}", "- Penilai kedua: tidak ada (dicatat sebagai keterbatasan)"]
    return "\n".join([
        "# Validasi ulang mutasi Track M (split test; pasca-uji)\n",
        "Validasi ini dikerjakan setelah test tahap I dijalankan satu kali; ia berupa analisis sensitivitas dan tidak mengubah Tabel 11 maupun H1–H4. "
        f"Kriteria V1–V5 dan himpunan S0–S2 dibekukan di `docs/kriteria_validasi_mutasi_20261127.md` (SHA256 `{r0['criteria_sha256']}`) sebelum lembar dibuat.\n",
        "\n".join(info) + "\n",
        "## 1. Putusan per kriteria\n", _table(putusan),
        "## 2. Himpunan analisis per family\n", _table(per_family),
        "## 3. Mutasi yang keluar dari S1 atau S2\n", _table(keluar),
        "## 4. Butir dengan putusan TIDAK beserta alasan\n", _table(tidak)])


# ------------------------------------------------------------------ CLI

def _add(p, *names: str) -> None:
    for n in names:
        p.add_argument(f"--{n}", required=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Validasi ulang mutasi Track M (split test). Semua jalur eksplisit; tidak ada tulisan bawaan.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="lembar CSV kosong + berkas butir")
    _add(e, "mutants", "labels-all", "splits", "manifest", "cases", "criteria", "out-csv", "out-items")
    e.add_argument("--split", default="test")
    g = sub.add_parser("page", help="halaman HTML offline")
    _add(g, "items", "mutants", "labels-all", "cases", "protocol", "criteria", "pdf-dir", "out")
    g.add_argument("--dpi", type=int, default=100)
    i = sub.add_parser("import", help="impor lembar terisi ke JSONL")
    _add(i, "filled", "blank", "items", "validator", "statement", "out")
    s = sub.add_parser("sets", help="himpunan S0/S1/S2 dari JSONL hasil impor")
    _add(s, "records")
    r = sub.add_parser("report", help="laporan Markdown dari JSONL hasil impor + berkas butir")
    _add(r, "records", "items", "out")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "export":
            info = export_sheet(a.mutants, a.labels_all, a.splits, a.manifest, a.cases, a.criteria, a.out_csv, a.out_items, a.split)
        elif a.cmd == "page":
            info = build_page(a.items, a.mutants, a.labels_all, a.cases, a.protocol, a.criteria, a.pdf_dir, a.out, a.dpi)
        elif a.cmd == "import":
            info = import_sheet(a.filled, a.blank, a.items, a.validator, a.statement, a.out)
        elif a.cmd == "report":
            labeling._guard_new(a.out)
            recs = labeling._jsonl(a.records)
            md = report_md(recs, json.loads(Path(a.items).read_text(encoding="utf-8")))
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(md, encoding="utf-8")
            info = {"out": a.out, "n": {k: len(v) for k, v in analysis_sets(recs).items()}}
        else:
            sets = analysis_sets(labeling._jsonl(a.records))
            info = {**sets, "n": {k: len(v) for k, v in sets.items()}}
    except (ValueError, FileExistsError) as exc:
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if a.cmd == "page":
        print(NOTE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
