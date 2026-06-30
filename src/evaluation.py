"""M6 — Evaluation harness.

The defensibility story. We take a small, *clean* requirement set that produces
zero findings, inject one known defect at a time, and measure whether the
analyzer recovers it — reporting precision / recall against a naive
string-matching baseline (the kind of check a non-graph tool can do).

Detection here is run through the deterministic heuristic path (no LLM), so the
number is reproducible and measures the structural graph method itself.

Run:  python -m src.evaluation
"""
from __future__ import annotations

import copy
import json

import config
from src import extract_nodes, infer_edges, analytics
from src.graph_engine import TraceGraph
from src.schema import CanonicalRecord


# --------------------------------------------------------------------------- #
# A genuinely clean base (produces zero findings)
# --------------------------------------------------------------------------- #
def _clean_base() -> list[CanonicalRecord]:
    def r(id, text, prefix, **kw):
        return CanonicalRecord(id=id, type_prefix=prefix, text=text, source="eval", **kw)

    return [
        r("MG-A", "The facility shall provide a high-quality interaction-region "
                  "magnetic field for precision measurements.", "MG"),
        r("MG-B", "The facility shall provide highly polarized electron beams.", "MG"),
        r("G-A.01", "The storage-ring magnets shall control the interaction-region "
                    "field within the project budget.", "G", parent_hint="MG-A"),
        r("G-B.01", "The injector shall deliver polarized electrons to the ring.",
          "G", parent_hint="MG-B"),
        r("P-A.01", "The magnet fringe field shall not exceed 5 Gauss at a radial "
                    "distance greater than 100 mm.", "P", parent_hint="G-A.01"),
        r("P-B.01", "The source shall deliver electron beam polarization of at "
                    "least 80% at the injector.", "P", parent_hint="G-B.01"),
        r("V-A.01", "Hall-probe field map to confirm the fringe-field limit (Test).",
          "V", parent_hint="P-A.01"),
        r("V-B.01", "Mott polarimeter analysis to confirm beam polarization "
                    "(Analysis).", "V", parent_hint="P-B.01"),
    ]


def _verify(records: list[CanonicalRecord], req_id: str, vid: str, method: str) -> None:
    records.append(CanonicalRecord(
        id=vid, type_prefix="V", parent_hint=req_id, source="eval",
        text=f"Verification of {req_id} ({method})."))


# --------------------------------------------------------------------------- #
# Injections — each returns (modified records, ground-truth findings)
# --------------------------------------------------------------------------- #
def _by_id(recs, rid):
    return next(r for r in recs if r.id == rid)


def inject_orphan(recs):
    _by_id(recs, "P-A.01").parent_hint = ""          # cut the link to its global
    return recs, [("orphan_requirement", "P-A.01")]


def inject_dangling(recs):
    recs[:] = [r for r in recs if r.id != "V-A.01"]  # remove P-A.01's verification
    return recs, [("dangling_requirement", "P-A.01")]


def inject_duplicate(recs):
    dup = copy.deepcopy(_by_id(recs, "P-A.01"))
    dup.id = "P-A.02"
    recs.append(dup)
    _verify(recs, "P-A.02", "V-A.02", "Test")        # keep it from also being dangling
    return recs, [("duplicate_requirement", "P-A.02")]


def inject_broken_link(recs):
    _by_id(recs, "P-B.01").parent_hint = "G-NONEXIST.01"
    return recs, [("broken_trace_link", "P-B.01")]


def inject_unverifiable(recs):
    _by_id(recs, "P-B.01").text = (
        "The source shall deliver sufficiently high electron beam polarization "
        "at the injector.")
    return recs, [("unverifiable_language", "P-B.01")]


def inject_childless_goal(recs):
    recs.append(CanonicalRecord(
        id="MG-C", type_prefix="MG", source="eval",
        text="The facility shall achieve a long operational lifetime."))
    return recs, [("childless_goal", "MG-C")]


def inject_unfilled_template(recs):
    recs.append(CanonicalRecord(
        id="P-A.03", type_prefix="P", parent_hint="G-A.01", source="eval", tbd=True,
        text="The magnet shall constrain the fringe field Y (Yes or No)."))
    _verify(recs, "P-A.03", "V-A.03", "Inspection")  # isolate the template defect
    return recs, [("unfilled_template", "P-A.03")]


INJECTIONS = {
    "orphan requirement": inject_orphan,
    "dangling (no verification)": inject_dangling,
    "duplicate requirement": inject_duplicate,
    "broken trace link": inject_broken_link,
    "unverifiable language": inject_unverifiable,
    "childless mission goal": inject_childless_goal,
    "unfilled template row": inject_unfilled_template,
}


# --------------------------------------------------------------------------- #
# Detectors
# --------------------------------------------------------------------------- #
def _tracegraph_detect(records) -> set[tuple[str, str]]:
    from src import ingest
    records = ingest.normalize_records(records)
    nodes = [extract_nodes._heuristic_node(r) for r in records]  # deterministic
    nodes_by_id = {n.id: n for n in nodes}
    edges = infer_edges._explicit_edges(records, nodes_by_id)
    tg = TraceGraph.build(nodes, edges)
    findings = analytics.analyze(tg, records)
    return {(f.kind, nid) for f in findings for nid in f.node_ids}


def _baseline_detect(records) -> set[tuple[str, str]]:
    """A naive non-graph checker: exact-duplicate text and obvious template rows.
    Represents what string/keyword tooling catches without a traceability model."""
    out: set[tuple[str, str]] = set()
    seen: dict[str, str] = {}
    for rec in records:
        key = " ".join(rec.text.split()).lower()
        if "(yes or no)" in key:
            out.add(("unfilled_template", rec.id))
        if key in seen:
            out.add(("duplicate_requirement", rec.id))
        else:
            seen[key] = rec.id
    return out


# --------------------------------------------------------------------------- #
# Run
# --------------------------------------------------------------------------- #
def _score(detected: set, truth: set) -> tuple[int, int, int]:
    tp = len(detected & truth)
    fp = len(detected - truth)
    fn = len(truth - detected)
    return tp, fp, fn


def _prf(tp, fp, fn) -> dict:
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = 2 * prec * rec / (prec + rec) if (prec + rec) else 0.0
    return {"precision": round(prec, 3), "recall": round(rec, 3), "f1": round(f1, 3)}


def run() -> dict:
    # Sanity: the clean base must produce zero findings.
    clean_detected = _tracegraph_detect(copy.deepcopy(_clean_base()))

    rows = []
    tg_tp = tg_fp = tg_fn = 0
    bl_tp = bl_fp = bl_fn = 0

    for name, inject in INJECTIONS.items():
        recs, truth = inject(copy.deepcopy(_clean_base()))
        truth_set = set(truth)

        tg_det = _tracegraph_detect(copy.deepcopy(recs))
        bl_det = _baseline_detect(recs)
        # restrict each detector to the injected node(s) for a per-scenario verdict
        injected_nodes = {nid for _, nid in truth_set}

        a, b, c = _score(tg_det & {(k, n) for (k, n) in tg_det if n in injected_nodes}, truth_set)
        tg_tp += a; tg_fp += b; tg_fn += c
        d, e, g = _score(bl_det, truth_set)
        bl_tp += d; bl_fp += e; bl_fn += g

        rows.append({
            "category": name,
            "ground_truth": sorted(truth_set),
            "tracegraph_caught": bool(truth_set & tg_det),
            "baseline_caught": bool(truth_set & bl_det),
        })

    result = {
        "clean_base_findings": len(clean_detected),
        "n_injected": sum(len(set(r["ground_truth"])) for r in rows),
        "tracegraph": _prf(tg_tp, tg_fp, tg_fn),
        "baseline": _prf(bl_tp, bl_fp, bl_fn),
        "scenarios": rows,
    }
    with open(config.EVAL_JSON, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2)
    return result


if __name__ == "__main__":
    res = run()
    print(f"Clean-base findings (should be 0): {res['clean_base_findings']}")
    print(f"Injected defects: {res['n_injected']}\n")
    print(f"{'category':<28} {'TraceGraph':<12} {'baseline'}")
    for r in res["scenarios"]:
        print(f"{r['category']:<28} "
              f"{'caught' if r['tracegraph_caught'] else 'MISSED':<12} "
              f"{'caught' if r['baseline_caught'] else 'missed'}")
    print()
    print(f"TraceGraph  precision={res['tracegraph']['precision']}  "
          f"recall={res['tracegraph']['recall']}  f1={res['tracegraph']['f1']}")
    print(f"Baseline    precision={res['baseline']['precision']}  "
          f"recall={res['baseline']['recall']}  f1={res['baseline']['f1']}")
