"""fix_base64_and_rebuild_annotations.py
========================================
One-time repair script. Fixes a bug where GitHub READMEs were stored in
data/artifacts/*.json as base64-encoded strings (not plain text). Decodes
them in place, then rebuilds data/annotations_to_do.csv with readable
snippets, while PRESERVING the labels you already wrote.

What it does:
  1. Backs up the existing annotations to data/annotations_v1_backup.csv
  2. Decodes base64-encoded `readme` fields in data/artifacts/*.json
  3. Re-runs the snippet extraction for every row in annotations_to_do.csv
  4. Marks rows where the new snippet is materially different (was base64)
     with a `recheck=1` flag in a new column
  5. Writes the result to data/annotations_to_do_v2.csv

After running this, open annotations_to_do_v2.csv and:
  - For rows with recheck=1: re-verify your label using the now-readable snippet
  - For rows with recheck=0: leave them alone, your label is final
"""
from __future__ import annotations
import base64
import csv
import json
import re
import shutil
from pathlib import Path

DATA = Path("data")
SNIPPET_RADIUS = 200


def maybe_decode_base64(text: str) -> tuple[str, bool]:
    """If text looks like base64, decode it. Returns (text, was_decoded)."""
    if not text:
        return text, False
    # Heuristic: must be mostly base64-alphabet, no obvious English words
    sample = re.sub(r"\s", "", text[:4000])
    if len(sample) < 100:
        return text, False
    if not re.match(r"^[A-Za-z0-9+/=\s]+$", text[:4000].replace(" ", "")):
        return text, False
    # Try to decode
    try:
        clean = re.sub(r"[^A-Za-z0-9+/=]", "", text)
        clean += "=" * (-len(clean) % 4)
        decoded = base64.b64decode(clean).decode("utf-8", errors="replace")
        # Sanity: decoded should contain some normal letters
        if re.search(r"[a-zA-Z]{3,}\s+[a-zA-Z]{3,}", decoded[:1000]):
            return decoded, True
    except Exception:
        pass
    return text, False


def step1_decode_artifacts() -> int:
    """Walk every artifact JSON, decode base64 readmes in place."""
    n_fixed = 0
    for art_path in sorted((DATA / "artifacts").glob("*.json")):
        art = json.loads(art_path.read_text(encoding="utf-8"))
        readme = art.get("readme", "")
        decoded, was = maybe_decode_base64(readme)
        if was:
            art["readme"] = decoded
            art_path.write_text(json.dumps(art, indent=2), encoding="utf-8")
            n_fixed += 1
            print(f"  decoded: {art_path.stem}")
    print(f"\nDecoded {n_fixed}/30 artifact READMEs.")
    return n_fixed


def find_snippet(text: str, needle: str, radius: int = SNIPPET_RADIUS) -> str:
    """Locate `needle` in `text` and return ~2*radius chars of context."""
    if not text:
        return "(empty)"
    lo = text.lower().find(needle.lower())
    if lo < 0:
        return text[: 2 * radius].replace("\n", " ").strip() + " ..."
    start = max(0, lo - radius)
    end = min(len(text), lo + len(needle) + radius)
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


def step2_rebuild_annotations(completed_csv: Path) -> tuple[int, int]:
    """Rebuild annotation CSV using decoded artifacts; preserve existing labels."""
    rows: list[dict] = []
    with completed_csv.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    n_changed = 0
    n_unchanged = 0
    for row in rows:
        repo = row["repo"]
        owner, name = repo.split("/")
        art_path = DATA / "artifacts" / f"{owner}__{name}.json"
        if not art_path.exists():
            row["new_snippet"] = row.get("source_snippet", "")
            row["recheck"] = "0"
            n_unchanged += 1
            continue

        art = json.loads(art_path.read_text(encoding="utf-8"))
        text = get_artifact_text(art, row.get("source_artifact", "readme"))
        new_snippet = find_snippet(text, row["object"])[:1200]

        # "Materially different" = was unreadable, now readable
        old = (row.get("source_snippet") or "").strip()
        old_was_base64 = bool(re.match(r"^[A-Za-z0-9+/=\s]{100,}$", old))
        new_is_readable = bool(re.search(r"[a-zA-Z]{3,}\s+[a-zA-Z]{3,}", new_snippet))
        materially_changed = (old_was_base64 or old == "" or old == "(empty)") and new_is_readable

        row["new_snippet"] = new_snippet
        row["recheck"] = "1" if materially_changed else "0"
        if materially_changed:
            n_changed += 1
        else:
            n_unchanged += 1

    # Write out: original columns + new_snippet + recheck flag
    out_cols = ["triple_id", "repo", "predicate", "object", "source_artifact",
                "source_snippet", "new_snippet", "recheck", "label", "notes"]
    out_path = DATA / "annotations_to_do_v2.csv"
    with out_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=out_cols, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow(row)

    return n_changed, n_unchanged


def main() -> None:
    completed = DATA / "annotations_to_do.csv"
    if not completed.exists():
        raise SystemExit(f"Missing {completed}; rename your completed file to that.")

    backup = DATA / "annotations_v1_backup.csv"
    shutil.copy(completed, backup)
    print(f"Step 1: backed up your completed file to {backup}\n")

    print("Step 2: decoding base64 READMEs in artifacts...")
    step1_decode_artifacts()

    print("\nStep 3: rebuilding annotation CSV with readable snippets...")
    n_changed, n_unchanged = step2_rebuild_annotations(completed)
    print(f"\nWrote data/annotations_to_do_v2.csv")
    print(f"  Rows you need to re-check (recheck=1):  {n_changed}")
    print(f"  Rows you can leave alone   (recheck=0): {n_unchanged}")
    print()
    print("Next steps:")
    print("  1. Open data/annotations_to_do_v2.csv in Excel")
    print("  2. Sort by 'recheck' descending so rechecks are at the top")
    print("  3. For rows with recheck=1: read 'new_snippet' and update 'label'")
    print("     (also fix the 2 conflicts: apache/airflow + keras-team/keras")
    print("      writtenInLanguage python — both should be 1, not 0)")
    print("  4. Save as CSV")
    print("  5. Tell Claude when done")


if __name__ == "__main__":
    main()
