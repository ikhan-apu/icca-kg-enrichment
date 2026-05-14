"""refetch_problematic_artifacts.py
====================================
Self-contained script. Re-fetches READMEs as RAW TEXT (not the buggy
base64-in-JSON form) for the 7 artifacts that v4 couldn't decode.

Does not depend on experiment.py being any particular version.
No LLM quota is used -- this only hits the GitHub REST API (free, 5000/h).

Usage: python refetch_problematic_artifacts.py
"""
from __future__ import annotations
import json
import os
import sys
from pathlib import Path

# Load .env so GITHUB_TOKEN is available
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import requests

DATA = Path("data")

# The 7 artifacts that came back as 'decode_error: Error' in v4
PROBLEMATIC = [
    "apache/airflow",
    "binhnguyennus/awesome-scalability",
    "Developer-Y/cs-video-courses",
    "keras-team/keras",
    "microsoft/qlib",
    "mlabonne/llm-course",
    "ultralytics/yolov5",
]


def main() -> None:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        sys.exit("ERROR: GITHUB_TOKEN missing. Make sure .env is in the project root "
                 "and contains GITHUB_TOKEN=ghp_...")

    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.raw",   # ask for plain text!
    }

    success = 0
    failures: list[str] = []
    for repo in PROBLEMATIC:
        owner, name = repo.split("/")
        art_path = DATA / "artifacts" / f"{owner}__{name}.json"
        if not art_path.exists():
            print(f"  SKIP {repo}: artifact file missing at {art_path}")
            failures.append(repo)
            continue

        print(f"  fetching {repo} ...", end=" ", flush=True)
        try:
            r = requests.get(
                f"https://api.github.com/repos/{owner}/{name}/readme",
                headers=headers,
                timeout=30,
            )
            r.raise_for_status()
            readme = r.text   # raw text (NOT r.json())
        except Exception as e:
            print(f"FAILED: {e}")
            failures.append(repo)
            continue

        # Replace ONLY the readme field; leave issues/manifests alone
        art = json.loads(art_path.read_text(encoding="utf-8"))
        old_len = len(art.get("readme", ""))
        art["readme"] = readme[:50000]
        art_path.write_text(json.dumps(art, indent=2), encoding="utf-8")
        print(f"OK  ({old_len} chars -> {len(readme)} chars)")
        success += 1

    print()
    print(f"Re-fetched: {success}/{len(PROBLEMATIC)}")
    if failures:
        print(f"Failed: {failures}")
    else:
        print("All problematic artifacts are now in plain-text form.")
    print()
    print("Next step:")
    print("  python fix_base64_and_rebuild_annotations_v4.py")
    print("  (you should see 'still_unreadable' drop to near 0)")


if __name__ == "__main__":
    main()
