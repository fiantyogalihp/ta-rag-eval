"""Pemeriksaan independen 53 butir test Track M (D36): lembar CSV kosong, halaman latihan, halaman pemeriksaan, impor putusan penilai.

Kode ini TIDAK mengisi, menyarankan, atau mengubah putusan. Ia hanya membangun lembar dan halaman buta, lalu memindahkan apa yang diketik
penilai manusia ke JSONL setelah memastikan lembar tidak diubah di luar sel putusan. Kriteria beku: docs/kriteria_pemeriksaan_independen_20261127.md
(jalur + SHA256 di CRITERIA_SHA256; semua perintah menolak berkas kriteria yang hash-nya berbeda).

BERKAS KUNCI (memuat answer_id, asal jawaban, label awal, family, alasan pengecualian): berkas butir (`export --out-items`) dan berkas latihan
(`training --out-json`). JANGAN diberikan kepada penilai. Yang diberikan: lembar CSV kosong, halaman pemeriksaan, halaman latihan.

    python -m ta_rag.independent_check export|training|page|import ...    (semua jalur eksplisit; tidak ada tulisan bawaan)

REKONSILIASI (bagian "Rekonsiliasi" dan "Pasangan valid" kriteria beku), dikerjakan penulis bersama penilai SETELAH putusan mentah diimpor:
    python -m ta_rag.independent_check reconcile-export|reconcile-page|reconcile-import|pv ...
Lembar dan halaman rekonsiliasi membuka asal jawaban dan label awal; hanya bersumber dari putusan mentah, lembar penilai, berkas kasus, dan protokol
(tidak membaca skor, rute, flag, atau hasil evaluator, dan tidak membaca data/results). Putusan mentah tidak pernah diubah; putusan akhir ditulis ke berkas baru.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import labeling, mutation_check, relabel_page

CRITERIA_SHA256 = "f9ca75fcb7f7b1e84010a31754f09184795d343a92ac8e9448ca8ce237b7797e"
COLUMNS = list(relabel_page.REQUIRED)  # item_id, case_id, question, answer, kind, source_quote, rubric, label_baru, alasan_bila_berbeda
FILL = relabel_page.FILL  # label_baru, alasan_bila_berbeda
LABELS = ("LAYAK", "TIDAK_LAYAK", "INSUFFICIENT_EVIDENCE")
MIN_GAP = 6
MAX_ATTEMPTS = 1_000_000
TRAIN_SEED = "independent_check:training"
TRAIN_FAMILIES = ("numeric_value", "unit", "negation")
N_TRAIN_ORIGINALS = 2
REASON_HINT = "Alasan (wajib untuk setiap butir)"
PAGE_TITLE = "Halaman pemeriksaan jawaban"
DOWNLOAD_NAME = "pemeriksaan_independen_isi.csv"
KEY_NOTE = "BERKAS KUNCI: jangan diberikan kepada penilai"
FAMILY_LABEL = {"numeric_value": "angka salah", "unit": "satuan salah", "negation": "negasi salah"}
ORIGINAL_LABEL = "jawaban benar"
SHEET_WORDS = ("mutasi", "mutation")  # kata yang tidak boleh ada di sel lembar (tanpa membedakan huruf)
TRAIN_WORDS = ("mutasi", "mutation", "mutan", "track m", "numeric_value", "clause_deletion")  # idem, untuk halaman latihan
TRAIN_IDS = ("run1:", "M1:", "M2:")  # awalan answer_id; dicocokkan persis
TRAIN_NOTE = ("Periksa kelima contoh pada gambar halaman (kunci terhadap halaman) sebelum halaman latihan diberikan; contoh yang tidak cocok "
              "dikecualikan dengan --exclude ANSWER_ID=alasan lalu perintah dijalankan ulang ke berkas baru.")


# ------------------------------------------------------------------ utilitas

def _json(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def _criteria_sha(criteria_md) -> str:
    sha = labeling._sha256_file(criteria_md)
    if sha != CRITERIA_SHA256:
        raise ValueError(f"SHA256 berkas kriteria {sha} != hash beku {CRITERIA_SHA256}")
    return sha


def _input_shas(paths: dict) -> dict:
    return {k: {"path": str(p), "sha256": labeling._sha256_file(p)} for k, p in paths.items()}


def _case_problems(case_ids, cases: dict) -> list[str]:
    """Kasus harus ada, berjenis answerable, dan punya pertanyaan serta kutipan jangkar."""
    out = []
    for c in sorted(set(case_ids)):
        case = cases.get(c)
        if case is None:
            out.append(f"{c}: tidak ada di berkas kasus")
            continue
        if case.get("kind") != "answerable":
            out.append(f"{c}: kind {case.get('kind')!r}, bukan answerable")
        out += [f"{c}: {f} kosong" for f in ("question", "source_quote") if not (case.get(f) or "").strip()]
    return out


def _anchor(case: dict) -> int:
    sp = case.get("source_page")
    if not isinstance(sp, int) or isinstance(sp, bool) or sp < 1:
        raise ValueError(f"source_page tidak sah untuk {case['case_id']}: {sp!r}")
    return sp


def _leak(text: str, words: tuple, exact: tuple) -> str | None:
    """Penanda terlarang pertama di `text`: `words` tanpa membedakan huruf, `exact` persis. None bila bersih."""
    low = text.casefold()
    hits = [w for w in words if w in low] + [x for x in exact if x in text]
    return hits[0] if hits else None


def _load_manifest(manifest_csv) -> dict:
    manifest: dict[tuple, dict] = {}
    for r in labeling._read_csv(manifest_csv):
        key = (r["case_id"], int(r["slot"]))
        if key in manifest:
            raise ValueError(f"baris manifest ganda: {key}")
        manifest[key] = r
    return manifest


# ------------------------------------------------------------------ urutan butir

def order_items(case_ids: list[str], seed_hex: str, min_gap: int = MIN_GAP, max_attempts: int = MAX_ATTEMPTS) -> tuple[list[int], int]:
    """Permutasi acak deterministik. `case_ids` menurut urutan dasar; hasil (perm, percobaan): perm[k] = indeks dasar butir di posisi k.
    Dipakai permutasi pertama yang menjauhkan setiap dua butir sekasus sedikitnya `min_gap` posisi; `percobaan` = nomornya (mulai 1)."""
    rng, n = random.Random(int(seed_hex, 16)), len(case_ids)
    by_case: dict[str, list[int]] = {}
    for i, c in enumerate(case_ids):
        by_case.setdefault(c, []).append(i)
    groups = [g for g in by_case.values() if len(g) > 1]
    for attempt in range(1, max_attempts + 1):
        perm = list(range(n))
        rng.shuffle(perm)
        pos = [0] * n
        for k, i in enumerate(perm):
            pos[i] = k
        if all(_min_gap(sorted(pos[i] for i in g)) >= min_gap for g in groups):
            return perm, attempt
    raise ValueError(f"tidak ada permutasi dengan jarak sekasus >= {min_gap} posisi dalam {max_attempts} percobaan")


def _min_gap(sorted_positions: list[int]) -> int:
    return min(b - a for a, b in zip(sorted_positions, sorted_positions[1:]))


def _observed_gap(case_ids_in_order: list[str]) -> int | None:
    """Jarak terkecil antara dua butir sekasus pada urutan akhir; None bila tak ada kasus yang berbutir ganda."""
    where: dict[str, list[int]] = {}
    for k, c in enumerate(case_ids_in_order):
        where.setdefault(c, []).append(k)
    gaps = [_min_gap(p) for p in where.values() if len(p) > 1]
    return min(gaps) if gaps else None


# ------------------------------------------------------------------ 1. ekspor lembar kosong + berkas butir (KUNCI)

def export_sheet(mutants_jsonl, labels_all_jsonl, splits_json, cases_jsonl, protocol_json, criteria_md, out_csv, out_items_json,
                 split: str = "test", now: datetime | None = None) -> dict:
    """Lembar kosong (CSV UTF-8 BOM, CRLF; kolom relabel_page.REQUIRED) dan berkas butir. Butir = mutasi di `split` + jawaban aslinya;
    id P01.. menurut `order_items` atas daftar yang diurutkan menurut answer_id. Lembar tidak memuat answer_id, asal, label awal, atau family."""
    labeling._guard_new(out_csv)
    labeling._guard_new(out_items_json)
    csha = _criteria_sha(criteria_md)
    mutants, labels_all = labeling._jsonl(mutants_jsonl), labeling._jsonl(labels_all_jsonl)
    splits, protocol = _json(splits_json), _json(protocol_json)
    cases = {c["case_id"]: c for c in labeling._jsonl(cases_jsonl)}
    items, problems = [], []
    for o, ms in mutation_check._groups(mutants, labels_all, splits, split):
        items.append({"answer_id": o["answer_id"], "jenis": "asli", "case_id": o["case_id"], "family": None, "initial_label": o["label"],
                      "mutated_from_answer_id": None, "text": o["answer"]})
        for _, m in ms:
            if m.get("label") != "TIDAK_LAYAK":
                problems.append(f"{m['answer_id']}: label mutasi {m.get('label')!r}, bukan TIDAK_LAYAK")
            items.append({"answer_id": m["answer_id"], "jenis": "mutasi", "case_id": m["case_id"], "family": m["mutation_family"],
                          "initial_label": m.get("label"), "mutated_from_answer_id": o["answer_id"], "text": m["answer"]})
    problems += _case_problems([it["case_id"] for it in items], cases)
    problems += [f"{it['answer_id']}: jawaban kosong" for it in items if not (it["text"] or "").strip()]
    if problems:
        raise ValueError("ekspor ditolak:\n" + "\n".join(problems))

    items.sort(key=lambda it: it["answer_id"])
    perm, attempt = order_items([it["case_id"] for it in items], CRITERIA_SHA256, MIN_GAP, MAX_ATTEMPTS)
    ordered = [items[i] for i in perm]
    ids = [f"P{k:02d}" for k in range(1, len(ordered) + 1)]
    rows = [{"item_id": pid, "case_id": it["case_id"], "question": cases[it["case_id"]]["question"], "answer": it["text"],
             "kind": cases[it["case_id"]]["kind"], "source_quote": cases[it["case_id"]]["source_quote"],
             "rubric": labeling._rubric(protocol, cases[it["case_id"]]["kind"]), "label_baru": "", "alasan_bila_berbeda": ""}
            for pid, it in zip(ids, ordered)]
    labeling._write_csv(out_csv, rows, COLUMNS)
    try:
        back = labeling._read_csv(out_csv)
        relabel_page._validate_sheet(back)
        answer_ids = tuple(it["answer_id"] for it in items)
        for r in back:
            for col, v in r.items():
                hit = _leak(v, SHEET_WORDS, answer_ids)
                if hit:
                    raise ValueError(f"lembar bocor: sel {r['item_id']}.{col} memuat {hit!r}; lembar tidak ditulis")
    except ValueError:
        Path(out_csv).unlink()  # jangan tinggalkan lembar sebagian
        raise

    n_asli = sum(it["jenis"] == "asli" for it in ordered)
    meta = {"split": split, "created_at": labeling._now(now), "note": KEY_NOTE, "criteria": {"path": str(criteria_md), "sha256": csha},
            "inputs": _input_shas({"mutants_jsonl": mutants_jsonl, "labels_all_jsonl": labels_all_jsonl, "splits_json": splits_json,
                                   "cases_jsonl": cases_jsonl, "protocol_json": protocol_json}),
            "order": {"seed": CRITERIA_SHA256, "min_gap": MIN_GAP, "attempt": attempt, "base_order": "answer_id", "python": sys.version},
            "counts": {"asli": n_asli, "mutasi": len(ordered) - n_asli}, "blank_sha256": labeling._sha256_file(out_csv)}
    keep = ("answer_id", "jenis", "case_id", "family", "initial_label", "mutated_from_answer_id")
    doc = {"meta": meta, "items": {pid: {k: it[k] for k in keep} for pid, it in zip(ids, ordered)}}
    Path(out_items_json).parent.mkdir(parents=True, exist_ok=True)
    Path(out_items_json).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"n": len(ordered), "asli": n_asli, "mutasi": len(ordered) - n_asli, "attempt": attempt,
            "min_gap_observed": _observed_gap([it["case_id"] for it in ordered]), "blank_sha256": meta["blank_sha256"]}


# ------------------------------------------------------------------ 2. latihan (lima contoh dari split validation)

def _lama_baru(row: dict) -> tuple[str, str]:
    old, _, new = row["perubahan"].partition("→")  # sama dengan mutation_check.machine_check: pada `→` pertama
    old, new = old.strip(), new.strip()
    if not old or not new or new == mutation_check.DELETED:
        raise ValueError(f"kolom perubahan manifest tidak dapat dirumuskan sebagai 'lama→baru': {row['perubahan']!r}")
    return old, new


def select_training(mutants: list[dict], labels_all: list[dict], splits: dict, manifest: dict, exclude: dict[str, str] | None = None) -> dict:
    """Lima contoh latihan menurut bagian "Latihan" kriteria beku: satu mutasi validation per family TRAIN_FAMILIES (kunci terkecil di antara
    yang lolos cek mesin V2) + N_TRAIN_ORIGINALS jawaban asli lari 1 berlabel LAYAK dari kasus lain (kunci terkecil). `exclude` {answer_id: alasan}:
    pengecualian penulis; calon berikutnya pada urutan kunci menggantikannya. Id pengecualian yang tak pernah dijumpai sebagai calon = galat."""
    exclude = {a: (why or "").strip() for a, why in (exclude or {}).items()}
    if any(not why for why in exclude.values()):
        raise ValueError(f"alasan pengecualian wajib diisi: {sorted(a for a, why in exclude.items() if not why)}")
    by = {r["answer_id"]: r for r in labels_all}
    seen: set[str] = set()
    skipped, excluded, muts, origs = [], [], [], []

    def dropped(aid: str) -> bool:  # calon dijumpai; True bila dikecualikan penulis (dicatat)
        seen.add(aid)
        if aid in exclude:
            excluded.append({"answer_id": aid, "reason": exclude[aid]})
        return aid in exclude

    for fam in TRAIN_FAMILIES:
        pool = sorted((m for m in mutants if splits.get(m["answer_id"]) == "validation" and m["mutation_family"] == fam),
                      key=lambda m: labeling._key(TRAIN_SEED, m["answer_id"]))
        for m in pool:
            if dropped(m["answer_id"]):
                continue
            o = by.get(m["mutated_from_answer_id"])
            if m.get("label") != "TIDAK_LAYAK" or o is None or o["label"] != "LAYAK" or splits.get(o["answer_id"]) != "validation":
                raise ValueError(f"{m['answer_id']}: calon latihan tidak konsisten (mutasi harus TIDAK_LAYAK; jawaban asli harus ada, LAYAK, dan di split validation)")
            row = manifest.get((m["case_id"], mutation_check._slot(m["pair_id"])))
            v2, why = mutation_check.machine_check(o["answer"], m["answer"], row)
            if v2 != "YA":
                skipped.append({"answer_id": m["answer_id"], "reason": "V2 TIDAK: " + why})
                continue
            lama, baru = _lama_baru(row)
            muts.append({"answer_id": m["answer_id"], "case_id": m["case_id"], "kunci": "TIDAK_LAYAK", "jenis_contoh": FAMILY_LABEL[fam],
                         "penjelasan": f"Halaman menyatakan «{lama}»; jawaban menyatakan «{baru}». Satu fakta tidak sesuai dengan halaman, sehingga TIDAK_LAYAK.",
                         "answer": m["answer"]})
            break
        else:
            raise ValueError(f"tidak ada calon latihan untuk family {fam} (semua dikecualikan atau gagal cek mesin V2)")

    taken = {x["case_id"] for x in muts}
    pool = sorted((r for r in labels_all if splits.get(r["answer_id"]) == "validation" and r["answer_id"].startswith("run1:") and r["label"] == "LAYAK"
                   and r.get("kind") == "answerable" and r.get("origin") != "mutation" and r["case_id"] not in taken),
                  key=lambda r: labeling._key(TRAIN_SEED, r["answer_id"]))
    for r in pool:
        if dropped(r["answer_id"]):
            continue
        origs.append({"answer_id": r["answer_id"], "case_id": r["case_id"], "kunci": "LAYAK", "jenis_contoh": ORIGINAL_LABEL,
                      "penjelasan": "Setiap klaim yang menjawab pertanyaan didukung kutipan pada halaman jangkar, sehingga LAYAK.", "answer": r["answer"]})
        if len(origs) == N_TRAIN_ORIGINALS:
            break
    if len(origs) < N_TRAIN_ORIGINALS:
        raise ValueError(f"calon jawaban asli latihan hanya {len(origs)}, perlu {N_TRAIN_ORIGINALS}")
    lost = sorted(set(exclude) - seen)
    if lost:
        raise ValueError(f"id pengecualian bukan calon latihan (salah ketik?) atau tak pernah dicapai menurut urutan kunci: {lost}")
    items = sorted(muts + origs, key=lambda x: labeling._key(TRAIN_SEED + ":order", x["answer_id"]))
    return {"items": items, "skipped": skipped, "excluded": excluded}


def _training_page(items: list[dict], cases: dict, images: dict, rubric: list[str]) -> str:
    esc = mutation_check._esc
    steps = ["Halaman ini berisi lima contoh latihan. Nilai setiap contoh dengan rubrik terkunci sebelum membuka kunci.",
             "Jawaban dinilai terhadap gambar halaman PDF di samping teks.",
             "Pilih INSUFFICIENT_EVIDENCE hanya bila kutipan dan halaman tidak cukup untuk memutuskan.",
             "Setelah latihan, buka halaman pemeriksaan dan nilai semua butir. Jangan memakai alat AI."]
    steps_html, rubric_html = "".join(f"<li>{esc(s)}</li>" for s in steps), "".join(f"<li>{esc(x)}</li>" for x in rubric)
    head = ('<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>Latihan pemeriksaan jawaban</title>\n<style>{mutation_check.CSS}</style>\n</head>\n<body>\n<header>\n<h1>Latihan pemeriksaan jawaban</h1>\n"
            f"<section><h2>Petunjuk</h2><ol>{steps_html}</ol></section>\n"
            f"<section><h2>Rubrik terkunci</h2><ul>{rubric_html}</ul></section>\n</header>\n<main>\n")
    body = []
    for k, it in enumerate(items, 1):
        case = cases[it["case_id"]]
        p, fname = case["source_page"], esc(case["source_file"])
        fig = mutation_check._figure(images[f"{case['source_file']}#{p}"], p, fname, False)
        body.append(
            f'<section id="L{k}"><h2>Contoh {k} dari {len(items)} · {fname} hlm. {p}</h2><div class="cols"><div>'
            f'<h4>Pertanyaan</h4><p class="txt">{esc(case["question"])}</p>'
            f'<h4>Kutipan jangkar</h4><p class="txt">{esc(case["source_quote"])}</p>'
            f'<h4>Jawaban</h4><p class="txt">{esc(it["answer"])}</p>'
            f'<details><summary>Kunci</summary><p><strong>{esc(it["kunci"])}</strong> · {esc(it["jenis_contoh"])}</p>'
            f'<p class="txt">{esc(it["penjelasan"])}</p></details>'
            f'</div><div class="hal">{fig}</div></div></section>')
    return head + "\n".join(body) + "\n</main>\n</body>\n</html>\n"


def export_training(mutants_jsonl, labels_all_jsonl, splits_json, manifest_csv, cases_jsonl, protocol_json, criteria_md, pdf_dir, out_json, out_html,
                    exclude: dict[str, str] | None = None, dpi: int = 100, now: datetime | None = None) -> dict:
    """Halaman latihan (satu HTML statis tanpa skrip; kunci di <details>) + berkas latihan (KUNCI: answer_id, kunci, pengecualian, calon yang dilewati)."""
    labeling._guard_new(out_json)
    labeling._guard_new(out_html)
    csha = _criteria_sha(criteria_md)
    sel = select_training(labeling._jsonl(mutants_jsonl), labeling._jsonl(labels_all_jsonl), _json(splits_json), _load_manifest(manifest_csv), exclude)
    cases = {c["case_id"]: c for c in labeling._jsonl(cases_jsonl)}
    items = sel["items"]
    problems = _case_problems([it["case_id"] for it in items], cases)
    if problems:
        raise ValueError("latihan ditolak:\n" + "\n".join(problems))
    sha_ok, need = {}, {}
    for it in items:
        case = cases[it["case_id"]]
        pg = _anchor(case)
        pdf = relabel_page.pdf_checked(case, pdf_dir, sha_ok)
        need[f"{case['source_file']}#{pg}"] = (pdf, pg)
    images = relabel_page.render_images(need, dpi)
    text = _training_page(items, cases, images, labeling._rubric(_json(protocol_json), "answerable").split(" | "))
    hit = _leak(re.sub(r"data:image/png;base64,[A-Za-z0-9+/=]+", "", text), TRAIN_WORDS, TRAIN_IDS + tuple(it["answer_id"] for it in items))
    if hit:
        raise ValueError(f"halaman latihan bocor: memuat {hit!r}; tidak ditulis")  # diperiksa sebelum menulis apa pun
    keep = ("answer_id", "case_id", "kunci", "jenis_contoh", "penjelasan")
    meta = {"created_at": labeling._now(now), "note": KEY_NOTE, "criteria": {"path": str(criteria_md), "sha256": csha},
            "inputs": _input_shas({"mutants_jsonl": mutants_jsonl, "labels_all_jsonl": labels_all_jsonl, "splits_json": splits_json,
                                   "manifest_csv": manifest_csv, "cases_jsonl": cases_jsonl, "protocol_json": protocol_json}),
            "excluded": sel["excluded"], "skipped": sel["skipped"]}
    doc = {"meta": meta, "items": {f"L{k}": {c: it[c] for c in keep} for k, it in enumerate(items, 1)}}
    Path(out_json).parent.mkdir(parents=True, exist_ok=True)
    Path(out_json).write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path(out_html).parent.mkdir(parents=True, exist_ok=True)
    Path(out_html).write_text(text, encoding="utf-8")
    return {"items": len(items), "skipped": len(sel["skipped"]), "excluded": len(sel["excluded"]), "images": len(images), "bytes": Path(out_html).stat().st_size}


# ------------------------------------------------------------------ 3. halaman pemeriksaan

def build_page(sheet_csv, items_json, cases_jsonl, pdf_dir, out_html, dpi: int = 100) -> dict:
    """Halaman offline relabel_page atas lembar kosong hasil ekspor (butir P01..): hanya bila lembar dan berkas kasus sama dengan saat ekspor."""
    labeling._guard_new(out_html)
    meta = _json(items_json)["meta"]
    if meta["criteria"]["sha256"] != CRITERIA_SHA256:
        raise ValueError("SHA256 kriteria di berkas butir != hash beku")
    if labeling._sha256_file(sheet_csv) != meta["blank_sha256"]:
        raise ValueError("lembar != lembar kosong hasil ekspor (SHA256 berbeda)")
    if labeling._sha256_file(cases_jsonl) != meta["inputs"]["cases_jsonl"]["sha256"]:
        raise ValueError("berkas kasus berubah sejak lembar diekspor (SHA256 berbeda)")
    return relabel_page.build_page(sheet_csv, cases_jsonl, pdf_dir, out_html, DOWNLOAD_NAME, None, dpi, reason_hint=REASON_HINT, page_title=PAGE_TITLE)


# ------------------------------------------------------------------ 4. impor lembar terisi

def _nl(s: str) -> str:
    return s.replace("\r\n", "\n").replace("\r", "\n")  # penyunting spreadsheet boleh mengganti jenis baris baru di dalam sel


def import_sheet(filled_csv, blank_csv, items_json, labels_all_jsonl, rater: str, ai_assistance: str, statement: str, out_jsonl,
                 now: datetime | None = None) -> dict:
    """Memindahkan putusan penilai dari lembar terisi ke JSONL setelah memastikan lembar tidak diubah di luar dua sel putusan. Putusan disimpan apa
    adanya (label harus salah satu LABELS; alasan wajib untuk setiap butir). Semua masalah dilaporkan sekaligus; tidak ada yang ditulis bila ada masalah."""
    labeling._guard_new(out_jsonl)
    doc = _json(items_json)
    meta, items = doc["meta"], doc["items"]
    problems, rname = [], (rater or "").strip()
    validators = {labeling._norm(r.get("validator")).casefold() for r in labeling._jsonl(labels_all_jsonl)} - {""}
    if not rname:
        problems.append("penilai (rater) kosong")
    elif not validators:
        problems.append("labels_all tidak memuat nama validator; tidak dapat memastikan penilai bukan validator pertama")
    else:
        rn = labeling._norm(rname).casefold()
        same = sorted(v for v in validators if rn in v or v in rn)  # sama, memuat, atau termuat; shortcut: nama pendek yang kebetulan termuat ikut ditolak, tulis nama lengkap penilai
        if same:
            problems.append(f"penilai {rname!r} sama dengan, memuat, atau termuat dalam nama validator pertama ({', '.join(same)}): penilai harus orang lain")
    if ai_assistance not in ("none", "disclosed"):
        problems.append(f"ai_assistance harus 'none' atau 'disclosed', ditemukan {ai_assistance!r}")
    if not (statement or "").strip():
        problems.append("pernyataan (statement) kosong")
    if meta["criteria"]["sha256"] != CRITERIA_SHA256:
        problems.append("SHA256 kriteria di berkas butir != hash beku")
    blank_sha = labeling._sha256_file(blank_csv)
    if blank_sha != meta["blank_sha256"]:
        problems.append("lembar kosong != lembar kosong hasil ekspor (SHA256 berbeda)")

    def grid(p, name):
        g = mutation_check._grid(p)
        if not g:
            problems.append(f"{name} tidak memuat baris")
        return (g[0], g[1:]) if g else ([], [])

    head_b, blank = grid(blank_csv, "lembar kosong")
    head_f, fill = grid(filled_csv, "lembar terisi")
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
            cb, cf = dict(zip(COLUMNS, b)), dict(zip(COLUMNS, f))
            problems += [f"{iid}.{c}: sel bukan putusan diubah" for c in COLUMNS if c not in FILL and _nl(cf[c]) != _nl(cb[c])]
            label, reason = cf["label_baru"].strip(), cf["alasan_bila_berbeda"].strip()
            if label not in LABELS:
                problems.append(f"{iid}.label_baru: harus salah satu dari {list(LABELS)}, ditemukan {cf['label_baru']!r}")
            if not reason:
                problems.append(f"{iid}.alasan_bila_berbeda: alasan wajib untuk setiap butir")
            it = items[iid]
            recs.append({"item_id": iid, "answer_id": it["answer_id"], "jenis": it["jenis"], "case_id": it["case_id"], "family": it["family"],
                         "mutated_from_answer_id": it["mutated_from_answer_id"], "initial_label": it["initial_label"],
                         "rater_label": label, "rater_reason": reason, "rater": rname, "ai_assistance": ai_assistance, "statement": statement,
                         "imported_at": stamp, "sheet_sha256": fsha, "blank_sha256": blank_sha, "criteria_sha256": meta["criteria"]["sha256"]})
    if problems:
        raise ValueError("impor ditolak:\n" + "\n".join(problems[:40]) + (f"\n... dan {len(problems) - 40} masalah lain" if len(problems) > 40 else ""))
    labeling._write_jsonl(recs, out_jsonl)
    agreement = {}
    for jenis in ("asli", "mutasi"):
        rs = [r for r in recs if r["jenis"] == jenis]
        diff = [r["item_id"] for r in rs if r["rater_label"] != r["initial_label"]]
        agreement[jenis] = {"n": len(rs), "agree": len(rs) - len(diff), "disagree": diff}
    return {"n": len(recs), "rater": rname, "ai_assistance": ai_assistance, "eligible_as_independent": ai_assistance == "none",
            "labels": dict(Counter(r["rater_label"] for r in recs)), "agreement": agreement,
            "sheet_sha256": fsha, "blank_sha256": blank_sha, "imported_at": stamp}


# ------------------------------------------------------------------ 5. rekonsiliasi putusan mentah dan pasangan valid (PV)

YT = ("YA", "TIDAK")
RECON_FILL = ("putusan_akhir", "alasan_akhir", "kesalahan_dari_blok", "catatan_b")
RECON_COLUMNS = ["item_id", "answer_id", "jenis", "family", "case_id", "question", "source_quote", "answer", "answer_asli", "blok_berubah",
                 "initial_label", "rater_label", "rater_reason", "perlu_a", "perlu_b", *RECON_FILL]
RECON_RAW = ("answer_id", "jenis", "family", "case_id", "initial_label", "rater_label", "rater_reason", "perlu_a", "perlu_b")  # sel turunan putusan mentah
RECON_TITLE = "Halaman rekonsiliasi pemeriksaan"
RAW_KEYS = ("item_id", "answer_id", "jenis", "case_id", "family", "mutated_from_answer_id", "initial_label", "rater_label", "rater_reason", "rater",
            "ai_assistance", "statement", "imported_at", "sheet_sha256", "blank_sha256", "criteria_sha256")
ITEM_KEYS = ("answer_id", "jenis", "case_id", "family", "initial_label", "mutated_from_answer_id")  # harus sama di putusan mentah dan berkas butir
NO_BLOCK = "(tidak ada blok yang berubah)"


def _refuse(title: str, problems: list[str]) -> None:
    if problems:
        raise ValueError(f"{title} ditolak:\n" + "\n".join(problems[:40]) + (f"\n... dan {len(problems) - 40} masalah lain" if len(problems) > 40 else ""))


def _raw_problems(raw: list[dict]) -> list[str]:
    """Putusan mentah harus utuh sebelum diolah: kunci lengkap, item_id dan answer_id tak ganda, jenis dan label sah, label awal sesuai jenis, hash
    kriteria beku, dan tiap mutasi punya jawaban asli (kasus sama) di antara butir."""
    if not raw:
        return ["putusan mentah kosong"]
    lost = [(r.get("item_id"), [k for k in RAW_KEYS if k not in r]) for r in raw if any(k not in r for k in RAW_KEYS)]
    if lost:
        return [f"putusan mentah tidak lengkap, kunci hilang: {lost[:5]}"]
    out = [f"{k} ganda di putusan mentah: {v}" for k in ("item_id", "answer_id") for v, n in Counter(r[k] for r in raw).items() if n > 1]
    if {r["criteria_sha256"] for r in raw} != {CRITERIA_SHA256}:
        out.append("criteria_sha256 di putusan mentah != hash beku")
    asli = {r["answer_id"]: r["case_id"] for r in raw if r["jenis"] == "asli"}
    for r in raw:
        i, mut = r["item_id"], r["jenis"] == "mutasi"
        if r["jenis"] not in ("asli", "mutasi"):
            out.append(f"{i}.jenis: {r['jenis']!r} bukan asli atau mutasi")
        if r["initial_label"] != ("TIDAK_LAYAK" if mut else "LAYAK"):
            out.append(f"{i}.initial_label: {r['initial_label']!r} tidak sesuai jenis {r['jenis']}")
        if r["rater_label"] not in LABELS:
            out.append(f"{i}.rater_label: {r['rater_label']!r} bukan salah satu dari {list(LABELS)}")
        if mut and asli.get(r["mutated_from_answer_id"]) != r["case_id"]:
            out.append(f"{i}: jawaban asli {r['mutated_from_answer_id']!r} tidak ada di antara butir atau beda kasus")
    return out


def _recon_rows(raw: list[dict]) -> list[dict]:
    """Butir yang direkonsiliasi menurut putusan mentah (raw sudah utuh): (a) putusan penilai != label awal, (b) setiap mutasi. Urut (case_id, jawaban asli
    lalu mutasinya menurut answer_id); tiap baris = rekaman mentah + perlu_a dan perlu_b (YA/TIDAK)."""
    def key(r):
        return r["case_id"], r["answer_id"] if r["jenis"] == "asli" else r["mutated_from_answer_id"], r["jenis"] != "asli", r["answer_id"]
    out = []
    for r in sorted(raw, key=key):
        a, b = r["rater_label"] != r["initial_label"], r["jenis"] == "mutasi"
        if a or b:
            out.append({**r, "perlu_a": "YA" if a else "TIDAK", "perlu_b": "YA" if b else "TIDAK"})
    return out


def _blok_berubah(original: str, mutant: str) -> str:
    """Blok token yang berubah dari jawaban asli ke mutasi, dihitung kode: «lama» → «baru»; sisipan murni ditulis (tidak ada) → «baru», hapusan murni
    «lama» → (dihapus). Lebih dari satu blok: semua dicantumkan bernomor; tanpa blok: NO_BLOCK. Tidak pernah gagal."""
    a, b = original.split(), mutant.split()
    parts = [(f"«{' '.join(a[i1:i2])}»" if i2 > i1 else "(tidak ada)") + " → " + (f"«{' '.join(b[j1:j2])}»" if j2 > j1 else mutation_check.DELETED)
             for _, i1, i2, j1, j2 in mutation_check._opcodes(original, mutant)]
    if len(parts) <= 1:
        return "".join(parts) or NO_BLOCK
    return f"{len(parts)} blok: " + "; ".join(f"[{k}] {p}" for k, p in enumerate(parts, 1))


def _blank_problems(head: list[str], rows: list[list[str]], raw: list[dict]) -> list[str]:
    """Lembar rekonsiliasi kosong harus berasal dari putusan mentah ini (raw sudah utuh): header, butir beserta urutannya, sel turunan putusan mentah,
    blok yang berubah, dan keempat sel isian kosong. Dipakai impor dan halaman."""
    if head != RECON_COLUMNS:
        return [f"header lembar rekonsiliasi {head} != {RECON_COLUMNS}"]
    want = _recon_rows(raw)
    if [r[0] for r in rows] != [w["item_id"] for w in want]:
        return ["butir lembar rekonsiliasi != butir yang harus direkonsiliasi menurut putusan mentah (item_id atau urutan): lembar bukan dari putusan mentah ini"]
    out = []
    for w, r in zip(want, rows):
        iid = w["item_id"]
        if len(r) != len(RECON_COLUMNS):
            out.append(f"{iid}: jumlah sel {len(r)} != {len(RECON_COLUMNS)} pada lembar kosong")
            continue
        c = dict(zip(RECON_COLUMNS, r))
        out += [f"{iid}.{k}: lembar kosong != putusan mentah" for k in RECON_RAW if _nl(c[k]) != _nl(w[k] or "")]
        out += [f"{iid}.{k}: lembar kosong sudah terisi" for k in RECON_FILL if c[k].strip()]
        if w["jenis"] == "mutasi":
            if c["blok_berubah"] != _blok_berubah(c["answer_asli"], c["answer"]):
                out.append(f"{iid}.blok_berubah: tidak sama dengan hasil hitung dari answer_asli dan answer")
        elif c["answer_asli"] or c["blok_berubah"]:
            out.append(f"{iid}: answer_asli dan blok_berubah harus kosong untuk jawaban asli")
    return out


def export_reconciliation(raw_jsonl, items_json, blank_csv, out_csv, now: datetime | None = None) -> dict:
    """Lembar rekonsiliasi kosong (CSV UTF-8 BOM, CRLF; kolom RECON_COLUMNS): baris = butir (a) yang putusan penilainya berbeda dari label awal ditambah
    setiap mutasi (b), urut (case_id, jawaban asli lalu mutasinya menurut answer_id). Teks disalin dari lembar kosong yang dilihat penilai; jawaban asli
    sebuah mutasi diambil dari butir ber-answer_id mutated_from_answer_id; blok yang berubah dihitung kode. Putusan mentah, berkas butir, dan lembar kosong
    harus sama (butir, answer_id, jenis, hash). Semua masalah dilaporkan sekaligus; tidak ada yang ditulis bila ada masalah."""
    labeling._guard_new(out_csv)
    raw, doc = labeling._jsonl(raw_jsonl), _json(items_json)
    meta, items = doc["meta"], doc["items"]
    blank_sha, problems = labeling._sha256_file(blank_csv), _raw_problems(raw)
    if meta["criteria"]["sha256"] != CRITERIA_SHA256:
        problems.append("SHA256 kriteria di berkas butir != hash beku")
    if blank_sha != meta["blank_sha256"]:
        problems.append("lembar kosong != lembar kosong hasil ekspor (SHA256 berbeda)")
    rows = labeling._read_csv(blank_csv)
    try:
        relabel_page._validate_sheet(rows)
    except ValueError as exc:
        problems.append(f"lembar kosong tidak sah: {exc}")
    if not problems:  # putusan mentah dan lembar utuh: baru boleh dicocokkan
        text = {r["item_id"]: r for r in rows}
        if [r["item_id"] for r in raw] != list(items) or list(text) != list(items):
            problems.append("butir putusan mentah, berkas butir, dan lembar kosong tidak sama (item_id atau urutan)")
        else:
            for r in raw:
                it, b = items[r["item_id"]], text[r["item_id"]]
                problems += [f"{r['item_id']}.{k}: putusan mentah {r[k]!r} != berkas butir {it[k]!r}" for k in ITEM_KEYS if r[k] != it[k]]
                if b["case_id"] != r["case_id"]:
                    problems.append(f"{r['item_id']}.case_id: lembar kosong {b['case_id']!r} != putusan mentah {r['case_id']!r}")
            if {r["blank_sha256"] for r in raw} != {blank_sha}:
                problems.append("blank_sha256 di putusan mentah != SHA256 lembar kosong")
    _refuse("ekspor rekonsiliasi", problems)

    answer = {r["answer_id"]: text[r["item_id"]]["answer"] for r in raw}
    sel, out = _recon_rows(raw), []
    for w in sel:
        b, mut = text[w["item_id"]], w["jenis"] == "mutasi"
        old = answer[w["mutated_from_answer_id"]] if mut else ""
        out.append({"item_id": w["item_id"], "answer_id": w["answer_id"], "jenis": w["jenis"], "family": w["family"] or "", "case_id": w["case_id"],
                    "question": b["question"], "source_quote": b["source_quote"], "answer": b["answer"], "answer_asli": old,
                    "blok_berubah": _blok_berubah(old, b["answer"]) if mut else "", "initial_label": w["initial_label"], "rater_label": w["rater_label"],
                    "rater_reason": w["rater_reason"], "perlu_a": w["perlu_a"], "perlu_b": w["perlu_b"], **dict.fromkeys(RECON_FILL, "")})
    if not out:
        raise ValueError("ekspor rekonsiliasi ditolak: tidak ada butir yang perlu direkonsiliasi")
    labeling._write_csv(out_csv, out, RECON_COLUMNS)
    return {"items": len(raw), "rows": len(out), "perlu_a": sum(w["perlu_a"] == "YA" for w in sel), "perlu_b": sum(w["perlu_b"] == "YA" for w in sel),
            "created_at": labeling._now(now), "blank_sha256": labeling._sha256_file(out_csv), "raw_sha256": labeling._sha256_file(raw_jsonl),
            "items_sha256": labeling._sha256_file(items_json), "rater_blank_sha256": blank_sha}


def _recon_card(c: dict) -> str:
    """Kartu satu baris lembar rekonsiliasi (sel -> HTML). Jawaban mutasi: jawaban asli dan mutasi bertanda blok yang berubah, ditambah blok hasil hitung kode."""
    esc, mut = mutation_check._esc, c["jenis"] == "mutasi"
    kind = f"jawaban mutasi · family {esc(c['family'])}" if mut else "jawaban asli"
    need_a = ("<strong>(a) YA</strong>: putusan penilai berbeda dari label awal; isi putusan_akhir dan alasan_akhir." if c["perlu_a"] == "YA"
              else "(a) TIDAK: putusan penilai sama dengan label awal.")
    need_b = ("<strong>(b) YA</strong>: isi kesalahan_dari_blok (YA atau TIDAK) dan, bila TIDAK, catatan_b." if c["perlu_b"] == "YA"
              else "(b) TIDAK: bukan jawaban mutasi.")
    if mut:
        ops = mutation_check._opcodes(c["answer_asli"], c["answer"])
        old_ops = [(t, j1, j2, i1, i2) for t, i1, i2, j1, j2 in ops if i2 > i1]  # tanda pada jawaban asli: hanya blok yang ada di sana
        answers = (f'<h4>Jawaban asli</h4><p class="txt">{mutation_check._marked(c["answer_asli"], old_ops)}</p>'
                   f'<h4>Jawaban mutasi</h4><p class="txt">{mutation_check._marked(c["answer"], ops)}</p>'
                   f'<h4>Blok yang berubah (dihitung kode dari kedua jawaban)</h4><p class="txt">{esc(c["blok_berubah"])}</p>')
    else:
        answers = f'<h4>Jawaban</h4><p class="txt">{esc(c["answer"])}</p>'
    return (f'<article id="{esc(c["item_id"])}"><h3>{esc(c["item_id"])} · {esc(c["answer_id"])} · {kind}</h3>'
            f"<p>{need_a}<br>{need_b}</p>"
            f'<h4>Pertanyaan</h4><p class="txt">{esc(c["question"])}</p><h4>Kutipan jangkar</h4><p class="txt">{esc(c["source_quote"])}</p>'
            f"{answers}"
            f'<table class="blok"><thead><tr><th>Label awal</th><th>Putusan penilai</th></tr></thead>'
            f'<tbody><tr><td>{esc(c["initial_label"])}</td><td>{esc(c["rater_label"])}</td></tr></tbody></table>'
            f'<h4>Alasan penilai</h4><p class="txt">{esc(c["rater_reason"])}</p></article>')


def build_reconciliation_page(sheet_csv, raw_jsonl, items_json, cases_jsonl, protocol_json, pdf_dir, out_html, dpi: int = 100) -> dict:
    """Halaman HTML offline tanpa skrip atas lembar rekonsiliasi kosong: petunjuk, rubrik terkunci, lalu per kasus gambar halaman jangkar (halaman fisik yang
    dilihat penilai) dan satu kartu per baris lembar (pertanyaan, kutipan, jawaban, label awal, putusan dan alasan penilai, butir (a)/(b) yang berlaku).
    Hanya bila lembar berasal dari putusan mentah ini dan berkas kasus serta protokol sama dengan saat ekspor. Tidak memuat dan tidak membaca skor, rute,
    flag, nama konfigurasi, hasil evaluator, atau data/results."""
    labeling._guard_new(out_html)
    meta, raw, grid = _json(items_json)["meta"], labeling._jsonl(raw_jsonl), mutation_check._grid(sheet_csv)
    if not grid:
        raise ValueError("lembar rekonsiliasi tidak memuat baris")
    problems = _raw_problems(raw)
    if meta["criteria"]["sha256"] != CRITERIA_SHA256:
        problems.append("SHA256 kriteria di berkas butir != hash beku")
    problems += [f"{k} berubah sejak lembar diekspor (SHA256 berbeda)" for k, p in (("cases_jsonl", cases_jsonl), ("protocol_json", protocol_json))
                 if labeling._sha256_file(p) != meta["inputs"][k]["sha256"]]
    if not problems:
        problems += _blank_problems(grid[0], grid[1:], raw)
    cases = {c["case_id"]: c for c in labeling._jsonl(cases_jsonl)}
    if not problems:
        problems += _case_problems([r[RECON_COLUMNS.index("case_id")] for r in grid[1:]], cases)
    _refuse("halaman rekonsiliasi", problems)

    cells = [dict(zip(RECON_COLUMNS, r)) for r in grid[1:]]
    groups: dict[str, list[dict]] = {}
    for c in cells:
        groups.setdefault(c["case_id"], []).append(c)
    sha_ok, need = {}, {}
    for cid in groups:
        need[cid] = (relabel_page.pdf_checked(cases[cid], pdf_dir, sha_ok), _anchor(cases[cid]))
    images = relabel_page.render_images(need, dpi)

    esc, sheet_sha, raw_sha = mutation_check._esc, labeling._sha256_file(sheet_csv), labeling._sha256_file(raw_jsonl)
    steps = ["Buka lembar rekonsiliasi kosong (CSV) di aplikasi spreadsheet. Isi hanya empat kolom isian: <code>putusan_akhir</code>, <code>alasan_akhir</code>, "
             "<code>kesalahan_dari_blok</code>, <code>catatan_b</code>. Sel lain jangan diubah.",
             "Butir (a) ditandai <code>perlu_a</code> = YA: putusan penilai berbeda dari label awal. Buka gambar halaman bersama, lalu isi <code>putusan_akhir</code> "
             "(LAYAK, TIDAK_LAYAK, atau INSUFFICIENT_EVIDENCE) dan <code>alasan_akhir</code>.",
             "Butir (b) ditandai <code>perlu_b</code> = YA, yaitu setiap jawaban mutasi. Isi <code>kesalahan_dari_blok</code> dengan YA bila kesalahan fakta pada "
             "jawaban itu berasal dari bagian yang berbeda dari jawaban aslinya (blok yang ditandai), atau TIDAK bila tidak. Setiap TIDAK wajib disertai "
             "<code>catatan_b</code>.",
             "Putusan diambil dari gambar halaman PDF, kutipan jangkar, dan rubrik terkunci. Sel yang tidak berlaku untuk suatu baris dibiarkan kosong.",
             "Simpan sebagai CSV (pemisah koma, UTF-8)."]
    steps_html = "".join(f"<li>{x}</li>" for x in steps)
    rubric = "".join(f"<li>{esc(x)}</li>" for x in labeling._rubric(_json(protocol_json), "answerable").split(" | "))
    nav = "".join(f'<a href="#{esc(c["item_id"])}">{esc(c["item_id"])}</a>' for c in cells)
    head = ('<!doctype html>\n<html lang="id">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{RECON_TITLE}</title>\n<style>{mutation_check.CSS}</style>\n</head>\n<body>\n<header>\n<h1>{RECON_TITLE}</h1>\n"
            f'<p class="muted">{mutation_check.NOTE} SHA256 lembar rekonsiliasi: {sheet_sha}. SHA256 putusan mentah: {raw_sha}. SHA256 kriteria: {CRITERIA_SHA256}.</p>\n'
            f"<section><h2>Cara mengisi</h2><ol>{steps_html}</ol></section>\n"
            f"<section><h2>Rubrik terkunci</h2><ul>{rubric}</ul></section>\n"
            f'<nav aria-label="Daftar butir">{nav}</nav>\n</header>\n<main>\n')
    body = []
    for n, (cid, cs) in enumerate(groups.items(), 1):
        case, page = cases[cid], need[cid][1]
        fname = esc(case["source_file"])
        body.append(f'<section id="K{n}"><h2>Kasus {esc(cid)} · {fname} hlm. {page}</h2><div class="cols"><div>' + "".join(_recon_card(c) for c in cs)
                    + f'</div><div class="hal">{mutation_check._figure(images[cid], page, fname, False)}</div></div></section>')
    out = Path(out_html)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(head + "\n".join(body) + "\n</main>\n</body>\n</html>\n", encoding="utf-8")
    return {"rows": len(cells), "groups": len(groups), "images": len(images), "bytes": out.stat().st_size, "sheet_sha256": sheet_sha, "raw_sha256": raw_sha}


def pv_pairs(records: list[dict]) -> dict:
    """Pasangan valid (PV) dari rekaman rekonsiliasi: mutasi m dengan jawaban asli o masuk bila final(o) = LAYAK, final(m) = TIDAK_LAYAK, dan
    error_from_changed_block(m) = YA. Alasan keluar (semua yang berlaku; INSUFFICIENT_EVIDENCE pada o atau m juga menggugurkan syarat LAYAK/TIDAK_LAYAK
    dan dihitung terpisah): original_not_layak, mutation_not_tidak_layak, block_tidak, insufficient_evidence."""
    bad = [r.get("item_id") for r in records if "final_label" not in r or "error_from_changed_block" not in r]
    if bad:
        raise ValueError(f"bukan rekaman rekonsiliasi (final_label atau error_from_changed_block tidak ada): {bad[:5]}")
    by = {r["answer_id"]: r for r in records}
    pv, pairs, why = [], [], {}
    for m in sorted((r for r in records if r["jenis"] == "mutasi"), key=lambda r: r["answer_id"]):
        o = by.get(m["mutated_from_answer_id"])
        if o is None or o["jenis"] != "asli":
            raise ValueError(f"{m['item_id']}: jawaban asli {m['mutated_from_answer_id']!r} tidak ada di rekaman")
        if m["error_from_changed_block"] not in YT:
            raise ValueError(f"{m['item_id']}: error_from_changed_block harus YA atau TIDAK, ditemukan {m['error_from_changed_block']!r}")
        fo, fm = o["final_label"], m["final_label"]
        reasons = [name for name, hit in (("original_not_layak", fo != "LAYAK"), ("mutation_not_tidak_layak", fm != "TIDAK_LAYAK"),
                                          ("block_tidak", m["error_from_changed_block"] == "TIDAK"),
                                          ("insufficient_evidence", "INSUFFICIENT_EVIDENCE" in (fo, fm))) if hit]
        if reasons:
            why[m["answer_id"]] = reasons
        else:
            pv.append(m["answer_id"])
            pairs.append([o["answer_id"], m["answer_id"]])
    return {"pv": pv, "pairs": pairs, "n_pv": len(pv), "n_clusters": len({by[a]["case_id"] for a in pv}), "n_mutations": len(pv) + len(why),
            "exclusion_reasons": why, "excluded_by_reason": dict(Counter(x for rs in why.values() for x in rs)),
            "n_excluded_insufficient_evidence": sum("insufficient_evidence" in rs for rs in why.values())}


def import_reconciliation(filled_csv, blank_csv, raw_jsonl, reconcilers: str, statement: str, out_jsonl, now: datetime | None = None) -> dict:
    """Memindahkan putusan akhir (a) dan isian (b) dari lembar rekonsiliasi terisi ke JSONL setelah memastikan lembar kosong berasal dari putusan mentah ini dan
    lembar terisi tidak diubah di luar empat sel isian. Keluaran: SEMUA butir putusan mentah (bukan hanya baris lembar), tiap rekaman = putusan mentah
    ditambah putusan akhir; field mentah yang bernama sama dengan field rekonsiliasi (statement, sheet_sha256, blank_sha256) disimpan sebagai
    rater_statement, rater_sheet_sha256, rater_blank_sha256. Semua masalah dilaporkan sekaligus; tidak ada yang ditulis bila ada masalah."""
    labeling._guard_new(out_jsonl)
    raw = labeling._jsonl(raw_jsonl)
    problems, rnames = _raw_problems(raw), (reconcilers or "").strip()
    raw_ok = not problems
    if not rnames:
        problems.append("perekonsiliasi (reconcilers) kosong")
    if not (statement or "").strip():
        problems.append("pernyataan (statement) kosong")

    def grid(p, name):
        g = mutation_check._grid(p)
        if not g:
            problems.append(f"{name} tidak memuat baris")
        return (g[0], g[1:]) if g else ([], [])

    head_b, blank = grid(blank_csv, "lembar rekonsiliasi kosong")
    head_f, fill = grid(filled_csv, "lembar rekonsiliasi terisi")
    blank_bad = _blank_problems(head_b, blank, raw) if raw_ok and blank else ["lembar rekonsiliasi kosong tidak dapat diperiksa terhadap putusan mentah"]
    problems += blank_bad
    if head_f != head_b:
        hint = " (tampaknya pemisah titik koma; simpan ulang dengan pemisah koma)" if len(head_f) == 1 and ";" in head_f[0] else ""
        problems.append(f"header lembar terisi {head_f} != header lembar kosong{hint}")
    ids_b, ids_f = [r[0] for r in blank], [r[0] for r in fill]
    if len(fill) != len(blank):
        problems.append(f"jumlah baris {len(fill)} != {len(blank)} pada lembar kosong")
    elif ids_f != ids_b:
        problems.append(f"item_id atau urutan baris berbeda dari lembar kosong: {[(x, y) for x, y in zip(ids_f, ids_b) if x != y][:5]}")
    cells = {}
    if not blank_bad and head_f == head_b and ids_f == ids_b:  # sejajar dan lembar kosong sah: baru boleh dibandingkan sel demi sel
        for b, f in zip(blank, fill):
            iid = b[0]
            if len(f) != len(RECON_COLUMNS):
                problems.append(f"{iid}: jumlah sel {len(f)} != {len(RECON_COLUMNS)}")
                continue
            cb, cf = dict(zip(RECON_COLUMNS, b)), dict(zip(RECON_COLUMNS, f))
            problems += [f"{iid}.{c}: sel bukan isian diubah" for c in RECON_COLUMNS if c not in RECON_FILL and _nl(cf[c]) != _nl(cb[c])]
            put, why, kes, note = (cf[c].strip() for c in RECON_FILL)
            if cb["perlu_a"] == "YA":
                if put not in LABELS:
                    problems.append(f"{iid}.putusan_akhir: harus salah satu dari {list(LABELS)}, ditemukan {cf['putusan_akhir']!r}")
                if not why:
                    problems.append(f"{iid}.alasan_akhir: alasan wajib untuk butir (a)")
            elif put or why:
                problems.append(f"{iid}: putusan_akhir dan alasan_akhir harus kosong (bukan butir (a))")
            if cb["perlu_b"] == "YA":
                if kes not in YT:
                    problems.append(f"{iid}.kesalahan_dari_blok: harus YA atau TIDAK, ditemukan {cf['kesalahan_dari_blok']!r}")
                elif kes == "TIDAK" and not note:
                    problems.append(f"{iid}.catatan_b: catatan wajib bila kesalahan_dari_blok TIDAK")
            elif kes or note:
                problems.append(f"{iid}: kesalahan_dari_blok dan catatan_b harus kosong (bukan butir (b))")
            cells[iid] = (put, why, kes, note)
    _refuse("impor rekonsiliasi", problems)

    stamp, fsha, bsha, rsha = labeling._now(now), labeling._sha256_file(filled_csv), labeling._sha256_file(blank_csv), labeling._sha256_file(raw_jsonl)
    need_a, recs = {w["item_id"]: w["perlu_a"] == "YA" for w in _recon_rows(raw)}, []
    for r in raw:
        a, mut = need_a.get(r["item_id"], False), r["jenis"] == "mutasi"
        put, why, kes, note = cells.get(r["item_id"], ("", "", "", ""))
        recs.append({**r, "rater_statement": r["statement"], "rater_sheet_sha256": r["sheet_sha256"], "rater_blank_sha256": r["blank_sha256"],
                     "final_label": put if a else r["rater_label"], "final_reason": why if a else r["rater_reason"], "reconciled_a": a,
                     "error_from_changed_block": kes if mut else None, "note_b": note if mut else None,
                     "reconcilers": rnames, "statement": statement, "reconciled_at": stamp, "sheet_sha256": fsha, "blank_sha256": bsha, "raw_sha256": rsha})
    pv, by_jenis = pv_pairs(recs), {}  # dihitung sebelum menulis: galat di sini tidak meninggalkan berkas
    for jenis in ("asli", "mutasi"):
        rs = [r for r in recs if r["jenis"] == jenis]
        to_rater, to_initial = ([r["item_id"] for r in rs if r["final_label"] != r[k]] for k in ("rater_label", "initial_label"))
        by_jenis[jenis] = {"n": len(rs), "final_labels": dict(Counter(r["final_label"] for r in rs)), "n_differ_from_rater": len(to_rater), "differ_from_rater": to_rater,
                           "n_differ_from_initial": len(to_initial), "differ_from_initial": to_initial}
    labeling._write_jsonl(recs, out_jsonl)
    return {"n": len(recs), "rows": len(cells), "reconcilers": rnames, "by_jenis": by_jenis,
            "block_check": dict(Counter(r["error_from_changed_block"] for r in recs if r["jenis"] == "mutasi")), "pv": pv,
            "sheet_sha256": fsha, "blank_sha256": bsha, "raw_sha256": rsha, "reconciled_at": stamp}


# ------------------------------------------------------------------ laporan

LABELS = ("LAYAK", "TIDAK_LAYAK", "INSUFFICIENT_EVIDENCE")


def _xtab(pairs: list[tuple[str, str]], cols: tuple) -> dict:
    """Tabel silang {nilai V: {kolom: n}}; agreement = pasangan yang bernilai sama (hanya bermakna bila kolom sama bentuk dengan V)."""
    rows = sorted({a for a, _ in pairs})
    return {r: {c: sum(1 for a, b in pairs if a == r and b == c) for c in cols} for r in rows}


def report(reconciled: list[dict], recheck: list[dict]) -> dict:
    """Ringkasan deskriptif pemeriksaan independen dari data saja (tidak ada angka tertanam). Bukan validasi salah satu pihak."""
    by_re = {r["answer_id"]: r for r in recheck}
    orig = [r for r in reconciled if r["jenis"] == "asli"]
    mut = [r for r in reconciled if r["jenis"] == "mutasi"]
    pv = pv_pairs(reconciled)
    fam = {r["answer_id"]: r.get("family") for r in mut}

    def agree(rs):
        return {"n": sum(r["rater_label"] == r["initial_label"] for r in rs), "N": len(rs)}

    def dis(rs):
        return [{"item_id": r["item_id"], "answer_id": r["answer_id"], "initial": r["initial_label"], "rater": r["rater_label"],
                 "final": r["final_label"], "final_reason": (r.get("final_reason") or "")[:160]}
                for r in rs if r["rater_label"] != r["initial_label"]]

    def v(r, k):
        x = by_re.get(r["answer_id"], {}).get(k)
        return x if x else "(kosong)"

    v1 = [(v(r, "V1"), r["final_label"]) for r in orig]
    v3 = [(v(r, "V3"), r["final_label"]) for r in mut]
    v3b = [(v(r, "V3"), r["error_from_changed_block"]) for r in mut]
    return {
        "agreement_raw": {"asli": agree(orig), "mutasi": agree(mut)},
        "disagreements": {"asli": dis(orig), "mutasi": dis(mut)},
        "final": {"asli": dict(Counter(r["final_label"] for r in orig)), "mutasi": dict(Counter(r["final_label"] for r in mut))},
        "block": dict(Counter(r["error_from_changed_block"] for r in mut)),
        "block_tidak": [{"item_id": r["item_id"], "answer_id": r["answer_id"], "note_b": r.get("note_b", "")}
                        for r in mut if r["error_from_changed_block"] == "TIDAK"],
        "pv": {"n_pv": pv["n_pv"], "n_clusters": pv["n_clusters"], "n_mutations": pv["n_mutations"],
               "per_family": dict(Counter(fam[a] for a in pv["pv"])), "exclusion_reasons": pv["exclusion_reasons"],
               "excluded_by_reason": pv["excluded_by_reason"], "pv": sorted(pv["pv"])},
        "xtab": {"V1_x_final_asli": _xtab(v1, LABELS), "V3_x_final_mutasi": _xtab(v3, LABELS), "V3_x_blok_mutasi": _xtab(v3b, YT),
                 # pemetaan: V1 YA = LAYAK; V3 YA = klaim berubah salah = TIDAK_LAYAK (kriteria validasi mutasi)
                 "agree_V1": {"n": sum((a == "YA") == (b == "LAYAK") for a, b in v1), "N": len(v1)},
                 "agree_V3": {"n": sum((a == "YA") == (b == "TIDAK_LAYAK") for a, b in v3), "N": len(v3)},
                 "agree_V3_blok": {"n": sum(a == b for a, b in v3b), "N": len(v3b)}},
    }


def _tab(x: dict, cols) -> list[str]:
    out = ["| V \\ akhir | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    out += [f"| {r} | " + " | ".join(str(x[r][c]) for c in cols) + " |" for r in x]
    return out


def report_md(res: dict, prefix: str) -> str:
    a, d, f, pv, x = res["agreement_raw"], res["disagreements"], res["final"], res["pv"], res["xtab"]
    L = [prefix, "", "# Pemeriksaan independen: ringkasan deskriptif", "",
         "Status: PASCA_UJI_DESKRIPTIF. Ringkasan ini tidak mengubah label, pembagian data, maupun hasil uji (Tabel 11, H1-H4 tetap).", "",
         "## 1. Kesepakatan mentah penilai independen dengan label awal", "",
         f"- Jawaban asli: {a['asli']['n']}/{a['asli']['N']}", f"- Mutasi: {a['mutasi']['n']}/{a['mutasi']['N']}", "",
         "Butir yang berbeda (item, jawaban, label awal, penilai, akhir, alasan akhir):", ""]
    for k in ("asli", "mutasi"):
        L += [f"- [{k}] {r['item_id']} {r['answer_id']}: awal {r['initial']}, penilai {r['rater']}, akhir {r['final']}; {r['final_reason']}" for r in d[k]]
    L += ["", "## 2. Komposisi label akhir", "", f"- Asli: {f['asli']}", f"- Mutasi: {f['mutasi']}",
          f"- error_from_changed_block (mutasi): {res['block']}", "", "Butir dengan blok TIDAK:", ""]
    L += [f"- {r['item_id']} {r['answer_id']}: {r['note_b']}" for r in res["block_tidak"]]
    L += ["", "## 3. Pasangan valid (PV)", "", f"- n_PV = {pv['n_pv']} dari {pv['n_mutations']} mutasi; klaster = {pv['n_clusters']}",
          f"- Per famili: {pv['per_family']}", f"- Alasan keluar (hitungan): {pv['excluded_by_reason']}", "", "Alasan keluar per mutasi:", ""]
    L += [f"- {k}: {', '.join(v)}" for k, v in sorted(pv["exclusion_reasons"].items())]
    L += ["", "## 4. Perbandingan dengan pemeriksaan penulis (V1-V5)", "",
          "Ini perbandingan dua pemeriksaan, bukan validasi salah satunya.", "",
          f"V1 x label akhir, jawaban asli (V1 YA dipetakan ke LAYAK; sejalan {x['agree_V1']['n']}/{x['agree_V1']['N']}):", ""]
    L += _tab(x["V1_x_final_asli"], LABELS)
    L += ["", f"V3 x label akhir, mutasi (V3 YA dipetakan ke TIDAK_LAYAK; sejalan {x['agree_V3']['n']}/{x['agree_V3']['N']}):", ""] + _tab(x["V3_x_final_mutasi"], LABELS)
    L += ["", "V3 x error_from_changed_block, mutasi:", ""] + _tab(x["V3_x_blok_mutasi"], YT)
    L += ["", f"V3 dan blok bernilai sama: {x['agree_V3_blok']['n']}/{x['agree_V3_blok']['N']}.", "", "## 5. Tumpang tindih PV dengan S1 dan S2", ""]
    o = res.get("overlap", {})
    L += [f"- |PV dan S1| = {o.get('PV_S1')}, |PV dan S2| = {o.get('PV_S2')}", f"- PV tanpa S1: {o.get('PV_minus_S1')}", f"- S1 tanpa PV: {o.get('S1_minus_PV')}", ""]
    return "\n".join(L)


def write_report(records_jsonl, recheck_jsonl, sets_json, prefix, out_md, out_sets) -> dict:
    labeling._guard_new(out_md)
    labeling._guard_new(out_sets)
    sets = _json(sets_json)
    res = report(labeling._jsonl(records_jsonl), labeling._jsonl(recheck_jsonl))
    pv = set(res["pv"]["pv"])
    s1, s2 = set(sets["S1"]), set(sets["S2"])
    res["overlap"] = {"PV_S1": len(pv & s1), "PV_S2": len(pv & s2), "PV_minus_S1": sorted(pv - s1), "S1_minus_PV": sorted(s1 - pv)}
    Path(out_md).write_text(report_md(res, prefix), encoding="utf-8")
    Path(out_sets).write_text(json.dumps({"S1": sets["S1"], "S2": sets["S2"], "PV": sorted(pv)}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"out_md": str(out_md), "out_sets": str(out_sets), "n_pv": len(pv), "overlap": {k: res["overlap"][k] for k in ("PV_S1", "PV_S2")}}


# ------------------------------------------------------------------ CLI

def _add(p, *names: str) -> None:
    for n in names:
        p.add_argument(f"--{n}", required=True)


def _parse_exclude(specs: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for s in specs:
        aid, sep, why = s.partition("=")
        aid = aid.strip()
        if not sep or not aid:
            raise ValueError(f"--exclude harus berbentuk ANSWER_ID=alasan, ditemukan {s!r}")
        if aid in out:
            raise ValueError(f"--exclude ganda untuk {aid}")
        out[aid] = why
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Pemeriksaan independen 53 butir test Track M. Semua jalur eksplisit; tidak ada tulisan bawaan.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export", help="lembar CSV kosong + berkas butir (KUNCI)")
    _add(e, "mutants", "labels-all", "splits", "cases", "protocol", "criteria", "out-csv", "out-items")
    e.add_argument("--split", default="test")
    t = sub.add_parser("training", help="halaman latihan HTML + berkas latihan (KUNCI)")
    _add(t, "mutants", "labels-all", "splits", "manifest", "cases", "protocol", "criteria", "pdf-dir", "out-json", "out-html")
    t.add_argument("--exclude", action="append", default=[], metavar="ANSWER_ID=alasan", help="kecualikan satu calon dengan alasan tertulis (boleh berulang)")
    t.add_argument("--dpi", type=int, default=100)
    g = sub.add_parser("page", help="halaman pemeriksaan HTML offline")
    _add(g, "sheet", "items", "cases", "pdf-dir", "out")
    g.add_argument("--dpi", type=int, default=100)
    i = sub.add_parser("import", help="impor lembar terisi ke JSONL")
    _add(i, "filled", "blank", "items", "labels-all", "rater", "statement", "out")
    i.add_argument("--ai-assistance", required=True, choices=["none", "disclosed"])
    rx = sub.add_parser("reconcile-export", help="lembar rekonsiliasi CSV kosong dari putusan mentah")
    _add(rx, "raw", "items", "blank", "out")
    rp = sub.add_parser("reconcile-page", help="halaman rekonsiliasi HTML offline")
    _add(rp, "sheet", "raw", "items", "cases", "protocol", "pdf-dir", "out")
    rp.add_argument("--dpi", type=int, default=100)
    ri = sub.add_parser("reconcile-import", help="impor lembar rekonsiliasi terisi ke JSONL")
    _add(ri, "filled", "blank", "raw", "reconcilers", "statement", "out")
    pp = sub.add_parser("pv", help="pasangan valid dari JSONL hasil rekonsiliasi (cetak JSON)")
    _add(pp, "records")
    rr = sub.add_parser("report", help="ringkasan deskriptif pemeriksaan independen (md + himpunan analisis)")
    _add(rr, "records", "recheck", "sets", "prefix", "out-md", "out-sets")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "export":
            info = export_sheet(a.mutants, a.labels_all, a.splits, a.cases, a.protocol, a.criteria, a.out_csv, a.out_items, a.split)
        elif a.cmd == "training":
            info = export_training(a.mutants, a.labels_all, a.splits, a.manifest, a.cases, a.protocol, a.criteria, a.pdf_dir, a.out_json, a.out_html,
                                   _parse_exclude(a.exclude), a.dpi)
        elif a.cmd == "page":
            info = build_page(a.sheet, a.items, a.cases, a.pdf_dir, a.out, a.dpi)
        elif a.cmd == "reconcile-export":
            info = export_reconciliation(a.raw, a.items, a.blank, a.out)
        elif a.cmd == "reconcile-page":
            info = build_reconciliation_page(a.sheet, a.raw, a.items, a.cases, a.protocol, a.pdf_dir, a.out, a.dpi)
        elif a.cmd == "reconcile-import":
            info = import_reconciliation(a.filled, a.blank, a.raw, a.reconcilers, a.statement, a.out)
        elif a.cmd == "report":
            info = write_report(a.records, a.recheck, a.sets, a.prefix, a.out_md, a.out_sets)
        elif a.cmd == "pv":
            info = pv_pairs(labeling._jsonl(a.records))
        else:
            info = import_sheet(a.filled, a.blank, a.items, a.labels_all, a.rater, a.ai_assistance, a.statement, a.out)
    except (ValueError, FileExistsError) as exc:
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(info, ensure_ascii=False, indent=2))
    if a.cmd == "page":
        print(relabel_page.NOTE)
    elif a.cmd == "reconcile-page":
        print(mutation_check.NOTE)
    elif a.cmd == "training":
        print(TRAIN_NOTE)
    return 0


if __name__ == "__main__":
    sys.exit(main())
