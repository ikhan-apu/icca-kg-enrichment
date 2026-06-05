"""relink_to_wikidata.py
=========================
Re-link extractor triples to Wikidata. Replaces the broken linker in
experiment.py. Robust to 429 throttling via exponential backoff and a
persistent on-disk cache (data/wikidata_cache.json) that lets you re-run
the script as many times as needed.

Inputs (in data/):
  llm_triples.jsonl, claude_triples.jsonl, baseline_triples.jsonl

Outputs (overwrite):
  llm_triples_linked.jsonl, claude_triples_linked.jsonl,
  baseline_triples_linked.jsonl

Also writes/reads: data/wikidata_cache.json (resumable)

Usage:  python relink_to_wikidata.py
Runtime: 8-15 minutes typically. Safe to Ctrl-C and re-run -- the cache
means you never re-fetch a successful lookup.
"""
from __future__ import annotations
import json
import time
from pathlib import Path

import requests

DATA            = Path("data")
CACHE_PATH      = DATA / "wikidata_cache.json"
WIKIDATA_API    = "https://www.wikidata.org/w/api.php"
BASE_RATE_SEC   = 0.4
USER_AGENT      = "ICCA-KG-Enrichment-Study/1.0 (research; via GitHub)"
MAX_RETRIES     = 5
CHECKPOINT_N    = 50


def load_cache() -> dict:
    if CACHE_PATH.exists():
        try:
            return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_cache(cache: dict) -> None:
    CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")


def link_to_wikidata(term: str, cache: dict) -> tuple:
    if not term or not term.strip():
        return (None, None)
    key = term.strip().lower()
    if key in cache:
        v = cache[key]
        return tuple(v) if isinstance(v, list) else v

    for attempt in range(MAX_RETRIES):
        time.sleep(BASE_RATE_SEC)
        try:
            r = requests.get(WIKIDATA_API, params={
                "action":   "wbsearchentities",
                "search":   term,
                "language": "en",
                "format":   "json",
                "type":     "item",
                "limit":    3,
            }, timeout=30, headers={"User-Agent": USER_AGENT})
        except Exception as e:
            print(f"  [network error '{term}' attempt {attempt+1}/{MAX_RETRIES}: {type(e).__name__}]")
            time.sleep(15 * (attempt + 1))
            continue

        if r.status_code == 429:
            wait = 30 * (2 ** attempt)
            print(f"  [429 '{term}'; backing off {wait}s, attempt {attempt+1}/{MAX_RETRIES}]")
            time.sleep(wait)
            continue

        if r.status_code != 200:
            print(f"  [HTTP {r.status_code} for '{term}']")
            return (None, None)

        try:
            hits = r.json().get("search", [])
        except Exception:
            return (None, None)

        if not hits:
            cache[key] = [None, None]
            return (None, None)

        top = hits[0]
        qid = top["id"]
        label_lower = top.get("label", "").lower()
        score = 1.0 if label_lower == key else 0.7
        cache[key] = [qid, score]
        return (qid, score)

    print(f"  [giving up on '{term}' after {MAX_RETRIES} attempts]")
    return (None, None)


def relink_file(in_name: str, out_name: str, cache: dict) -> tuple:
    in_path  = DATA / in_name
    out_path = DATA / out_name
    if not in_path.exists():
        print(f"  SKIP: {in_path} does not exist")
        return (0, 0)

    records = [json.loads(line) for line in in_path.open()]
    total = sum(len(r.get("triples", [])) for r in records)
    print(f"\n  Processing {in_name}  ({len(records)} repos, {total} triples)...")

    linked = n_done = 0
    for i, rec in enumerate(records, 1):
        for t in rec.get("triples", []):
            qid, score = link_to_wikidata(t["object"], cache)
            t["object_qid"] = qid
            t["object_link_score"] = score
            if qid is not None:
                linked += 1
            n_done += 1
            if n_done % CHECKPOINT_N == 0:
                save_cache(cache)
        if i % 5 == 0 or i == len(records):
            print(f"    {i}/{len(records)} repos | cache={len(cache)} | linked={linked}/{n_done}")

    with out_path.open("w") as f:
        for rec in records:
            f.write(json.dumps(rec) + "\n")

    pct = (100 * linked / total) if total else 0
    print(f"  -> {linked}/{total} ({pct:.1f}%) -> {out_path}")
    return (linked, total)


def main() -> None:
    print("=" * 60)
    print("Re-linking triples to Wikidata (robust version)")
    print(f"  Rate: {BASE_RATE_SEC}s per request (~{1/BASE_RATE_SEC:.1f} req/sec)")
    print(f"  Backoff: exponential on 429 (30s, 60s, 120s, 240s, 480s)")
    print(f"  Cache: {CACHE_PATH}  (resumable)")
    print("=" * 60)

    cache = load_cache()
    print(f"Loaded cache: {len(cache)} entries\n")

    l1 = l2 = l3 = t1 = t2 = t3 = 0
    try:
        l1, t1 = relink_file("llm_triples.jsonl",      "llm_triples_linked.jsonl",      cache)
        l2, t2 = relink_file("claude_triples.jsonl",   "claude_triples_linked.jsonl",   cache)
        l3, t3 = relink_file("baseline_triples.jsonl", "baseline_triples_linked.jsonl", cache)
    except KeyboardInterrupt:
        print("\n[interrupted -- saving cache before exit]")
    finally:
        save_cache(cache)
        print(f"\nFinal cache size: {len(cache)} entries  (saved to {CACHE_PATH})")

    total_l = l1 + l2 + l3
    total_t = t1 + t2 + t3
    if total_t:
        print(f"\nOverall linking rate: {total_l}/{total_t} = {100*total_l/total_t:.1f}%")
    print("\nNext: python run_final_evaluation.py")


if __name__ == "__main__":
    main()
