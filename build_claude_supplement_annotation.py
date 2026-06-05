"""build_claude_supplement_annotation.py
=========================================
Builds an annotation CSV for Claude's triples on the ORIGINAL 15 repos
(which were never annotated because Claude wasn't run yet when v2 was created).

Smart pre-filling: if Claude's claim is a duplicate of a claim already
labelled in v2 or expansion (same repo+predicate+object), the label is
auto-filled. You only have to label the genuinely NEW Claude-specific claims.

Output:
  data/annotations_claude_supplement.csv
  data/_claude_supplement_meta.csv  (extractor mapping)

Usage:  python build_claude_supplement_annotation.py
"""
from __future__ import annotations
import csv
import json
import random
from pathlib import Path

DATA           = Path("data")
SNIPPET_RADIUS = 200
RANDOM_SEED    = 42       # MUST match build_annotation_csv.py so original/expansion split is the same


def to01(v):
    s = str(v or "").strip().lower()
    if s in ("1", "y", "yes", "true"): return 1
    if s in ("0", "n", "no", "false"): return 0
    return None


def load_jsonl(path: Path) -> list[dict]:
    if not path.exists(): return []
    return [json.loads(l) for l in path.open()]


def find_snippet(text: str, needle: str, radius: int = SNIPPET_RADIUS) -> str:
    if not text:
        return "(empty)"
    lo = text.lower().find(needle.lower())
    if lo < 0:
        return text[:2*radius].replace("\n", " ").strip() + " ..."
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


def load_existing_labels() -> dict:
    """Build (repo, predicate, object) -> label lookup from v2 + expansion."""
    labels = {}
    for csv_path in (DATA / "annotations_to_do_v2.csv",
                     DATA / "annotations_expansion.csv"):
        if not csv_path.exists():
            continue
        with csv_path.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                label = to01(row.get("label"))
                if label is None:
                    continue
                # Apply writtenInLanguage fix consistently
                if row.get("predicate") == "writtenInLanguage":
                    label = 1
                key = (row["repo"], row["predicate"], row["object"])
                # If there's a conflict (rare; same claim labelled differently),
                # prefer the row whose snippet wasn't (empty)
                if key in labels and labels[key] != label:
                    # Existing label wins; we can't auto-resolve conflicts here
                    pass
                else:
                    labels[key] = label
    return labels


def main() -> None:
    # 1. Reproduce the original/expansion split
    rng = random.Random(RANDOM_SEED)
    repos_meta = json.loads((DATA / "repos.json").read_text())
    rng.shuffle(repos_meta)
    original = set(r["full_name"] for r in repos_meta[:15])

    print(f"Original 15 repos (to supplement Claude on):")
    for r in sorted(original):
        print(f"  {r}")
    print()

    # 2. Look up existing labels
    existing = load_existing_labels()
    print(f"Existing labels from v2 + expansion: {len(existing)}")
    print()

    # 3. For each Claude triple on the original 15 repos, build a row
    claude_records = load_jsonl(DATA / "claude_triples.jsonl")
    rows: list[dict] = []
    next_id = 100000   # high range to avoid colliding with v2/expansion ids
    n_prefilled = n_new = 0

    for rec in claude_records:
        if rec["_repo"] not in original:
            continue
        owner, name = rec["_repo"].split("/")
        art_path = DATA / "artifacts" / f"{owner}__{name}.json"
        artifact = json.loads(art_path.read_text(encoding="utf-8")) if art_path.exists() else {}

        for t in rec.get("triples", []):
            snippet = find_snippet(
                get_artifact_text(artifact, t.get("source", "readme")),
                t["object"],
            )
            key = (t["subject"], t["predicate"], t["object"])
            prefill = existing.get(key)

            row = {
                "triple_id":       next_id,
                "repo":            t["subject"],
                "predicate":       t["predicate"],
                "object":          t["object"],
                "source_artifact": t.get("source", ""),
                "new_snippet":     snippet[:1200],
                "prefilled":       "1" if prefill is not None else "0",
                "label":           str(prefill) if prefill is not None else "",
                "notes":           ("auto-filled from duplicate in v2/expansion"
                                    if prefill is not None else ""),
                "_extractor":      "claude",
            }
            rows.append(row)
            next_id += 1
            if prefill is not None: n_prefilled += 1
            else: n_new += 1

    # 4. Sort: blanks first (so user knows where the work is)
    rows.sort(key=lambda r: (r["prefilled"], r["repo"], r["predicate"]))

    # 5. Write annotation CSV (blinded — no _extractor column)
    annot_cols = ["triple_id", "repo", "predicate", "object", "source_artifact",
                  "new_snippet", "prefilled", "label", "notes"]
    out_csv = DATA / "annotations_claude_supplement.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=annot_cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)

    # 6. Write metadata mapping
    with (DATA / "_claude_supplement_meta.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["triple_id", "extractor"])
        w.writeheader()
        for r in rows:
            w.writerow({"triple_id": r["triple_id"], "extractor": r["_extractor"]})

    print(f"Total Claude triples on original 15 repos: {len(rows)}")
    print(f"  Auto-filled (duplicate of v2/expansion claim): {n_prefilled}")
    print(f"  Needs your manual labelling (genuinely new):   {n_new}")
    print()
    print(f"Wrote {out_csv}")
    print(f"Wrote {DATA / '_claude_supplement_meta.csv'}")
    print()
    print("Next steps:")
    print(f"  1. Open {out_csv} in Excel")
    print(f"  2. Rows are sorted with blank-label rows first ({n_new} rows)")
    print(f"  3. Label those {n_new} rows (~15-25 min)")
    print(f"  4. Optionally spot-check the {n_prefilled} auto-filled rows below")
    print(f"  5. Save as CSV, then re-run: python run_final_evaluation.py")


if __name__ == "__main__":
    main()
