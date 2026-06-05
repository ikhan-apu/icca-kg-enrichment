"""extract_claude.py
=====================
Mirror experiment.py's `extract_llm()` but uses Claude Haiku 4.5 instead of
Gemini Flash-Lite. Same prompts, same schema -> apples-to-apples comparison.

Output: data/claude_triples.jsonl
Then auto-links to Wikidata via experiment.link_entities(), producing
data/claude_triples_linked.jsonl.

Usage:  python extract_claude.py

Cost expectation: ~30 calls x (~5k input + ~1k output) tokens.
At Haiku 4.5 pricing this is well under USD $0.50 total.
"""
from __future__ import annotations
import json
import os
import time
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import requests

# Reuse the system prompt, few-shot examples and linker from experiment.py
import experiment   # noqa: E402

DATA_DIR        = Path("data")
CLAUDE_MODEL    = "claude-haiku-4-5"
CLAUDE_API_KEY  = os.environ.get("ANTHROPIC_API_KEY")
CLAUDE_API_URL  = "https://api.anthropic.com/v1/messages"
LLM_INPUT_CAP   = 8000
RPM_GAP         = 1.5      # Claude tier 1 allows 50 RPM; we go ~40 RPM to be safe

_last_call_t: float = 0.0


# Same schema as Gemini, expressed as an Anthropic tool definition
TOOL_DEFINITION = {
    "name": "submit_triples",
    "description": "Submit the extracted knowledge-graph triples from the GitHub repository artifacts.",
    "input_schema": {
        "type": "object",
        "properties": {
            "triples": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "subject":   {"type": "string"},
                        "predicate": {
                            "type": "string",
                            "enum": [
                                "usesLibrary", "dependsOn", "writtenInLanguage",
                                "implementsTask", "addressesDomain", "appliesMethod",
                                "usesDataset", "hasIssueAbout",
                            ],
                        },
                        "object": {"type": "string"},
                        "source": {"type": "string"},
                    },
                    "required": ["subject", "predicate", "object", "source"],
                },
            },
        },
        "required": ["triples"],
    },
}


def call_claude(user_msg: str) -> dict:
    """Call Claude Haiku 4.5 with tool-forced JSON output. Returns the parsed input dict."""
    global _last_call_t
    if not CLAUDE_API_KEY:
        raise RuntimeError(
            "ANTHROPIC_API_KEY missing. Set it in .env or as an environment variable."
        )

    elapsed = time.time() - _last_call_t
    if elapsed < RPM_GAP:
        time.sleep(RPM_GAP - elapsed)

    headers = {
        "x-api-key":         CLAUDE_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type":      "application/json",
    }
    payload = {
        "model":       CLAUDE_MODEL,
        "max_tokens":  4096,
        "temperature": 0,
        "system":      experiment.LLM_SYSTEM,
        "messages":    [{"role": "user", "content": user_msg}],
        "tools":       [TOOL_DEFINITION],
        "tool_choice": {"type": "tool", "name": "submit_triples"},
    }

    for attempt in range(5):
        r = requests.post(CLAUDE_API_URL, headers=headers, json=payload, timeout=120)
        _last_call_t = time.time()

        if r.status_code == 200:
            break

        # 429 = rate-limited; 529 = overloaded; 503 = unavailable -- all transient
        if r.status_code in (429, 503, 529):
            wait = min(600, 60 * (2 ** attempt))   # 60, 120, 240, 480, 600 (cap)
            print(f"\n  [{r.status_code}: sleeping {wait}s before retry {attempt + 1}/5]",
                  end=" ", flush=True)
            time.sleep(wait)
            continue

        # Other 5xx: shorter waits
        if 500 <= r.status_code < 600 and attempt < 4:
            wait = 30 * (attempt + 1)
            print(f"\n  [{r.status_code}: sleeping {wait}s before retry {attempt + 1}/5]",
                  end=" ", flush=True)
            time.sleep(wait)
            continue

        # 4xx (other than 429) are not retryable
        break

    r.raise_for_status()
    body = r.json()

    # The tool-use block contains the parsed structured input
    for block in body.get("content", []):
        if block.get("type") == "tool_use" and block.get("name") == "submit_triples":
            return block.get("input", {"triples": []})
    return {"triples": []}


def extract_claude() -> None:
    out_path   = DATA_DIR / "claude_triples.jsonl"
    debug_path = DATA_DIR / "failed_claude_responses.log"

    # Load existing results -- distinguish successful (>=1 triple) from failed (0 triples)
    existing: dict[str, dict] = {}
    if out_path.exists():
        for line in out_path.open():
            rec = json.loads(line)
            existing[rec["_repo"]] = rec
        n_ok   = sum(1 for r in existing.values() if r.get("triples"))
        n_fail = sum(1 for r in existing.values() if not r.get("triples"))
        if existing:
            print(f"Existing claude_triples.jsonl: {n_ok} succeeded, {n_fail} failed (will retry)")

    artifacts = sorted((DATA_DIR / "artifacts").glob("*.json"))
    to_process: list[tuple[Path, str]] = []
    for art_path in artifacts:
        full_name = art_path.stem.replace("__", "/")
        if full_name in existing and existing[full_name].get("triples"):
            continue   # already succeeded; skip
        to_process.append((art_path, full_name))

    print(f"Will process {len(to_process)} of {len(artifacts)} repos\n")

    results = {**existing}

    for i, (art_path, full_name) in enumerate(to_process, 1):
        art = json.loads(art_path.read_text(encoding="utf-8"))
        user_msg = experiment.FEW_SHOT_EXAMPLES + "\n\n" + json.dumps({
            "repo":        full_name,
            "description": art["repo"].get("description", ""),
            "readme":      art["readme"][:LLM_INPUT_CAP],
            "issues":      art["issues"],
            "manifests":   {k: v[:1500] for k, v in art["manifests"].items()},
        }, ensure_ascii=False)

        print(f"  [{i:2d}/{len(to_process)}] {full_name} ...", end=" ", flush=True)
        try:
            parsed = call_claude(user_msg)
            triples = parsed.get("triples", [])
            print(f"OK ({len(triples)} triples)")
            results[full_name] = {"_repo": full_name, "triples": triples}
        except Exception as e:
            with debug_path.open("a", encoding="utf-8") as df:
                df.write(f"=== {full_name} | error: {e} ===\n\n")
            print(f"FAILED: {e}")
            # Keep prior result (if any) rather than overwriting with empty
            if full_name not in results:
                results[full_name] = {"_repo": full_name, "triples": []}

    # Rewrite the file with all results in stable (artifact-file) order
    with out_path.open("w") as f:
        for art_path in artifacts:
            full_name = art_path.stem.replace("__", "/")
            if full_name in results:
                f.write(json.dumps(results[full_name]) + "\n")

    # Final summary
    final_ok   = sum(1 for r in results.values() if r.get("triples"))
    final_fail = sum(1 for r in results.values() if not r.get("triples"))
    print(f"\nFinal status: {final_ok} succeeded, {final_fail} still failed")
    if final_fail > 0:
        print("  (re-run this script to retry the still-failed repos)")


def main() -> None:
    print("=" * 60)
    print(f"Extraction with {CLAUDE_MODEL}")
    print("=" * 60)
    extract_claude()
    print()
    print("=" * 60)
    print("Linking Claude triples to Wikidata")
    print("=" * 60)
    experiment.link_entities("claude_triples.jsonl")
    print()
    print("Done. Outputs:")
    print("  data/claude_triples.jsonl")
    print("  data/claude_triples_linked.jsonl")


if __name__ == "__main__":
    main()
