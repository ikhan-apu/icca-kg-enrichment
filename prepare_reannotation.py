"""prepare_reannotation.py
========================
Solo-annotator workflow for intra-rater reliability.

After you've finished labelling `data/annotations_to_do.csv`, run this script.
It samples 20% of your labelled rows, hides your original labels, and writes a
new CSV. Wait at least 48-72 hours (so you've forgotten your prior decisions),
then re-annotate the same rows.

When done, `import_annotations.py --rater2 data/annotations_rerun.csv` will
compute Cohen's κ between your first and second pass.

  Step 1 (now):  python prepare_reannotation.py
  Step 2 (in 72h): re-label data/annotations_rerun.csv with fresh eyes
  Step 3:        python import_annotations.py --rater2 data/annotations_rerun.csv
"""
from __future__ import annotations
import csv
import random
from pathlib import Path

DATA      = Path("data")
SUBSAMPLE = 0.20
SEED      = 12345   # different seed than build_annotation_csv so the choice is independent


def main() -> None:
    src_path = DATA / "annotations_to_do.csv"
    out_path = DATA / "annotations_rerun.csv"

    if not src_path.exists():
        raise SystemExit(f"Cannot find {src_path}; run build_annotation_csv.py first.")

    rows: list[dict] = []
    with src_path.open(encoding="utf-8") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames
        for row in reader:
            if (row.get("label") or "").strip() == "":
                continue  # only consider rows you actually labelled
            rows.append(row)

    if not rows:
        raise SystemExit(
            "No labelled rows found. Finish labelling annotations_to_do.csv first."
        )

    rng = random.Random(SEED)
    rng.shuffle(rows)
    k = max(20, int(round(len(rows) * SUBSAMPLE)))
    chosen = rows[:k]

    # Blank out the labels and notes so the re-annotation is genuinely blind
    for r in chosen:
        r["label"] = ""
        r["notes"] = ""

    with out_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for r in chosen:
            w.writerow(r)

    print(f"Wrote {out_path} with {k} rows (~{SUBSAMPLE:.0%} of "
          f"{len(rows)} labelled).")
    print("\nIMPORTANT: do NOT re-annotate this file today.")
    print("Wait at least 48-72 hours, then re-label and run "
          "import_annotations.py --rater2 data/annotations_rerun.csv")


if __name__ == "__main__":
    main()
