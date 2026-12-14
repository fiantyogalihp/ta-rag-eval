"""Tes laporan pemeriksaan independen: data sintetis kecil di tmp_path."""
import json

import pytest

from ta_rag import independent_check as ic


def _rec(item, aid, jenis, init, rater, final, blk=None, fam=None, src=None, case="C1"):
    return {"item_id": item, "answer_id": aid, "case_id": case, "jenis": jenis, "family": fam, "mutated_from_answer_id": src,
            "initial_label": init, "rater_label": rater, "final_label": final, "final_reason": "alasan", "error_from_changed_block": blk,
            "note_b": "cat" if blk == "TIDAK" else "", "rater": "NAMA RAHASIA", "reconcilers": "REKON RAHASIA"}


def _rc(aid, **v):
    return {"answer_id": aid, **{k: v.get(k) for k in ("V1", "V2", "V3", "V4", "V5")}}


@pytest.fixture
def files(tmp_path):
    recs = [_rec("O1", "o1", "asli", "LAYAK", "LAYAK", "LAYAK", case="C1"),
            _rec("O2", "o2", "asli", "LAYAK", "TIDAK_LAYAK", "TIDAK_LAYAK", case="C2"),
            _rec("M1", "m1", "mutasi", "TIDAK_LAYAK", "TIDAK_LAYAK", "TIDAK_LAYAK", "YA", "negation", "o1", "C1"),
            _rec("M2", "m2", "mutasi", "TIDAK_LAYAK", "LAYAK", "LAYAK", "TIDAK", "number", "o1", "C1"),
            _rec("M3", "m3", "mutasi", "TIDAK_LAYAK", "TIDAK_LAYAK", "TIDAK_LAYAK", "YA", "number", "o2", "C2")]
    rc = [_rc("o1", V1="YA"), _rc("o2", V1="YA"), _rc("m1", V2="YA", V3="YA"), _rc("m2", V2="YA", V3="TIDAK"), _rc("m3", V2="YA", V3="YA")]
    d = {}
    for n, rows in (("rec", recs), ("rc", rc)):
        d[n] = tmp_path / f"{n}.jsonl"
        d[n].write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    d["sets"] = tmp_path / "sets.json"
    d["sets"].write_text(json.dumps({"S1": ["m1", "m3"], "S2": ["m1"]}))
    d["md"], d["out"] = tmp_path / "r.md", tmp_path / "s.json"
    return d


def test_report_counts_and_outputs(files):
    ic.write_report(files["rec"], files["rc"], files["sets"], "PREFIX:", files["md"], files["out"])
    md = files["md"].read_text()
    assert md.startswith("PREFIX:") and md.count("PREFIX:") == 1
    assert "Jawaban asli: 1/2" in md and "Mutasi: 2/3" in md
    assert "NAMA RAHASIA" not in md and "REKON RAHASIA" not in md
    assert "V3 dan blok bernilai sama: 3/3" in md
    out = json.loads(files["out"].read_text())
    assert out == {"S1": ["m1", "m3"], "S2": ["m1"], "PV": ["m1"]}


def test_report_structure(files):
    res = ic.report(ic.labeling._jsonl(files["rec"]), ic.labeling._jsonl(files["rc"]))
    assert res["pv"]["n_pv"] == 1 and res["pv"]["n_clusters"] == 1
    assert res["pv"]["per_family"] == {"negation": 1}
    assert res["pv"]["excluded_by_reason"] == {"original_not_layak": 1, "block_tidak": 1, "mutation_not_tidak_layak": 1}
    assert res["block"] == {"YA": 2, "TIDAK": 1}
    assert res["xtab"]["V1_x_final_asli"]["YA"] == {"LAYAK": 1, "TIDAK_LAYAK": 1, "INSUFFICIENT_EVIDENCE": 0}
    assert res["xtab"]["agree_V1"] == {"n": 1, "N": 2}
    assert res["xtab"]["V3_x_blok_mutasi"]["TIDAK"] == {"YA": 0, "TIDAK": 1}
    assert res["disagreements"]["mutasi"][0]["item_id"] == "M2"


def test_overlap(files):
    ic.write_report(files["rec"], files["rc"], files["sets"], "P:", files["md"], files["out"])
    md = files["md"].read_text()
    assert "|PV dan S1| = 1, |PV dan S2| = 1" in md and "S1 tanpa PV: ['m3']" in md


def test_refuse_overwrite(files):
    files["md"].write_text("lama")
    with pytest.raises(FileExistsError):
        ic.write_report(files["rec"], files["rc"], files["sets"], "P:", files["md"], files["out"])
    assert files["md"].read_text() == "lama" and not files["out"].exists()
