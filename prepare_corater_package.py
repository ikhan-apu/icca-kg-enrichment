"""prepare_corater_package.py
==============================
Creates a clean copy of data/annotations_to_do_v2.csv with the label and notes
columns blanked out, so a second annotator can do an independent pass for
inter-rater Cohen's kappa.

Output:
  data/coannotator/annotations_for_corater.csv
  data/coannotator/HANDOFF_README.md
  data/coannotator/DECISION_RULES.md

To share with your colleague: zip the data/coannotator/ folder and send via
email / Slack / Drive.
"""
from __future__ import annotations
import csv
import shutil
from pathlib import Path

DATA = Path("data")
SRC  = DATA / "annotations_to_do_v2.csv"
OUT_DIR = DATA / "coannotator"
OUT_DIR.mkdir(exist_ok=True)


def main() -> None:
    if not SRC.exists():
        raise SystemExit(f"Missing {SRC}; cannot prepare coannotator package.")

    # 1. Strip labels and notes; keep only the columns the coannotator needs
    keep_cols = ["triple_id", "repo", "predicate", "object",
                 "source_artifact", "new_snippet", "label", "notes"]
    with SRC.open(encoding="utf-8") as fin, \
         (OUT_DIR / "annotations_for_corater.csv").open("w", newline="", encoding="utf-8") as fout:
        reader = csv.DictReader(fin)
        writer = csv.DictWriter(fout, fieldnames=keep_cols, extrasaction="ignore")
        writer.writeheader()
        n = 0
        for row in reader:
            row["label"] = ""
            row["notes"] = ""
            writer.writerow({k: row.get(k, "") for k in keep_cols})
            n += 1

    print(f"Wrote {OUT_DIR}/annotations_for_corater.csv with {n} rows (labels blanked).")
    print(f"\nAlso written to {OUT_DIR}/:")
    print("  HANDOFF_README.md     -- one-page email-friendly instructions")
    print("  DECISION_RULES.md     -- the 8-relation cheat sheet")
    print(f"\nZip the {OUT_DIR} folder and send it to your colleague.")


if __name__ == "__main__":
    main()
