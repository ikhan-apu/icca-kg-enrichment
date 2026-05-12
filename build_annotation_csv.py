"""build_annotation_csv.py
=========================
Reads the triples produced by experiment.py (data/llm_triples.jsonl and
data/baseline_triples.jsonl) plus the raw artifacts in data/artifacts/,
and produces TWO files:

  data/annotations_to_do.csv   <- open this in Excel/Numbers/Sheets
  data/_triples_meta.csv       <- private mapping; do NOT open while annotating

Workflow:
  1. python build_annotation_csv.py
  2. Open data/annotations_to_do.csv in your spreadsheet program.
  3. Fill the 'label' column for every row:
        1 = correct  (the source text supports this triple)
        0 = incorrect (the source text does NOT support this triple)
        leave blank = skip / unsure
  4. (Optional) Add comments in the 'notes' column.
  5. Save (KEEP CSV FORMAT — do NOT save as .xlsx).
  6. python import_annotations.py
"""
from __future__ import annotations
import csv
import json
import random
from pathlib import Path

DATA = Path("data")
N_REPOS_TO_ANNOTATE = 15   # half of the 30 sampled repos
SNIPPET_RADIUS      = 200  # chars of context to show around the entity mention
RANDOM_SEED         = 42


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.open()]


def find_snippet(text: str, needle: str, radius: int = SNIPPET_RADIUS) -> str:
    """Return ~2*radius chars of text centred on the first case-insensitive
    occurrence of `needle`. If not found, return the first 2*radius chars."""
    if not text:
        return "(empty)"
    lo = text.lower().find(needle.lower())
    if lo < 0:
        return text[: 2 * radius].replace("\n", " ").strip() + " ..."
    start = max(0, lo - radius)
    end   = min(len(text), lo + len(needle) + radius)
    out = text[start:end].replace("\n", " ").strip()
    return ("..." if start > 0 else "") + out + ("..." if end < len(text) else "")


def get_artifact_text(artifact: dict, source_tag: str) -> str:
    """source_tag is 'readme', 'manifest:<fname>', or 'issue:<id>'."""
    if source_tag == "readme":
        return artifact.get("readme", "")
    if source_tag.startswith("manifest:"):
        fname = source_tag.split(":", 1)[1]
        return artifact.get("manifests", {}).get(fname, "")
    if source_tag.startswith("issue:"):
        n = source_tag.split(":", 1)[1]
        for issue in artifact.get("issues", []):
            if str(issue.get("number")) == str(n):
                return f"TITLE: {issue['title']}\n\nBODY: {issue.get('body', '')}"
    return ""


def main() -> None:
    rng = random.Random(RANDOM_SEED)

    # 1. choose which repos to annotate (half of the sample)
    repos_meta = json.loads((DATA / "repos.json").read_text())
    rng.shuffle(repos_meta)
    chosen = sorted(r["full_name"] for r in repos_meta[:N_REPOS_TO_ANNOTATE])
    print(f"Annotating {len(chosen)} repos: {chosen}")

    # 2. load triples from both extractors, tagging extractor identity
    rows: list[dict] = []
    next_id = 1

    for extractor, fname in [("llm", "llm_triples.jsonl"),
                             ("baseline", "baseline_triples.jsonl")]:
        for rec in load_jsonl(DATA / fname):
            if rec["_repo"] not in chosen:
                continue
            owner, name = rec["_repo"].split("/")
            artifact_path = DATA / "artifacts" / f"{owner}__{name}.json"
            artifact = json.loads(artifact_path.read_text()) if artifact_path.exists() else {}

            for t in rec.get("triples", []):
                snippet = find_snippet(
                    get_artifact_text(artifact, t.get("source", "readme")),
                    t["object"],
                )
                rows.append({
                    "triple_id":       next_id,
                    "repo":            t["subject"],
                    "predicate":       t["predicate"],
                    "object":          t["object"],
                    "source_artifact": t.get("source", ""),
                    "source_snippet":  snippet[:1200],   # keep cells readable
                    "label":           "",                # for the annotator
                    "notes":           "",                # for the annotator
                    "_extractor":      extractor,         # written only to meta file
                })
                next_id += 1

    # 3. shuffle so consecutive rows don't all come from one extractor (blinding)
    rng.shuffle(rows)

    # 4. write the blinded annotation file
    annot_cols = ["triple_id", "repo", "predicate", "object",
                  "source_artifact", "source_snippet", "label", "notes"]
    with (DATA / "annotations_to_do.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=annot_cols)
        w.writeheader()
        for row in rows:
            w.writerow({k: row[k] for k in annot_cols})

    # 5. write the private extractor mapping
    with (DATA / "_triples_meta.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["triple_id", "extractor"])
        w.writeheader()
        for row in rows:
            w.writerow({"triple_id": row["triple_id"], "extractor": row["_extractor"]})

    # 6. summary
    n_llm = sum(1 for r in rows if r["_extractor"] == "llm")
    n_bas = sum(1 for r in rows if r["_extractor"] == "baseline")
    print(f"\nWrote data/annotations_to_do.csv  ({len(rows)} rows; "
          f"{n_llm} LLM + {n_bas} baseline, order shuffled)")
    print(f"Wrote data/_triples_meta.csv     (private mapping)")
    print("\nNext: open data/annotations_to_do.csv in Excel/Sheets, "
          "fill the 'label' column with 1 or 0, save as CSV, "
          "then run: python import_annotations.py")


if __name__ == "__main__":
    main()
