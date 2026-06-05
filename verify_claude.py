"""verify_claude.py
====================
Print a summary of data/claude_triples.jsonl: how many repos, how many
succeeded, how many triples total, and any still-empty repos.

Usage:  python verify_claude.py
"""
import json
from pathlib import Path

path = Path("data/claude_triples.jsonl")
if not path.exists():
    raise SystemExit(f"{path} does not exist. Run extract_claude.py first.")

rows = [json.loads(line) for line in path.open()]
ok      = [r for r in rows if r.get("triples")]
empty   = [r for r in rows if not r.get("triples")]
total_t = sum(len(r["triples"]) for r in rows)

print(f"Total repos in file: {len(rows)}")
print(f"  succeeded (>=1 triple): {len(ok)}")
print(f"  empty (failed):         {len(empty)}")
print(f"Total triples extracted: {total_t}")

if empty:
    print()
    print("Repos still needing extraction:")
    for r in empty:
        print(f"  - {r['_repo']}")
    print()
    print("Run `python extract_claude.py` again to retry the still-empty ones.")
else:
    print()
    print("All repos succeeded. Ready for build_annotation_csv_expansion.py.")
