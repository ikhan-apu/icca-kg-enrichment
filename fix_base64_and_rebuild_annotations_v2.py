"""fix_base64_and_rebuild_annotations_v2.py
============================================
Robust version. Uses an English-words heuristic to detect which snippets are
readable and which aren't, instead of trying to pattern-match base64.

Run this AFTER v1. It is idempotent — safe to run multiple times.

Steps:
  1. Backs up data/annotations_to_do.csv -> data/annotations_v1_backup.csv (if not already)
  2. Walks every artifact JSON; if its `readme` field is not readable English,
     attempts to base64-decode it and writes back.
  3. Re-runs the snippet extraction for every row in annotations_to_do.csv,
     using the "looks like English" check on BOTH old and new snippets.
  4. Sets recheck=1 if the old snippet is NOT English AND the new one IS.
  5. Prints a full diagnostic table so we can see what changed.

Output: data/annotations_to_do_v2.csv
"""
from __future__ import annotations
import base64
import csv
import json
import re
import shutil
from collections import Counter
from pathlib import Path

DATA = Path("data")
SNIPPET_RADIUS = 200

# A small set of high-frequency English words. If a string contains
# several of these, it's almost certainly English prose, not base64.
ENGLISH_MARKERS = {
    "the", "and", "for", "with", "this", "that", "are", "use", "from",
    "have", "can", "you", "your", "our", "all", "more", "but", "not",
    "library", "version", "install", "python", "users", "code", "github",
}


def looks_like_english(s: str | None) -> bool:
    """Return True if the string contains recognisable English prose."""
    if not s or len(s) < 30:
        return False
    s_low = s.lower()
    # 1. enough word-shaped tokens?
    words = re.findall(r"[a-z]{3,}", s_low)
    if len(words) < 5:
        return False
    # 2. contains at least one common English marker?
    if not any(w in ENGLISH_MARKERS for w in words):
        # fallback: spaces between words (base64 has no spaces between letter-runs)
        spaces = s.count(" ")
        if spaces < 5:
            return False
    return True


def try_base64_decode(s: str) -> tuple[str, bool]:
    """If s looks like base64, try to decode. Returns (text, was_decoded)."""
    if not s or len(s) < 50:
        return s, False
    clean = re.sub(r"[^A-Za-z0-9+/=]", "", s)
    if len(clean) < 50:
        return s, False
    # Must be mostly base64 alphabet -- ratio check
    if len(clean) / len(re.sub(r"\s", "", s)) < 0.95:
        return s, False
    clean += "=" * (-len(clean) % 4)
    try:
        decoded = base64.b64decode(clean).decode("utf-8", errors="replace")
    except Exception:
        return s, False
    if looks_like_english(decoded):
        return decoded, True
    return s, False


def step1_decode_artifacts() -> tuple[int, int, list[str]]:
    """Walk artifact JSONs, decode base64 READMEs in place."""
    n_fixed = 0
    n_already_ok = 0
    fixed_names: list[str] = []
    art_files = sorted((DATA / "artifacts").glob("*.json"))
    print(f"Found {len(art_files)} artifact files")
    for art_path in art_files:
        art = json.loads(art_path.read_text(encoding="utf-8"))
        readme = art.get("readme", "")
        if looks_like_english(readme):
            n_already_ok += 1
            continue
        decoded, was = try_base64_decode(readme)
        if was:
            art["readme"] = decoded
            art_path.write_text(json.dumps(art, indent=2), encoding="utf-8")
            n_fixed += 1
            fixed_names.append(art_path.stem)
            print(f"  decoded: {art_path.stem}  ({len(readme)} -> {len(decoded)} chars)")
        else:
            print(f"  skipped: {art_path.stem}  (not base64, not English -- "
                  f"first 80 chars: {readme[:80]!r})")
    return n_fixed, n_already_ok, fixed_names


def find_snippet(text: str, needle: str, radius: int = SNIPPET_RADIUS) -> str:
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


def step2_rebuild_annotations(completed_csv: Path) -> tuple[int, int, Counter]:
    rows = list(csv.DictReader(completed_csv.open(encoding="utf-8")))
    diag = Counter()
    n_changed = n_unchanged = 0

    for row in rows:
        repo = row["repo"]
        owner, name = repo.split("/")
        art_path = DATA / "artifacts" / f"{owner}__{name}.json"
        if not art_path.exists():
            row["new_snippet"] = row.get("source_snippet", "")
            row["recheck"] = "0"
            n_unchanged += 1
            diag["no_artifact"] += 1
            continue

        art = json.loads(art_path.read_text(encoding="utf-8"))
        text = get_artifact_text(art, row.get("source_artifact", "readme"))
        new_snippet = find_snippet(text, row["object"])[:1200]

        old = (row.get("source_snippet") or "").strip()
        old_english = looks_like_english(old)
        new_english = looks_like_english(new_snippet)

        row["new_snippet"] = new_snippet
        if not old_english and new_english:
            row["recheck"] = "1"
            n_changed += 1
            diag["old_garbage_new_english"] += 1
        elif not old_english and not new_english:
            row["recheck"] = "1"          # be safe: flag anything we still can't read
            n_changed += 1
            diag["both_unreadable_FLAG"] += 1
        else:
            row["recheck"] = "0"
            n_unchanged += 1
            if old_english and new_english:
                diag["both_english"] += 1
            elif old_english and not new_english:
                diag["regression"] += 1   # shouldn't happen

    out_cols = ["triple_id", "repo", "predicate", "object", "source_artifact",
                "source_snippet", "new_snippet", "recheck", "label", "notes"]
    out_path = DATA / "annotations_to_do_v2.csv"
    with out_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=out_cols, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow(row)
    return n_changed, n_unchanged, diag


def main() -> None:
    completed = DATA / "annotations_to_do.csv"
    if not completed.exists():
        raise SystemExit(f"Missing {completed}; place your completed file there.")

    backup = DATA / "annotations_v1_backup.csv"
    if not backup.exists():
        shutil.copy(completed, backup)
        print(f"Step 0: backed up your completed file to {backup}\n")
    else:
        print(f"Step 0: backup already exists at {backup}, skipping\n")

    print("=" * 60)
    print("Step 1: decoding base64 READMEs in artifacts")
    print("=" * 60)
    n_fixed, n_ok, _ = step1_decode_artifacts()
    print(f"\nResult: decoded {n_fixed}, already-English {n_ok}, "
          f"total {n_fixed + n_ok} artifacts")

    print()
    print("=" * 60)
    print("Step 2: rebuilding annotation CSV with readable snippets")
    print("=" * 60)
    n_changed, n_unchanged, diag = step2_rebuild_annotations(completed)
    print()
    print("Per-row diagnostic counts:")
    for k, v in diag.most_common():
        print(f"  {k:30s} {v}")
    print()
    print(f"Total rows you need to re-check (recheck=1): {n_changed}")
    print(f"Total rows you can leave alone   (recheck=0): {n_unchanged}")
    print()
    print("Output: data/annotations_to_do_v2.csv")
    print()
    print("Next: open data/annotations_to_do_v2.csv, sort by 'recheck' desc,")
    print("      and update 'label' for the recheck=1 rows using 'new_snippet'.")


if __name__ == "__main__":
    main()
