"""run_final_evaluation.py
==========================
Final evaluation for the ICCA 2026 paper. Produces all numbers and the
markdown tables you'll paste into the paper.

Inputs (all in data/):
  annotations_to_do_v2.csv          (your 221 labels on original 15 repos)
  annotations_for_corater.csv       (Nazrul's 221 labels; rename his file
                                     to this OR keep the _nazrul suffix --
                                     the script auto-detects)
  adjudication_worksheet.csv        (optional; the 44 disagreements with
                                     final_label filled in)
  annotations_expansion.csv         (your 552 labels on the other 15 repos)
  annotations_claude_supplement.csv (optional; Claude triples on original 15)
  _triples_meta.csv                 (extractor mapping for v2 triples)
  _expansion_meta.csv               (extractor mapping for expansion triples)
  _claude_supplement_meta.csv       (optional; supplement extractor mapping)
  llm_triples_linked.jsonl          (Gemini, with object_qid)
  claude_triples_linked.jsonl
  baseline_triples_linked.jsonl

Outputs:
  data/gold_standard.jsonl          (final adjudicated gold standard, 773 rows)
  data/kappa_report.txt             (inter-rater Cohen's kappa)
  data/eval_results.json            (all numerical results)
  data/eval_tables.md               (paper-ready markdown tables)
  data/error_taxonomy.csv           (aggregated notes by category)

Usage:  python run_final_evaluation.py
"""
from __future__ import annotations
import csv
import json
from collections import defaultdict, Counter
from pathlib import Path

DATA = Path("data")

RELATIONS = [
    "usesLibrary", "dependsOn", "writtenInLanguage", "implementsTask",
    "addressesDomain", "appliesMethod", "usesDataset", "hasIssueAbout",
]


# ---------- helpers ----------
def to01(v):
    s = str(v or "").strip().lower()
    if s in ("1", "y", "yes", "true", "correct"): return 1
    if s in ("0", "n", "no", "false", "incorrect"): return 0
    return None


def load_csv(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_csv_opt(path: Path) -> list[dict]:
    if not path.exists(): return []
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def find_corater_file() -> Path:
    for name in ("annotations_for_corater.csv", "annotations_for_corater_nazrul.csv"):
        p = DATA / name
        if p.exists(): return p
    raise SystemExit("Cannot find co-annotator file. Place it at "
                     "data/annotations_for_corater.csv (or with _nazrul suffix).")


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists(): return []
    with path.open() as f:
        return [json.loads(line) for line in f]


def cohens_kappa(pairs):
    if not pairs: return float("nan"), 0, 0, 0.0
    n = len(pairs)
    a_yes = sum(1 for a, _ in pairs if a == 1)
    b_yes = sum(1 for _, b in pairs if b == 1)
    agree = sum(1 for a, b in pairs if a == b)
    po = agree / n
    pe = (a_yes*b_yes + (n-a_yes)*(n-b_yes)) / (n*n)
    k = (po - pe) / (1 - pe) if pe < 1 else 1.0
    return k, agree, n, po


def prf1(tp, fp, fn):
    p = tp / (tp + fp) if (tp + fp) else 0.0
    r = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return p, r, f1


# ---------- main ----------
def main():
    print("Loading inputs...")
    v2 = load_csv(DATA / "annotations_to_do_v2.csv")
    cora = load_csv(find_corater_file())
    expansion = load_csv(DATA / "annotations_expansion.csv")
    supplement = load_csv_opt(DATA / "annotations_claude_supplement.csv")
    adj_rows = load_csv_opt(DATA / "adjudication_worksheet.csv")
    meta_v2 = {int(r["triple_id"]): r["extractor"]
               for r in load_csv(DATA / "_triples_meta.csv")}
    meta_ex = {int(r["triple_id"]): r["extractor"]
               for r in load_csv(DATA / "_expansion_meta.csv")}
    meta_sup = {}
    sup_meta_path = DATA / "_claude_supplement_meta.csv"
    if sup_meta_path.exists():
        meta_sup = {int(r["triple_id"]): r["extractor"]
                    for r in load_csv(sup_meta_path)}

    # writtenInLanguage fix applied programmatically (so labels are correct
    # regardless of whether the rater updated the CSV in Excel).
    def fix_wil(rows):
        for r in rows:
            if r.get("predicate") == "writtenInLanguage":
                r["label"] = "1"

    fix_wil(v2)
    fix_wil(cora)
    fix_wil(expansion)
    fix_wil(supplement)

    # ===== Cohen's kappa (inter-rater, on the 221 v2 rows) =====
    print("\nComputing inter-rater agreement...")
    v2_by_id   = {int(r["triple_id"]): to01(r["label"]) for r in v2}
    cora_by_id = {int(r["triple_id"]): to01(r["label"]) for r in cora}
    pairs = [(v2_by_id[t], cora_by_id[t]) for t in v2_by_id
             if v2_by_id[t] is not None and cora_by_id.get(t) is not None]
    kappa, agree, n, po = cohens_kappa(pairs)

    # Per-predicate κ
    pred_kappa = {}
    for relation in RELATIONS:
        rel_pairs = [(v2_by_id[t], cora_by_id[t]) for t in v2_by_id
                     if v2_by_id[t] is not None and cora_by_id.get(t) is not None
                     and next((r["predicate"] for r in v2 if int(r["triple_id"]) == t), None) == relation]
        if len(rel_pairs) >= 5:
            k, _, _, _ = cohens_kappa(rel_pairs)
            pred_kappa[relation] = (round(k, 3), len(rel_pairs))

    kappa_report = [
        f"Inter-rater Cohen's kappa (post-writtenInLanguage fix)",
        f"=" * 60,
        f"Overall kappa: {kappa:.3f}",
        f"Overlapping triples annotated by both raters: {n}",
        f"Raw agreement: {agree}/{n} = {100*po:.1f}%",
        "",
        "Per-relation kappa (where n >= 5):",
    ]
    for rel, (k, ct) in pred_kappa.items():
        kappa_report.append(f"  {rel:22s} kappa={k:.3f}  n={ct}")

    (DATA / "kappa_report.txt").write_text("\n".join(kappa_report))
    print(f"  Overall kappa = {kappa:.3f} on {n} pairs")

    # ===== Build adjudicated gold standard =====
    print("\nBuilding gold standard...")
    adjudication = {}
    for row in adj_rows:
        tid = to01(row.get("final_label"))
        if tid is not None:
            adjudication[int(row["triple_id"])] = tid

    n_agree = n_adj = n_userfallback = n_skip = 0
    gold = []   # list of dicts

    # v2 rows: agreed | adjudicated | (fallback) user
    for r in v2:
        tid = int(r["triple_id"])
        u = to01(r["label"])
        c = cora_by_id.get(tid)
        if u is None: continue
        if u == c:
            label = u; n_agree += 1; rater = "agreed"
        elif tid in adjudication:
            label = adjudication[tid]; n_adj += 1; rater = "adjudicated"
        else:
            label = u; n_userfallback += 1; rater = "user_unadjudicated"
        gold.append({
            "triple_id": tid, "subject": r["repo"],
            "predicate": r["predicate"], "object": r["object"],
            "label_correct": bool(label), "sample": "original",
            "extractor": meta_v2.get(tid, "unknown"),
            "rater_source": rater,
        })

    # Expansion rows: user's label
    for r in expansion:
        tid = int(r["triple_id"])
        u = to01(r["label"])
        if u is None: n_skip += 1; continue
        gold.append({
            "triple_id": tid, "subject": r["repo"],
            "predicate": r["predicate"], "object": r["object"],
            "label_correct": bool(u), "sample": "expansion",
            "extractor": meta_ex.get(tid, "unknown"),
            "rater_source": "user_only",
        })

    # Claude supplement rows (Claude triples on original 15 repos): user's label
    n_sup = 0
    for r in supplement:
        tid = int(r["triple_id"])
        u = to01(r["label"])
        if u is None: n_skip += 1; continue
        gold.append({
            "triple_id": tid, "subject": r["repo"],
            "predicate": r["predicate"], "object": r["object"],
            "label_correct": bool(u), "sample": "claude_supplement",
            "extractor": meta_sup.get(tid, "claude"),
            "rater_source": "user_only",
        })
        n_sup += 1

    with (DATA / "gold_standard.jsonl").open("w", encoding="utf-8") as f:
        for g in gold:
            f.write(json.dumps(g) + "\n")
    print(f"  Gold: {len(gold)} rows  ({n_agree} agreed, {n_adj} adjudicated, "
          f"{n_userfallback} user-fallback, {n_sup} claude-supplement, "
          f"{n_skip} skipped)")

    # ===== Per-extractor P/R/F1 =====
    print("\nComputing per-extractor metrics...")

    # Group gold by extractor
    by_ext = defaultdict(list)
    for g in gold:
        by_ext[g["extractor"]].append(g)

    # Set of TRUE triples across the union (for relative recall)
    # Map (subject, predicate, object) -> True iff any rater confirmed
    truth = {}
    for g in gold:
        key = (g["subject"], g["predicate"], g["object"])
        if g["label_correct"]:
            truth[key] = True
        elif key not in truth:
            truth[key] = False

    true_keys_by_relation = defaultdict(set)
    for k, v in truth.items():
        if v:
            true_keys_by_relation[k[1]].add(k)

    extractor_results = {}
    for ext in ("llm", "claude", "baseline"):
        rows = by_ext.get(ext, [])
        per_rel = {}

        for relation in RELATIONS:
            rel_rows = [r for r in rows if r["predicate"] == relation]
            tp = sum(1 for r in rel_rows if r["label_correct"])
            fp = sum(1 for r in rel_rows if not r["label_correct"])
            this_keys = {(r["subject"], r["predicate"], r["object"]) for r in rel_rows}
            fn = len(true_keys_by_relation[relation] - this_keys)
            p, r_, f1 = prf1(tp, fp, fn)
            per_rel[relation] = {
                "P": round(p, 3), "R": round(r_, 3), "F1": round(f1, 3),
                "TP": tp, "FP": fp, "FN": fn, "total_emitted": len(rel_rows),
            }

        # Micro-average
        ttp = sum(v["TP"] for v in per_rel.values())
        tfp = sum(v["FP"] for v in per_rel.values())
        tfn = sum(v["FN"] for v in per_rel.values())
        p, r_, f1 = prf1(ttp, tfp, tfn)
        per_rel["__micro__"] = {
            "P": round(p, 3), "R": round(r_, 3), "F1": round(f1, 3),
            "TP": ttp, "FP": tfp, "FN": tfn,
            "total_emitted": sum(v["total_emitted"] for v in per_rel.values()),
        }
        extractor_results[ext] = per_rel

    # ===== Linking + novelty =====
    print("Computing linking and novelty...")
    linking_results = {}
    qid_lookup = {}     # (subject, predicate, object) -> object_qid (per extractor)
    for ext, fname in [("llm", "llm_triples_linked.jsonl"),
                       ("claude", "claude_triples_linked.jsonl"),
                       ("baseline", "baseline_triples_linked.jsonl")]:
        records = load_jsonl(DATA / fname)
        ext_qids = {}
        for rec in records:
            for t in rec["triples"]:
                key = (t["subject"], t["predicate"], t["object"])
                ext_qids[key] = t.get("object_qid")
        qid_lookup[ext] = ext_qids

        # Linking accuracy on gold-confirmed triples
        correct_rows = [r for r in by_ext.get(ext, []) if r["label_correct"]]
        n_correct = len(correct_rows)
        n_linked = sum(1 for r in correct_rows
                       if ext_qids.get((r["subject"], r["predicate"], r["object"])) is not None)
        linking_results[ext] = {
            "n_correct_triples": n_correct,
            "n_linked_to_wikidata": n_linked,
            "linking_rate": round(n_linked / n_correct, 3) if n_correct else 0,
            "novelty_proxy_rate": round(1 - n_linked / n_correct, 3) if n_correct else 0,
        }

    # ===== Error taxonomy (built from notes columns) =====
    print("Building error taxonomy...")
    notes_counter = Counter()
    for r in v2 + expansion:
        if to01(r["label"]) == 0:
            note = (r.get("notes") or "").strip()
            if note:
                notes_counter[note] += 1
    with (DATA / "error_taxonomy.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["note_category", "count"])
        for note, count in notes_counter.most_common():
            w.writerow([note, count])

    # ===== Aggregate output =====
    summary = {
        "inter_rater": {
            "kappa": round(kappa, 3),
            "n_pairs": n,
            "agreement_rate": round(po, 3),
            "per_relation_kappa": {k: list(v) for k, v in pred_kappa.items()},
        },
        "gold_standard": {
            "total_rows": len(gold),
            "original_sample": sum(1 for g in gold if g["sample"] == "original"),
            "expansion_sample": sum(1 for g in gold if g["sample"] == "expansion"),
            "claude_supplement_sample": sum(1 for g in gold if g["sample"] == "claude_supplement"),
            "agreed": n_agree,
            "adjudicated": n_adj,
            "user_fallback": n_userfallback,
            "claude_supplement": n_sup,
        },
        "extractors": extractor_results,
        "linking_and_novelty": linking_results,
    }
    (DATA / "eval_results.json").write_text(json.dumps(summary, indent=2))

    # ===== Markdown tables =====
    print("Writing paper-ready markdown tables...")
    md = []
    md.append("# Final evaluation results — paste-ready tables for the paper\n")
    md.append(f"**Inter-rater Cohen's kappa**: {kappa:.3f} (n={n} pairs, agreement {100*po:.1f}%)\n")
    md.append(f"**Gold standard size**: {len(gold)} adjudicated triples across 30 repositories\n")
    md.append(f"  - {summary['gold_standard']['original_sample']} from original 15 repos (2-rater)\n")
    md.append(f"  - {summary['gold_standard']['expansion_sample']} from expansion 15 repos (single rater)\n")
    if summary['gold_standard']['claude_supplement_sample']:
        md.append(f"  - {summary['gold_standard']['claude_supplement_sample']} Claude-supplement rows on original 15 repos (single rater)\n")
    md.append("\n")

    # Table 2: triples extracted per extractor
    md.append("## Table 2. Candidate triples per relation\n\n")
    md.append("| Relation | Gemini | Claude | Baseline |\n")
    md.append("|---|---:|---:|---:|\n")
    for rel in RELATIONS:
        g = extractor_results["llm"][rel]["total_emitted"]
        c = extractor_results["claude"][rel]["total_emitted"]
        b = extractor_results["baseline"][rel]["total_emitted"]
        md.append(f"| `{rel}` | {g} | {c} | {b if b > 0 else '—'} |\n")
    g_t = extractor_results["llm"]["__micro__"]["total_emitted"]
    c_t = extractor_results["claude"]["__micro__"]["total_emitted"]
    b_t = extractor_results["baseline"]["__micro__"]["total_emitted"]
    md.append(f"| **Total** | **{g_t}** | **{c_t}** | **{b_t}** |\n\n")

    # Table 3: P/R/F1
    md.append("## Table 3. Precision / Recall / F1 by relation and extractor\n\n")
    md.append("| Relation | Gemini P/R/F1 | Claude P/R/F1 | Baseline P/R/F1 |\n")
    md.append("|---|---|---|---|\n")
    for rel in RELATIONS:
        def cell(stats):
            if stats["total_emitted"] == 0: return "— / — / —"
            return f"{stats['P']:.2f} / {stats['R']:.2f} / {stats['F1']:.2f}"
        md.append(f"| `{rel}` | {cell(extractor_results['llm'][rel])} | "
                  f"{cell(extractor_results['claude'][rel])} | "
                  f"{cell(extractor_results['baseline'][rel])} |\n")
    md.append(f"| **Micro-avg** | "
              f"**{extractor_results['llm']['__micro__']['P']:.2f} / "
              f"{extractor_results['llm']['__micro__']['R']:.2f} / "
              f"{extractor_results['llm']['__micro__']['F1']:.2f}** | "
              f"**{extractor_results['claude']['__micro__']['P']:.2f} / "
              f"{extractor_results['claude']['__micro__']['R']:.2f} / "
              f"{extractor_results['claude']['__micro__']['F1']:.2f}** | "
              f"**{extractor_results['baseline']['__micro__']['P']:.2f} / "
              f"{extractor_results['baseline']['__micro__']['R']:.2f} / "
              f"{extractor_results['baseline']['__micro__']['F1']:.2f}** |\n\n")

    # Linking + novelty table
    md.append("## Linking and novelty (gold-confirmed triples only)\n\n")
    md.append("| Extractor | Correct | Linked to Wikidata | Linking rate | Unlinked-novel rate |\n")
    md.append("|---|---:|---:|---:|---:|\n")
    for ext, label in (("llm", "Gemini"), ("claude", "Claude"), ("baseline", "Baseline")):
        s = linking_results[ext]
        md.append(f"| {label} | {s['n_correct_triples']} | {s['n_linked_to_wikidata']} | "
                  f"{s['linking_rate']:.2f} | {s['novelty_proxy_rate']:.2f} |\n")
    md.append("\n")

    # Per-relation kappa
    md.append("## Inter-rater kappa per relation\n\n")
    md.append("| Relation | kappa | n pairs |\n")
    md.append("|---|---:|---:|\n")
    for rel, (k, ct) in pred_kappa.items():
        md.append(f"| `{rel}` | {k:.3f} | {ct} |\n")
    md.append("\n")

    (DATA / "eval_tables.md").write_text("".join(md))

    print()
    print("=" * 60)
    print("Done. Outputs in data/:")
    print("  gold_standard.jsonl    -- the adjudicated gold standard")
    print("  kappa_report.txt       -- inter-rater agreement")
    print("  eval_results.json      -- all numbers (machine-readable)")
    print("  eval_tables.md         -- paste-ready markdown tables")
    print("  error_taxonomy.csv     -- common notes categories")
    print("=" * 60)
    print(f"\nHeadline numbers:")
    print(f"  Inter-rater kappa: {kappa:.3f}")
    print(f"  Gemini   micro-F1: {extractor_results['llm']['__micro__']['F1']:.3f}")
    print(f"  Claude   micro-F1: {extractor_results['claude']['__micro__']['F1']:.3f}")
    print(f"  Baseline micro-F1: {extractor_results['baseline']['__micro__']['F1']:.3f}")


if __name__ == "__main__":
    main()
