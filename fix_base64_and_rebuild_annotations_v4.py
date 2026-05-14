"""fix_base64_and_rebuild_annotations_v4.py
============================================
Fourth attempt. The key insight: real prose has spaces, base64 doesn't.
After base64 decoding, the space ratio jumps. So: always TRY to decode,
and accept the decoded result iff its space ratio is meaningfully higher
than the input's.

Idempotent. Safe to run multiple times.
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
SNIPPET_RADIUS  = 200
SPACE_DELTA_MIN = 0.05      # decoded must have at least 5pp more spaces than input


def space_ratio(s: str) -> float:
    if not s:
        return 0.0
    return s.count(" ") / len(s)


def try_base64_decode(s: str) -> tuple[str, bool, str]:
    """Always try to decode. Accept iff space ratio jumps materially.

    Returns (text, was_decoded, reason).
    """
    if not s or len(s) < 50:
        return s, False, "too_short"

    # Strip everything that isn't in the base64 alphabet
    clean = re.sub(r"[^A-Za-z0-9+/=]", "", s)
    if len(clean) < 50:
        return s, False, "no_b64_chars"

    # Pad to multiple of 4
    clean += "=" * (-len(clean) % 4)

    try:
        decoded = base64.b64decode(clean).decode("utf-8", errors="replace")
    except Exception as e:
        return s, False, f"decode_error:{type(e).__name__}"

    input_sp  = space_ratio(s)
    output_sp = space_ratio(decoded)
    if output_sp - input_sp >= SPACE_DELTA_MIN:
        return decoded, True, f"OK (spaces {input_sp:.3f} -> {output_sp:.3f})"
    return s, False, f"no_space_jump (spaces {input_sp:.3f} -> {output_sp:.3f})"


def step1_decode_artifacts() -> tuple[int, int]:
    n_decoded = n_unchanged = 0
    art_files = sorted((DATA / "artifacts").glob("*.json"))
    print(f"Found {len(art_files)} artifact files")
    for art_path in art_files:
        art = json.loads(art_path.read_text(encoding="utf-8"))
        readme = art.get("readme", "")
        decoded, was, reason = try_base64_decode(readme)
        if was:
            art["readme"] = decoded
            art_path.write_text(json.dumps(art, indent=2), encoding="utf-8")
            n_decoded += 1
            print(f"  DECODED:   {art_path.stem:60s} ({len(readme)} -> {len(decoded)} chars)")
        else:
            n_unchanged += 1
            print(f"  unchanged: {art_path.stem:60s} {reason}")
    return n_decoded, n_unchanged


def looks_like_text_for_recheck(s: str | None) -> bool:
    """Loose check: does this snippet have enough spaces to be useful for a human?"""
    if not s or len(s) < 30:
        return False
    s_clean = s.strip(". ")
    if len(s_clean) < 30:
        return False
    return s_clean.count(" ") / len(s_clean) >= 0.05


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
        row["new_snippet"] = new_snippet

        old_readable = looks_like_text_for_recheck(old)
        new_readable = looks_like_text_for_recheck(new_snippet)

        # Flag if (a) the snippet now reveals readable context, or
        # (b) old was unreadable, or (c) snippet content changed materially.
        if not old_readable and new_readable:
            row["recheck"] = "1"
            n_changed += 1
            diag["was_garbage_now_text"] += 1
        elif not old_readable and not new_readable:
            row["recheck"] = "1"   # still can't read it -- flag for manual judgement
            n_changed += 1
            diag["still_unreadable"] += 1
        elif old != new_snippet:
            row["recheck"] = "1"
            n_changed += 1
            diag["snippet_changed"] += 1
        else:
            row["recheck"] = "0"
            n_unchanged += 1
            diag["unchanged"] += 1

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
    print("Step 1: decoding base64 READMEs (space-jump detector)")
    print("=" * 60)
    n_dec, n_unc = step1_decode_artifacts()
    print(f"\nDecoded: {n_dec}    Unchanged: {n_unc}    Total: {n_dec + n_unc}")

    print()
    print("=" * 60)
    print("Step 2: rebuilding annotation CSV with readable snippets")
    print("=" * 60)
    n_changed, n_unchanged, diag = step2_rebuild_annotations(completed)
    print("\nPer-row diagnostic counts:")
    for k, v in diag.most_common():
        print(f"  {k:25s} {v}")
    print()
    print(f"Total rows you need to re-check (recheck=1): {n_changed}")
    print(f"Total rows you can leave alone   (recheck=0): {n_unchanged}")
    print()
    print("Output: data/annotations_to_do_v2.csv")


if __name__ == "__main__":
    main()
