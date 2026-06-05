"""
Statement-level novelty audit for ICCA 2026 paper.

Samples 30 LLM-extracted-and-correct triples (15 Claude + 15 Gemini), stratified
across relations where possible. For each sampled triple, classifies novelty:

  STATEMENT-NOVEL: subject and object link to Wikidata QIDs, predicate maps to a
                   Wikidata property, but the statement (subject, property, object)
                   does NOT exist in Wikidata.
  STATEMENT-KNOWN: as above, but the statement DOES exist.
  PROPERTY-NOVEL:  predicate has no direct Wikidata property; Wikidata literally
                   cannot represent this claim. By construction novel.
  LEXICAL-NOVEL:   object failed to link to a Wikidata QID in the original
                   pipeline. Already counted in Table 4's "novelty rate".

The point: GPT review §11 asked us to upgrade "candidate lexical novelty" into
something stronger. This audit does that on a sample.

Run from the icca-kg-enrichment project root with internet access.
"""

import json
import random
import time
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

# ---------- CONFIG ----------
SEED = 42
N_PER_EXTRACTOR = 15  # 15 Claude + 15 Gemini = 30 total
WIKIDATA_USER_AGENT = "ICCA2026-NoveltyAudit/1.0 (academic research)"
REQUEST_DELAY_SEC = 1.0  # be polite to Wikidata
DATA_DIR = Path("data")
OUTPUT_PATH = DATA_DIR / "novelty_audit.json"

# Map our 8 predicates → Wikidata properties (where one exists).
# None = no direct equivalent; statement is property-novel by construction.
PREDICATE_TO_WIKIDATA = {
    "dependsOn":         "P1547",   # depends on software
    "writtenInLanguage": "P277",    # programming language
    "usesLibrary":       "P1547",   # treat as depends on software (closest)
    "addressesDomain":   "P921",    # main subject (loose semantic match)
    "implementsTask":    None,      # no clean equivalent
    "appliesMethod":     None,
    "usesDataset":       None,
    "hasIssueAbout":     None,
}

# ---------- LOAD DATA ----------
def load_jsonl(path):
    rows = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows

print("Loading data...")
gold = load_jsonl(DATA_DIR / "gold_standard.jsonl")
# Build a lookup: (extractor, subject, predicate, object) -> label_correct
label_lookup = {}
for r in gold:
    key = (r["extractor"], r["subject"], r["predicate"], r["object"])
    label_lookup[key] = r["label_correct"]
print(f"  Gold standard: {len(gold)} rows")

# Linked files: these have subject_qid, object_qid, predicate.
# Path may differ in your repo: adjust if needed.
linked_paths = {
    "llm":      DATA_DIR / "llm_triples_linked.jsonl",       # Gemini
    "claude":   DATA_DIR / "claude_triples_linked.jsonl",
}

linked = {}
for ext, path in linked_paths.items():
    if not path.exists():
        raise FileNotFoundError(
            f"Cannot find {path}. Edit linked_paths in the script if your linked "
            "files are named differently."
        )
    linked[ext] = load_jsonl(path)
    print(f"  {ext} linked: {len(linked[ext])} rows")

# ---------- BUILD CANDIDATE POOL ----------
# For each extractor: triples that are (a) labeled correct in gold AND (b) have
# a subject_qid in the linked output. Object_qid may be missing -> LEX-NOVEL.
def get_field(row, names):
    """Return first non-empty value among possible field names."""
    for n in names:
        if n in row and row[n]:
            return row[n]
    return None

def normalize_qid(value):
    """Accept either 'Q12345' or a Wikidata URL and return the bare QID."""
    if not value:
        return None
    if isinstance(value, str):
        if value.startswith("Q") and value[1:].isdigit():
            return value
        if "/entity/Q" in value:
            qid = value.rsplit("/", 1)[-1]
            if qid.startswith("Q") and qid[1:].isdigit():
                return qid
    return None

def wikidata_search(query, limit=1):
    """Use Wikidata wbsearchentities API to resolve a name to a QID. Returns the
    top hit's QID or None. Lightweight and used only ~30 times (one per repo)."""
    params = urllib.parse.urlencode({
        "action": "wbsearchentities",
        "search": query,
        "language": "en",
        "format": "json",
        "limit": limit,
        "type": "item",
    })
    url = f"https://www.wikidata.org/w/api.php?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": WIKIDATA_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        hits = data.get("search", [])
        return hits[0]["id"] if hits else None
    except Exception as e:
        print(f"    Warning: subject search failed for '{query}': {e}")
        return None

def resolve_subject_qid(repo_full_name, cache):
    """Resolve a GitHub 'owner/name' repo to a Wikidata QID via search.
    Tries the repo name first (after slash), falls back to the full owner/name."""
    if repo_full_name in cache:
        return cache[repo_full_name]
    repo_name = repo_full_name.split("/")[-1] if "/" in repo_full_name else repo_full_name
    qid = wikidata_search(repo_name)
    time.sleep(REQUEST_DELAY_SEC)
    if not qid:
        qid = wikidata_search(repo_full_name)
        time.sleep(REQUEST_DELAY_SEC)
    cache[repo_full_name] = qid
    return qid

# Sanity check: print a sample row so the user can verify the schema.
print("\nSample row from each linked file:")
for ext, rows in linked.items():
    if rows:
        snippet = json.dumps(rows[0], default=str)[:300]
        print(f"  {ext}: {snippet}...")

# Flatten the nested per-repo structure into one record per triple, then keep
# only those that are labeled correct in the gold standard.
print("\nFlattening nested linked structure...")
candidates = {"llm": [], "claude": []}
for ext, repo_rows in linked.items():
    for repo_row in repo_rows:
        repo = repo_row.get("_repo") or repo_row.get("repo") or repo_row.get("subject")
        triples = repo_row.get("triples", [])
        for t in triples:
            subj = t.get("subject") or repo
            pred = t.get("predicate")
            obj = t.get("object")
            if not (subj and pred and obj):
                continue
            key = (ext, subj, pred, obj)
            if not label_lookup.get(key, False):
                continue
            obj_qid = normalize_qid(get_field(t, ["object_qid", "obj_qid",
                                                  "object_wikidata", "object_id"]))
            candidates[ext].append({
                "extractor": ext,
                "subject": subj,
                "predicate": pred,
                "object": obj,
                "subject_qid": None,   # resolved later (only for sampled triples)
                "object_qid": obj_qid,
            })

print(f"\nCandidate pool (correct triples):")
for ext, rows in candidates.items():
    with_obj_qid = sum(1 for r in rows if r["object_qid"])
    print(f"  {ext}: {len(rows)} candidates  ({with_obj_qid} with object_qid)")
    if len(rows) == 0:
        print(f"  WARNING: no correct triples found in {ext} after flattening.")

# ---------- STRATIFIED SAMPLING ----------
# Within each extractor, stratify by relation (proportionally where possible).
random.seed(SEED)

def stratified_sample(pool, n):
    """Stratify by predicate. Take ceil(n * rel_share) per relation, then trim/pad."""
    by_rel = defaultdict(list)
    for r in pool:
        by_rel[r["predicate"]].append(r)
    total = len(pool)
    if total == 0:
        return []
    out = []
    for rel, rows in by_rel.items():
        random.shuffle(rows)
        share = len(rows) / total
        k = max(1, round(n * share)) if rows else 0
        k = min(k, len(rows))
        out.extend(rows[:k])
    # Adjust to exactly n
    if len(out) > n:
        random.shuffle(out)
        out = out[:n]
    elif len(out) < n:
        remaining = [r for r in pool if r not in out]
        random.shuffle(remaining)
        out.extend(remaining[:n - len(out)])
    return out

sample = []
for ext in ["claude", "llm"]:
    s = stratified_sample(candidates[ext], N_PER_EXTRACTOR)
    print(f"  Sampled {len(s)} from {ext}")
    sample.extend(s)

print(f"\nTotal sample: {len(sample)} triples")
print("Relation distribution in sample:")
rel_counts = defaultdict(lambda: defaultdict(int))
for s in sample:
    rel_counts[s["extractor"]][s["predicate"]] += 1
for ext in ["claude", "llm"]:
    print(f"  {ext}: {dict(rel_counts[ext])}")

# ---------- WIKIDATA CHECK ----------
# For each sampled triple, classify novelty.
def fetch_wikidata_entity(qid):
    """Fetch entity JSON from Wikidata REST API. Returns claims dict or None."""
    url = f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json"
    req = urllib.request.Request(url, headers={"User-Agent": WIKIDATA_USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        entities = data.get("entities", {})
        if qid not in entities:
            return None
        return entities[qid].get("claims", {})
    except Exception as e:
        print(f"    Warning: failed to fetch {qid}: {e}")
        return None

def statement_exists(claims, property_id, target_qid):
    """Check if claims has a statement with the given property and target QID value."""
    if not claims or property_id not in claims:
        return False
    for st in claims[property_id]:
        mainsnak = st.get("mainsnak", {})
        if mainsnak.get("snaktype") != "value":
            continue
        datavalue = mainsnak.get("datavalue", {})
        value = datavalue.get("value", {})
        # Wikidata item references look like {"id": "Q42", ...} or {"entity-type": "item", "id": "Q42"}
        if isinstance(value, dict) and value.get("id") == target_qid:
            return True
        # Strings (e.g., for some properties) — won't match a QID; skip
    return False

print("\nChecking Wikidata for each sampled triple...")
results = []
entity_cache = {}        # subject QID -> claims dict
subject_qid_cache = {}   # repo full name -> resolved QID (or None)

for i, item in enumerate(sample, 1):
    print(f"  [{i}/{len(sample)}] {item['extractor']:7s} {item['predicate']:18s} "
          f"{(item['subject'] or '')[:30]:30s} -> {(item['object'] or '')[:30]}")
    pred = item["predicate"]
    obj_qid = item["object_qid"]
    wd_prop = PREDICATE_TO_WIKIDATA.get(pred)

    classification = None
    statement_found = None
    subj_qid = None

    if wd_prop is None:
        # No Wikidata property exists for this predicate
        classification = "PROPERTY-NOVEL"
    elif not obj_qid:
        # Object did not link to Wikidata
        classification = "LEXICAL-NOVEL"
    else:
        # Resolve subject QID via Wikidata search (cached per repo)
        subj_qid = resolve_subject_qid(item["subject"], subject_qid_cache)
        if not subj_qid:
            classification = "UNRESOLVED"
        else:
            if subj_qid not in entity_cache:
                entity_cache[subj_qid] = fetch_wikidata_entity(subj_qid)
                time.sleep(REQUEST_DELAY_SEC)
            claims = entity_cache[subj_qid]
            if claims is None:
                classification = "UNRESOLVED"
            else:
                statement_found = statement_exists(claims, wd_prop, obj_qid)
                classification = "STATEMENT-KNOWN" if statement_found else "STATEMENT-NOVEL"

    item_result = dict(item)
    item_result["subject_qid"] = subj_qid
    item_result["wd_property"] = wd_prop
    item_result["classification"] = classification
    item_result["statement_found"] = statement_found
    results.append(item_result)

# ---------- AGGREGATE ----------
print("\n" + "=" * 60)
print("Audit summary")
print("=" * 60)
agg = defaultdict(lambda: defaultdict(int))
for r in results:
    agg[r["extractor"]][r["classification"]] += 1
    agg["TOTAL"][r["classification"]] += 1

for ext in ["claude", "llm", "TOTAL"]:
    counts = agg[ext]
    n = sum(counts.values())
    print(f"\n{ext} (n={n}):")
    for cls in ["STATEMENT-NOVEL", "STATEMENT-KNOWN", "PROPERTY-NOVEL",
                 "LEXICAL-NOVEL", "UNRESOLVED"]:
        c = counts.get(cls, 0)
        pct = 100 * c / n if n else 0
        print(f"  {cls:18s}  {c:3d}  ({pct:.0f}%)")

# Headline number: total novel = STATEMENT-NOVEL + PROPERTY-NOVEL + LEXICAL-NOVEL
print("\n" + "-" * 60)
for ext in ["claude", "llm", "TOTAL"]:
    counts = agg[ext]
    n = sum(counts.values())
    novel = counts.get("STATEMENT-NOVEL", 0) + counts.get("PROPERTY-NOVEL", 0) + counts.get("LEXICAL-NOVEL", 0)
    known = counts.get("STATEMENT-KNOWN", 0)
    pct = 100 * novel / n if n else 0
    print(f"{ext}: {novel}/{n} triples novel ({pct:.0f}%)")

# ---------- SAVE ----------
output = {
    "config": {
        "seed": SEED,
        "n_per_extractor": N_PER_EXTRACTOR,
        "predicate_to_wikidata": PREDICATE_TO_WIKIDATA,
    },
    "per_triple": results,
    "aggregate": {ext: dict(counts) for ext, counts in agg.items()},
}
with open(OUTPUT_PATH, "w") as f:
    json.dump(output, f, indent=2)
print(f"\nWrote {OUTPUT_PATH}")
