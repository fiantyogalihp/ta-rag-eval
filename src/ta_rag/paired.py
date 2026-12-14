"""Analisis berpasangan PASCA-UJI (deskriptif) atas mutasi Track M: apakah tiap metode memisahkan jawaban benar dari kembarannya yang satu faktanya
salah, dan mengapa CAR rendah. Definisi dibekukan di docs/kriteria_validasi_mutasi_20261127.md ("Analisis yang memakai himpunan ini").
Tidak dipakai memilih parameter dan tidak mengubah label, split, atau hasil test; ambang ACCEPT dibaca dari selection.json, tidak ditanam di sini.

    python -m ta_rag.paired --per-case data/results/I/per_case.csv --mutants data/labels/mutants.jsonl --splits data/results/I/splits.json \
        --selection data/results/I/selection.json [--sets-json himpunan.json] --prefix "Di bawah pelabelan validator tunggal (...): " --out-dir DIR

Keluaran di DIR: paired.md, paired.json, paired_{skor,rute,flag,car,car_baris}.csv. Semua jalur eksplisit; tidak ada jalur bawaan.
`--sets-json` = {"S1": [answer_id mutasi, ...], "S2": [...]}, himpunan bagian S0 (mutasi split test).
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
from pathlib import Path

from . import metrics as M
from .report import FEW_CLUSTERS, MIN_CLUSTERS_WARN, _md_table, _write_csv

STATUS = "PASCA_UJI_DESKRIPTIF"
BOOT = {"n_boot": 2000, "seed": 20261104, "level": 0.95}  # dibekukan di dokumen kriteria; dikirim eksplisit agar bawaan metrics tak menggeser
ROUTES = ("ACCEPT", "REVIEW", "REJECT")
KATEGORI = {(True, False): "terbedakan", (True, True): "lolos_berdua", (False, False): "tertahan_berdua", (False, True): "terbalik"}  # (asli ACCEPT?, mutasi ACCEPT?)
FLAG_KAT = ("hanya_mutasi", "keduanya", "hanya_asli", "tidak_ada")
BUCKETS = ("ACCEPT", "ditahan_aturan_saja", "ditahan_ambang_saja", "ditahan_keduanya", "lainnya")
SCORE_KEYS = ("L", "S", "bert_f1", "H_C", "H_D")
ROUTE_CONFIGS = ("A", "B", "C", "D", "E", "F", "D*")
FLAG_CONFIGS = ("D", "E", "D*")
CAR_CONFIGS = ("C", "D", "E", "D*")
SEMUA = "semua"  # kelompok 'seluruh family' pada route_pairs dan flag_pairs
SUPLEMEN = "semua_64"  # nama blok skor atas seluruh pasangan (validation + test)


def _split(v) -> list[str]:
    """Kolom `;`-terpisah pada per_case.csv ('' = kosong)."""
    return [x for x in (v or "").split(";") if x]


def load_pairs(per_case_rows: list[dict], mutants: list[dict], split: str | None = None) -> list[dict]:
    """Gandengkan tiap mutasi dengan jawaban aslinya (`mutated_from_answer_id`) -> [{case_id, family, asli, mutasi}] (kedua baris utuh).
    split=None: semua; selain itu hanya mutasi pada split itu. Baris mutasi/asal yang tak ada dan pasangan lintas split (aturan 6: satu
    pertanyaan satu split) adalah galat, bukan dilewati diam-diam."""
    by_id = {r["answer_id"]: r for r in per_case_rows}
    out = []
    for m in mutants:
        mut, src = by_id.get(m["answer_id"]), by_id.get(m["mutated_from_answer_id"])
        if mut is None or src is None:
            raise ValueError(f"mutasi {m['answer_id']}: baris mutasi atau jawaban asal {m['mutated_from_answer_id']} tidak ada di per_case")
        if mut["split"] != src["split"]:
            raise ValueError(f"mutasi {m['answer_id']} ({mut['split']}) dan jawaban asalnya {src['answer_id']} ({src['split']}) berbeda split")
        if split is None or mut["split"] == split:
            out.append({"case_id": mut["case_id"], "family": m["mutation_family"], "asli": src, "mutasi": mut})
    return out


def _share(items: list[tuple[str, float]]) -> dict:
    """Rerata nilai per pasangan + CI bootstrap klaster (klaster = pertanyaan). Tanpa pasangan -> tak terdefinisi (bukan 0); < 2 klaster -> titik tanpa CI."""
    n, cl = len(items), len({c for c, _ in items})
    if n == 0:
        return {"defined": False, "point": None, "lo": None, "hi": None, "n": 0, "n_clusters": 0}
    if cl < 2:
        return {"defined": True, "point": sum(v for _, v in items) / n, "lo": None, "hi": None, "n": n, "n_clusters": cl}
    return {"defined": True, **M.cluster_bootstrap_ci(items, **BOOT)}


def score_pairs(pairs: list[dict], keys=SCORE_KEYS) -> dict:
    """Per skor: Δ = mutasi - asli; jumlah Δ<0, seri (Δ persis 0 pada float terurai, tanpa toleransi), Δ>0; median dan rerata Δ; proporsi pasangan terurut
    benar (Δ<0 bernilai 1, seri 1/2, lainnya 0) dengan CI bootstrap klaster 95%."""
    out = {}
    for k in keys:
        d = [(p["case_id"], float(p["mutasi"][k]) - float(p["asli"][k])) for p in pairs]
        xs = [x for _, x in d]
        out[k] = {"n": len(xs), "n_lower": sum(x < 0 for x in xs), "n_tie": sum(x == 0 for x in xs), "n_higher": sum(x > 0 for x in xs),
                  "median_delta": statistics.median(xs) if xs else None, "mean_delta": statistics.mean(xs) if xs else None,
                  "share_ordered": _share([(c, 1.0 if x < 0 else 0.5 if x == 0 else 0.0) for c, x in d])}
    return out


def _groups(pairs: list[dict]):
    """(SEMUA, semua pasangan), lalu tiap family terurut."""
    yield SEMUA, pairs
    for fam in sorted({p["family"] for p in pairs}):
        yield fam, [p for p in pairs if p["family"] == fam]


def _route(row: dict, cfg: str) -> str:
    r = row[f"route_{cfg}"]
    if r not in ROUTES:
        raise ValueError(f"rute tak dikenal {r!r} pada {row['answer_id']} (route_{cfg})")
    return r


def route_pairs(pairs: list[dict], configs=ROUTE_CONFIGS) -> dict:
    """Per konfigurasi dan kelompok (SEMUA + tiap family): matriks 3x3 [rute asli][rute mutasi] dan empat kategori (KATEGORI): terbedakan = asli ACCEPT,
    mutasi bukan; lolos_berdua = keduanya ACCEPT; tertahan_berdua = keduanya bukan ACCEPT; terbalik = asli bukan ACCEPT, mutasi ACCEPT."""
    out = {}
    for cfg in configs:
        out[cfg] = {}
        for g, ps in _groups(pairs):
            mx, kat = {o: dict.fromkeys(ROUTES, 0) for o in ROUTES}, dict.fromkeys(KATEGORI.values(), 0)
            for p in ps:
                o, m = _route(p["asli"], cfg), _route(p["mutasi"], cfg)
                mx[o][m] += 1
                kat[KATEGORI[o == "ACCEPT", m == "ACCEPT"]] += 1
            out[cfg][g] = {"n": len(ps), "matriks": mx, "kategori": kat}
    return out


def _flag_counts(ps: list[dict], cfg: str, flag: str | None) -> dict:
    """flag=None: flag jenis apa pun (kolom `flags_<cfg>` tak kosong); selain itu satu jenis flag."""
    has = lambda r: bool(_split(r[f"flags_{cfg}"])) if flag is None else flag in _split(r[f"flags_{cfg}"])
    c = dict.fromkeys(FLAG_KAT, 0)
    for p in ps:
        a, m = has(p["asli"]), has(p["mutasi"])
        c["keduanya" if a and m else "hanya_mutasi" if m else "hanya_asli" if a else "tidak_ada"] += 1
    return c


def flag_pairs(pairs: list[dict], configs=FLAG_CONFIGS) -> dict:
    """Per konfigurasi, kelompok (SEMUA + tiap family), dan jenis flag ('APA_PUN' + tiap jenis yang muncul pada pasangan): jumlah pasangan dengan flag
    hanya pada mutasi, pada keduanya, hanya pada jawaban asli, atau pada tidak satu pun."""
    out = {}
    for cfg in configs:
        types = sorted({f for p in pairs for r in (p["asli"], p["mutasi"]) for f in _split(r[f"flags_{cfg}"])})
        out[cfg] = {g: {"APA_PUN": _flag_counts(ps, cfg, None), **{t: _flag_counts(ps, cfg, t) for t in types}} for g, ps in _groups(pairs)}
    return out


def _bucket(route: str, H: float, flags: list[str], thr: float) -> str:
    if route == "ACCEPT":
        return "lainnya" if flags else "ACCEPT"  # ACCEPT berflag tak seharusnya ada: ditampilkan, tidak disembunyikan
    if flags:
        return "ditahan_aturan_saja" if H >= thr else "ditahan_keduanya"
    return "ditahan_ambang_saja" if H < thr else "lainnya"  # ditahan tanpa flag padahal H >= ambang: mis. H pada per_case.csv dibulatkan 6 desimal


def car_decomposition(rows: list[dict], thresholds: dict, configs=CAR_CONFIGS) -> dict:
    """Setiap baris masuk tepat satu kelompok (BUCKETS) per konfigurasi; `thresholds` = {konfigurasi: ambang ACCEPT} (dari `thresholds_from`).
    ACCEPT = rute ACCEPT tanpa flag; ditahan_aturan_saja = bukan ACCEPT, H >= ambang, ada flag; ditahan_ambang_saja = bukan ACCEPT, tanpa flag, H < ambang;
    ditahan_keduanya = bukan ACCEPT, ada flag, H < ambang; lainnya = sisanya (dilaporkan). `baris` memuat per jawaban `unsupported_numbers` (angka
    yang memicu hard-fail D) dan kelompoknya, agar polanya bisa dibaca kemudian."""
    counts, baris = {c: dict.fromkeys(BUCKETS, 0) for c in configs}, []
    for r in rows:
        rec = {"answer_id": r["answer_id"], "case_id": r["case_id"], "unsupported_numbers": ";".join(_split(r["unsupported_numbers"]))}
        for c in configs:
            rec[f"bucket_{c}"] = b = _bucket(_route(r, c), float(r[f"H_{c}"]), _split(r[f"flags_{c}"]), thresholds[c])
            counts[c][b] += 1
        baris.append(rec)
    return {"n": len(rows), "ambang": {c: thresholds[c] for c in configs}, "konfigurasi": counts, "baris": baris}


def thresholds_from(selection: dict, configs=CAR_CONFIGS) -> dict:
    """Ambang ACCEPT beku per konfigurasi: selection.json -> configs[X].params.accept."""
    return {c: selection["configs"][c]["params"]["accept"] for c in configs}


def analyze(per_case_rows: list[dict], mutants: list[dict], splits: dict, selection: dict, sets: dict | None = None) -> dict:
    """S0 = mutasi pada split test; `sets` = {nama: [answer_id mutasi]} (S1, S2: himpunan bagian S0). Tiap himpunan: skor, rute, flag, dan CAR atas jawaban
    aslinya (unik). Sekali untuk seluruh himpunan: CAR atas jawaban LAYAK Track R berjawab di test, dan skor atas semua pasangan (suplemen)."""
    beda = [r["answer_id"] for r in per_case_rows if splits.get(r["answer_id"]) != r["split"]]
    if beda:
        raise ValueError(f"split di per_case.csv berbeda dari splits.json (atau tak tercatat): {beda[:5]}")
    thr = thresholds_from(selection)
    s0 = load_pairs(per_case_rows, mutants, split="test")
    groups = {"S0": s0}
    for name, ids in (sets or {}).items():
        if name == "S0":
            raise ValueError("nama S0 dicadangkan untuk himpunan pra-registrasi")
        ids = set(ids)
        luar = ids - {p["mutasi"]["answer_id"] for p in s0}
        if luar:
            raise ValueError(f"himpunan {name}: mutasi di luar S0 (split test): {sorted(luar)}")
        groups[name] = [p for p in s0 if p["mutasi"]["answer_id"] in ids]
    layak_r = [r for r in per_case_rows if r["track"] == "R" and r["split"] == "test" and r["label"] == "LAYAK" and r["kind"] == "answerable"]
    out = {"status": STATUS, "ambang": thr, "himpunan": {}, "car_R": car_decomposition(layak_r, thr), "skor_semua_pasangan": score_pairs(load_pairs(per_case_rows, mutants))}
    for name, ps in groups.items():
        asli = list({p["asli"]["answer_id"]: p["asli"] for p in ps}.values())
        out["himpunan"][name] = {"n_mutasi": len(ps), "n_asli": len(asli), "n_klaster": len({p["case_id"] for p in ps}), "skor": score_pairs(ps),
                                 "rute": route_pairs(ps), "flag": flag_pairs(ps), "car_asli": car_decomposition(asli, thr)}
    return out


def _catatan(sh: dict) -> str:
    if not sh["defined"]:
        return "tidak terdefinisi (n=0)"
    if sh["lo"] is None:
        return "CI tidak dihitung (klaster < 2)"
    return "; ".join([FEW_CLUSTERS] * (sh["n_clusters"] < MIN_CLUSTERS_WARN) + ["CI berlebar nol (semua klaster searah): bukan ukuran ketidakpastian"] * (sh["lo"] == sh["hi"]))


def _skor_rows(name: str, skor: dict) -> list[dict]:
    rows = []
    for k, s in skor.items():
        sh = s["share_ordered"]
        rows.append({"himpunan": name, "skor": k, "n": s["n"], "delta_lebih_rendah": s["n_lower"], "seri": s["n_tie"], "delta_lebih_tinggi": s["n_higher"],
                     "median_delta": s["median_delta"], "rerata_delta": s["mean_delta"], "proporsi_terurut_benar": sh["point"], "ci95_bawah": sh["lo"],
                     "ci95_atas": sh["hi"], "n_klaster": sh["n_clusters"], "catatan": _catatan(sh)})
    return rows


def _car_rows(t: dict, subjek: str, c: dict) -> None:
    t["car"] += [{"subjek": subjek, "konfigurasi": cfg, "ambang": c["ambang"][cfg], "n": c["n"], **b} for cfg, b in c["konfigurasi"].items()]
    t["car_baris"] += [{"subjek": subjek, **r} for r in c["baris"]]


def tables(res: dict) -> dict[str, list[dict]]:
    """Baris tabel datar (angka mentah) untuk CSV dan markdown: skor, rute, flag, car, car_baris."""
    t = {"skor": [], "rute": [], "flag": [], "car": [], "car_baris": []}
    _car_rows(t, "R_LAYAK_test", res["car_R"])
    for name, h in res["himpunan"].items():
        t["skor"] += _skor_rows(name, h["skor"])
        for cfg, grp in h["rute"].items():
            t["rute"] += [{"himpunan": name, "konfigurasi": cfg, "family": g, "n": b["n"], **b["kategori"], **{f"asli_{o}_mutasi_{m}": b["matriks"][o][m] for o in ROUTES for m in ROUTES}}
                          for g, b in grp.items()]
        for cfg, grp in h["flag"].items():
            t["flag"] += [{"himpunan": name, "konfigurasi": cfg, "family": g, "flag": f, **c} for g, fl in grp.items() for f, c in fl.items()]
        _car_rows(t, f"asli_{name}", h["car_asli"])
    t["skor"] += _skor_rows(SUPLEMEN, res["skor_semua_pasangan"])
    return t


def write_tables(res: dict, out_dir) -> None:
    """Satu CSV per tabel (`paired_<nama>.csv`; angka mentah, titik desimal). Tabel kosong dilewati karena `_write_csv` butuh baris."""
    for name, rows in tables(res).items():
        if rows:
            _write_csv(rows, Path(out_dir) / f"paired_{name}.csv")


def _fmt(rows: list[dict]) -> list[dict]:
    f = lambda v: "-" if v is None else f"{v:.4f}".replace(".", ",") if isinstance(v, float) else v  # markdown: koma desimal
    return [{k: f(v) for k, v in r.items()} for r in rows]


def _tbl(rows: list[dict]) -> str:
    return _md_table(_fmt(rows)) if rows else "(tidak ada baris)\n"


def report_md(res: dict, prefix: str) -> str:
    """Markdown; setiap bagian hasil diawali `prefix` (awalan klaim wajib, mis. "Di bawah pelabelan validator tunggal (intra-rater agreement X%, n=...): ")."""
    t = tables(res)
    sec = lambda title, lead, *tabs: f"## {title}\n\n{prefix.rstrip()} {lead}\n\n" + "\n".join(tabs)
    amb = ", ".join(f"{c} {str(x).replace('.', ',')}" for c, x in res["ambang"].items()).replace("D*", "D\\*")
    himp = [{"himpunan": n, "n_mutasi": h["n_mutasi"], "n_asli": h["n_asli"], "n_klaster": h["n_klaster"]} for n, h in res["himpunan"].items()]
    cat = [{k: v for k, v in r.items() if not k.startswith("asli_")} for r in t["rute"]]
    mat = [{"himpunan": n, "konfigurasi": cfg, "rute_asli": o, **{f"mutasi_{m}": g[SEMUA]["matriks"][o][m] for m in ROUTES}}
           for n, h in res["himpunan"].items() for cfg, g in h["rute"].items() for o in ROUTES]
    parts = [
        f"# Analisis berpasangan mutasi Track M (pasca-uji, deskriptif; status {res['status']})\n\n"
        "Definisi beku: `docs/kriteria_validasi_mutasi_20261127.md`, bagian \"Analisis yang memakai himpunan ini\". Analisis ini tidak dipakai memilih parameter dan tidak "
        "mengubah label, split, maupun hasil test (Tabel 11 dan H1–H4 tetap). S0 = mutasi Track M pada split test; S1 dan S2 = himpunan bagian S0 menurut validasi ulang. "
        f"Ambang ACCEPT dibaca dari `selection.json`: {amb}. CI = bootstrap persentil 95% atas klaster pertanyaan ({BOOT['n_boot']} resample, seed {BOOT['seed']}).\n\n" + _tbl(himp),
        sec("1. Pembedaan skor berpasangan", "Δ = skor mutasi − skor jawaban asli pada pasangan yang sama; `delta_lebih_rendah` = jumlah Δ < 0, `seri` = Δ persis 0. "
            "`proporsi_terurut_benar` = (jumlah Δ < 0 + ½ × seri) / n.", _tbl([r for r in t["skor"] if r["himpunan"] != SUPLEMEN])),
        sec("2. Rute berpasangan", "setiap pasangan dikategorikan menurut rute jawaban asli dan rute mutasinya pada konfigurasi yang sama: terbedakan = asli ACCEPT, mutasi bukan ACCEPT; "
            "lolos_berdua = keduanya ACCEPT; tertahan_berdua = keduanya bukan ACCEPT; terbalik = asli bukan ACCEPT, mutasi ACCEPT. Matriks per family ada di `paired_rute.csv`.",
            _tbl(cat), "Matriks rute, seluruh family (baris = rute jawaban asli, kolom = rute mutasi):\n\n" + _tbl(mat)),
        sec("3. Flag aturan per pasangan", "kehadiran flag aturan (konfigurasi D, E, dan D\\*) pada jawaban asli dan mutasinya: hanya_mutasi, keduanya, hanya_asli, tidak_ada; "
            "`APA_PUN` = flag jenis apa pun.", _tbl(t["flag"])),
        sec("4. Dekomposisi CAR", "setiap jawaban masuk tepat satu kelompok per konfigurasi. `R_LAYAK_test` = jawaban LAYAK Track R berjawab pada split test; `asli_Sx` = jawaban asli dari mutasi "
            "himpunan Sx. ditahan_aturan_saja = bukan ACCEPT, H ≥ ambang, ada flag; ditahan_ambang_saja = bukan ACCEPT, tanpa flag, H < ambang; ditahan_keduanya = ada flag dan H < ambang; "
            "`lainnya` = sisa yang tidak masuk kelompok mana pun (dilaporkan apa adanya). Rincian per jawaban ada di `paired_car_baris.csv`.", _tbl(t["car"])),
        sec("Lampiran. Skor pada seluruh pasangan (validation dan test)", "pembanding deskriptif atas seluruh pasangan mutasi dan jawaban asli; bukan himpunan analisis.",
            _tbl([r for r in t["skor"] if r["himpunan"] == SUPLEMEN])),
    ]
    return "\n".join(parts)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for o in ("per-case", "mutants", "splits", "selection", "prefix", "out-dir"):
        ap.add_argument(f"--{o}", required=True)
    ap.add_argument("--sets-json")
    a = ap.parse_args(argv)
    js = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    with open(a.per_case, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    mutants = [json.loads(x) for x in Path(a.mutants).read_text(encoding="utf-8").splitlines() if x.strip()]
    res = analyze(rows, mutants, js(a.splits), js(a.selection), js(a.sets_json) if a.sets_json else None)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "paired.md").write_text(report_md(res, a.prefix), encoding="utf-8")
    (out / "paired.json").write_text(json.dumps(res, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_tables(res, out)
    print(json.dumps({"out": str(out), "himpunan": {n: h["n_mutasi"] for n, h in res["himpunan"].items()}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
