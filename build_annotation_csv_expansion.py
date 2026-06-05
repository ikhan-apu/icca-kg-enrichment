"""build_annotation_csv_expansion.py
=====================================
Generates an annotation CSV for the 15 repositories that were NOT in your
original annotation sample. Includes triples from Gemini, Claude (if
extracted), and the regex baseline.

Output: data/annotations_expansion.csv

Workflow:
  1. (Optional but recommended) python extract_claude.py  -- so Claude triples are included
  2. python build_annotation_csv_expansion.py
  3. Open data/annotations_expansion.csv, label rows the same way as v2
  4. After labelling, tell Claude (your AI helper) and we proceed to evaluation
"""
from __future__ import annotations
import csv
import json
import random
from pathlib import Path

DATA               = Path("data")
SNIPPET_RADIUS     = 200
RANDOM_SEED        = 42      # same as build_annotation_csv.py so we get the matching complement


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.open()]


def find_snippet(text: str, needle: str, radius: int = SNIPPET_RADIUS) -> str:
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

    # 1. Reproduce the original sampling to identify which 15 are 'expansion'
    repos_meta = json.loads((DATA / "repos.json").read_text())
    rng.shuffle(repos_meta)
    N_FIRST = 15
    original = sorted(r["full_name"] for r in repos_meta[:N_FIRST])
    expansion = sorted(r["full_name"] for r in repos_meta[N_FIRST:])

    print(f"Original annotated repos ({len(original)}):")
    for r in original: print(f"  {r}")
    print(f"\nExpansion repos to annotate ({len(expansion)}):")
    for r in expansion: print(f"  {r}")
    print()

    # 2. Load triples from all available extractors
    sources = [
        ("llm",      DATA / "llm_triples.jsonl"),       # Gemini
        ("baseline", DATA / "baseline_triples.jsonl"),
        ("claude",   DATA / "claude_triples.jsonl"),    # may not exist yet
    ]
    rows: list[dict] = []
    next_id = 1
    counts: dict[str, int] = {}

    for extractor, path in sources:
        if not path.exists():
            print(f"  (skipping {path.name} -- not found)")
            continue
        for rec in load_jsonl(path):
            if rec["_repo"] not in expansion:
                continue
            owner, name = rec["_repo"].split("/")
            art_path = DATA / "artifacts" / f"{owner}__{name}.json"
            artifact = json.loads(art_path.read_text(encoding="utf-8")) if art_path.exists() else {}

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
                    "source_snippet":  "",                # legacy column, kept for layout consistency
                    "new_snippet":     snippet[:1200],
                    "recheck":         "1",                # all rows need a fresh decision
                    "label":           "",
                    "notes":           "",
                    "_extractor":      extractor,
                })
                next_id += 1
                counts[extractor] = counts.get(extractor, 0) + 1

    print(f"\nTriples collected:  {counts}")

    # 3. Shuffle for blinding (so consecutive rows aren't all from the same extractor)
    rng2 = random.Random(RANDOM_SEED + 1)   # different seed than build_annotation_csv to avoid coincidence
    rng2.shuffle(rows)

    # 4. Write blinded CSV (no _extractor column)
    annot_cols = ["triple_id", "repo", "predicate", "object", "source_artifact",
                  "source_snippet", "new_snippet", "recheck", "label", "notes"]
    out_csv = DATA / "annotations_expansion.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=annot_cols, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow(row)

    # 5. Write the private extractor mapping (do NOT open while annotating)
    with (DATA / "_expansion_meta.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["triple_id", "extractor"])
        w.writeheader()
        for row in rows:
            w.writerow({"triple_id": row["triple_id"], "extractor": row["_extractor"]})

    print(f"\nWrote {out_csv} with {len(rows)} rows (shuffled).")
    print(f"Wrote data/_expansion_meta.csv (private mapping; do NOT open during annotation).")
    print()
    print("Next: open data/annotations_expansion.csv in Excel, label rows the same")
    print("      way as annotations_to_do_v2.csv. Apply rules from ANNOTATION_GUIDE.md.")
    print()
    print("All rows have recheck=1 since none have been seen before. Plan ~3 hours.")


if __name__ == "__main__":
    main()
