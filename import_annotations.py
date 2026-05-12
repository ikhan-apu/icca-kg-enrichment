"""import_annotations.py
========================
Reads the filled `data/annotations_to_do.csv` (optionally a second rater's
copy `data/annotations_to_do_rater2.csv`) and produces:

  data/gold_standard.jsonl   <- consumed by experiment.py evaluate stage
  data/kappa_report.txt      <- Cohen's kappa if rater2 file is present

Usage:
  python import_annotations.py
  python import_annotations.py --rater2 data/annotations_to_do_rater2.csv
"""
from __future__ import annotations
import argparse
import csv
import json
from pathlib import Path


DATA = Path("data")


def load_csv(path: Path) -> dict[int, str]:
    """Return triple_id -> raw label string."""
    out: dict[int, str] = {}
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                tid = int(row["triple_id"])
            except (KeyError, ValueError):
                continue
            out[tid] = (row.get("label") or "").strip()
    return out


def normalise(lbl: str) -> bool | None:
    """Map raw label cell to {True, False, None}.  None = skip / unsure."""
    s = lbl.lower().strip()
    if s in ("1", "y", "yes", "true", "correct", "c"):
        return True
    if s in ("0", "n", "no", "false", "incorrect", "i", "wrong"):
        return False
    return None


def cohens_kappa(pairs: list[tuple[bool, bool]]) -> float:
    """Cohen's kappa for two binary raters."""
    if not pairs:
        return float("nan")
    n = len(pairs)
    a_yes = sum(1 for a, _ in pairs if a)
    b_yes = sum(1 for _, b in pairs if b)
    agree = sum(1 for a, b in pairs if a == b)
    po = agree / n
    pe = (a_yes * b_yes + (n - a_yes) * (n - b_yes)) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 1.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--primary", default=str(DATA / "annotations_to_do.csv"))
    ap.add_argument("--rater2",  default=None,
                    help="Optional path to a second rater's annotated CSV")
    args = ap.parse_args()

    # Look up the original triples so we can write a full gold record
    primary = load_csv(Path(args.primary))
    rater2  = load_csv(Path(args.rater2)) if args.rater2 else {}

    # Index of triple_id -> (subject, predicate, object)
    triple_lookup: dict[int, dict] = {}
    with (DATA / "annotations_to_do.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            triple_lookup[int(row["triple_id"])] = row

    # ----- Cohen's kappa, if we have two raters
    if rater2:
        pairs = []
        for tid in sorted(primary):
            a = normalise(primary[tid])
            b = normalise(rater2.get(tid, ""))
            if a is not None and b is not None:
                pairs.append((a, b))
        k = cohens_kappa(pairs)
        n_agree = sum(1 for a, b in pairs if a == b)
        report = (
            f"Cohen's kappa (binary): {k:.3f}\n"
            f"Overlapping triples annotated by both raters: {len(pairs)}\n"
            f"Raw agreement: {n_agree}/{len(pairs)} = "
            f"{(100.0 * n_agree / len(pairs)) if pairs else 0:.1f}%\n"
        )
        (DATA / "kappa_report.txt").write_text(report)
        print(report)

    # ----- Final adjudicated labels
    # If both raters annotated and disagree -> mark as needing discussion (leave out).
    # If only primary annotated -> use that.
    # In a small study, you typically resolve disagreements by talking through them
    # together and entering a final adjudicated label back into the primary CSV.
    n_kept, n_dropped = 0, 0
    with (DATA / "gold_standard.jsonl").open("w", encoding="utf-8") as f:
        for tid in sorted(primary):
            a = normalise(primary[tid])
            if a is None:
                n_dropped += 1
                continue
            if rater2:
                b = normalise(rater2.get(tid, ""))
                if b is None:
                    n_dropped += 1
                    continue
                if a != b:
                    n_dropped += 1   # disagreement, exclude until adjudicated
                    continue
            t = triple_lookup[tid]
            f.write(json.dumps({
                "triple_id": tid,
                "subject":   t["repo"],
                "predicate": t["predicate"],
                "object":    t["object"],
                "label_correct": a,
                "rater_id":  "adjudicated",
            }) + "\n")
            n_kept += 1

    print(f"\nWrote data/gold_standard.jsonl with {n_kept} adjudicated triples "
          f"({n_dropped} skipped/disagreed).")
    print("Next: python experiment.py eval")


if __name__ == "__main__":
    main()
