"""fix_base64_and_rebuild_annotations_v3.py
============================================
Third attempt. The v2 detector was fooled because long base64 strings
randomly contain substrings like 'the' and 'and'; this version uses a much
simpler and more reliable test: real prose has many spaces; base64 has almost
none.

Idempotent. Safe to run multiple times. Run AFTER v2.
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
SPACE_RATIO_MIN = 0.05      # English ~0.15, base64 ~0.00


def looks_like_text(s: str | None) -> bool:
    """Real text has spaces. Base64 (even with newlines) has almost none."""
    if not s or len(s) < 30:
        return False
    s_clean = s.strip(". ")            # drop snippet truncation markers
    if len(s_clean) < 30:
        return False
    return s_clean.count(" ") / len(s_clean) >= SPACE_RATIO_MIN


def try_base64_decode(s: str) -> tuple[str, bool]:
    """If s is base64, decode and return (decoded_text, True)."""
    if not s or len(s) < 50:
        return s, False
    # Strip everything that isn't in the base64 alphabet
    clean = re.sub(r"[^A-Za-z0-9+/=]", "", s)
    if len(clean) < 50:
        return s, False
    clean += "=" * (-len(clean) % 4)
    try:
        decoded = base64.b64decode(clean).decode("utf-8", errors="replace")
    except Exception:
        return s, False
    # The decoded result should look like real text
    if looks_like_text(decoded):
        return decoded, True
    return s, False


def step1_decode_artifacts() -> tuple[int, int, int]:
    n_decoded = n_already_text = n_unknown = 0
    art_files = sorted((DATA / "artifacts").glob("*.json"))
    print(f"Found {len(art_files)} artifact files")
    for art_path in art_files:
        art = json.loads(art_path.read_text(encoding="utf-8"))
        readme = art.get("readme", "")
        if looks_like_text(readme):
            n_already_text += 1
            continue
        decoded, was = try_base64_decode(readme)
        if was:
            art["readme"] = decoded
            art_path.write_text(json.dumps(art, indent=2), encoding="utf-8")
            n_decoded += 1
            print(f"  decoded: {art_path.stem}  ({len(readme)} -> {len(decoded)} chars)")
        else:
            n_unknown += 1
            print(f"  could not decode: {art_path.stem}  "
                  f"(first 80 chars: {readme[:80]!r})")
    return n_decoded, n_already_text, n_unknown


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
        old_readable = looks_like_text(old)
        new_readable = looks_like_text(new_snippet)

        row["new_snippet"] = new_snippet
        if not old_readable and new_readable:
            row["recheck"] = "1"
            n_changed += 1
            diag["was_garbage_now_text_FLAG"] += 1
        elif not old_readable and not new_readable:
            row["recheck"] = "1"   # still unreadable -- flag for manual judgement
            n_changed += 1
            diag["still_unreadable_FLAG"] += 1
        else:
            row["recheck"] = "0"
            n_unchanged += 1
            if old_readable and new_readable:
                diag["both_text_OK"] += 1
            elif old_readable and not new_readable:
                diag["regression"] += 1

    out_cols = ["triple_id", "repo", "predicate", "object", "source_artifact",
                "source_snippet", "new_snippet", "recheck", "label", "notes"]
    out_path = DATA / "annotations_to_do_v2.csv"   # overwrite v2 output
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
    print("Step 1: decoding base64 READMEs (space-ratio detector)")
    print("=" * 60)
    n_dec, n_ok, n_unk = step1_decode_artifacts()
    print(f"\nDecoded: {n_dec}    Already-text: {n_ok}    Unknown: {n_unk}")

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


if __name__ == "__main__":
    main()
