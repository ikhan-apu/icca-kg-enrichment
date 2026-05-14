"""
ICCA 2026 paper -- experiment pipeline
=======================================
End-to-end pipeline for KG enrichment from GitHub repositories.

Stages (each resumable):
    1. sample_repos()      -> data/repos.json
    2. fetch_artifacts()   -> data/artifacts/<owner>__<name>.json
    3. extract_llm()       -> data/llm_triples.jsonl
    4. extract_baseline()  -> data/baseline_triples.jsonl
    5. link_entities()     -> data/*_linked.jsonl
    6. evaluate()          -> data/eval_report.json

Run a single stage:    python experiment.py sample
Run everything:        python experiment.py all

Credentials are read from environment variables OR a local .env file:
    GITHUB_TOKEN=ghp_...
    GEMINI_API_KEY=AIzaSy...
"""

from __future__ import annotations
import json
import os
import re
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Iterable

# Load .env if present (so VS Code's Run button and any terminal pick up
# the keys automatically without manual `export` / `setx` commands).
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

import requests
from rapidfuzz import fuzz
from SPARQLWrapper import SPARQLWrapper, JSON
from tqdm import tqdm

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
DATA_DIR = Path("data")
DATA_DIR.mkdir(exist_ok=True)
(DATA_DIR / "artifacts").mkdir(exist_ok=True)

GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN")  # required
LLM_API_KEY  = os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY")

N_REPOS         = 30
MIN_STARS       = 1000
MIN_README_CHAR = 500
TOPICS          = ["machine-learning", "deep-learning"]
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
LEV_THRESHOLD   = 85           # 0-100 rapidfuzz ratio
ISSUE_BODY_CAP  = 2000         # chars
LLM_INPUT_CAP   = 8000         # chars

RELATIONS = [
    "usesLibrary", "dependsOn", "writtenInLanguage", "implementsTask",
    "addressesDomain", "appliesMethod", "usesDataset", "hasIssueAbout",
]


@dataclass
class Triple:
    subject: str            # repository full_name, e.g. "huggingface/transformers"
    predicate: str          # one of RELATIONS
    object: str             # raw extracted string (pre-linking)
    source_artifact: str    # "readme" | "issue:<id>" | "manifest:<filename>"
    extractor: str          # "llm" | "baseline"


# ---------------------------------------------------------------------------
# Stage 1: Sample repositories
# ---------------------------------------------------------------------------
def sample_repos() -> list[dict[str, Any]]:
    """Pull top-N starred repos matching the topic filter; dedupe and persist."""
    out_path = DATA_DIR / "repos.json"
    if out_path.exists():
        return json.loads(out_path.read_text())

    headers = {"Authorization": f"token {GITHUB_TOKEN}"} if GITHUB_TOKEN else {}
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()

    for topic in TOPICS:
        page = 1
        while len(selected) < N_REPOS * 3 and page <= 5:
            r = requests.get(
                "https://api.github.com/search/repositories",
                params={
                    "q": f"topic:{topic} stars:>{MIN_STARS} archived:false",
                    "sort": "stars",
                    "order": "desc",
                    "per_page": 50,
                    "page": page,
                },
                headers=headers,
                timeout=20,
            )
            r.raise_for_status()
            for item in r.json().get("items", []):
                if item["fork"] or item["full_name"] in seen:
                    continue
                seen.add(item["full_name"])
                selected.append({
                    "full_name":      item["full_name"],
                    "description":    item.get("description") or "",
                    "stars":          item["stargazers_count"],
                    "default_branch": item["default_branch"],
                    "language":       item.get("language"),
                    "topics":         item.get("topics", []),
                })
            page += 1
            time.sleep(1.0)   # be nice to the API

    selected = selected[:N_REPOS]
    out_path.write_text(json.dumps(selected, indent=2))
    return selected


# ---------------------------------------------------------------------------
# Stage 2: Fetch artifacts (README, issues, manifests)
# ---------------------------------------------------------------------------
def _gh_get(url: str, headers: dict | None = None, **params) -> Any:
    """GitHub API GET. Accept defaults to JSON; callers can override.

    NOTE: the README endpoint returns base64-encoded content in JSON mode.
    For raw text, pass headers={"Accept": "application/vnd.github.raw"}.
    """
    h = {"Accept": "application/vnd.github+json"}
    if GITHUB_TOKEN:
        h["Authorization"] = f"token {GITHUB_TOKEN}"
    if headers:
        h.update(headers)
    r = requests.get(url, headers=h, params=params, timeout=20)
    r.raise_for_status()
    # If we asked for raw and got back something non-JSON, return as text.
    if h.get("Accept", "").endswith("raw"):
        return r.text
    return r.json()


def fetch_artifacts(repos: list[dict[str, Any]]) -> None:
    for repo in tqdm(repos, desc="fetching artifacts"):
        owner, name = repo["full_name"].split("/")
        out_path = DATA_DIR / "artifacts" / f"{owner}__{name}.json"
        if out_path.exists():
            continue

        # README via the raw endpoint — returns decoded text directly
        try:
            readme = _gh_get(
                f"https://api.github.com/repos/{owner}/{name}/readme",
                headers={"Accept": "application/vnd.github.raw"},
            )
            if not isinstance(readme, str):
                # Defensive: if the API gave us JSON anyway, decode base64
                import base64
                readme = base64.b64decode(readme.get("content", "")).decode(
                    "utf-8", errors="replace"
                )
        except Exception:
            readme = ""

        # Top-5 closed issues
        try:
            issues = _gh_get(
                f"https://api.github.com/repos/{owner}/{name}/issues",
                state="closed", per_page=5, sort="updated",
            )
            issues = [
                {"number": i["number"], "title": i["title"],
                 "body": (i.get("body") or "")[:ISSUE_BODY_CAP]}
                for i in issues if "pull_request" not in i
            ]
        except Exception:
            issues = []

        # Manifests
        manifests = {}
        for fname in ("requirements.txt", "pyproject.toml", "package.json"):
            try:
                m = _gh_get(f"https://api.github.com/repos/{owner}/{name}/contents/{fname}")
                if isinstance(m, dict) and m.get("content"):
                    import base64
                    manifests[fname] = base64.b64decode(m["content"]).decode("utf-8", errors="replace")
            except Exception:
                pass

        out_path.write_text(json.dumps({
            "repo": repo,
            "readme": readme[:50000],  # cap
            "issues": issues,
            "manifests": manifests,
        }, indent=2))
        time.sleep(0.5)


# ---------------------------------------------------------------------------
# Stage 3: LLM extraction
# ---------------------------------------------------------------------------
LLM_SYSTEM = """You extract knowledge-graph triples from GitHub repository artifacts.
Emit JSON only. Schema:

{
  "triples": [
    {"subject": "<owner/name>", "predicate": "<one of: usesLibrary, dependsOn,
       writtenInLanguage, implementsTask, addressesDomain, appliesMethod,
       usesDataset, hasIssueAbout>",
     "object": "<short canonical string>",
     "source": "readme" | "issue:<n>" | "manifest:<filename>"}
  ]
}

Rules:
- 'dependsOn' ONLY from manifest entries with explicit version constraints.
- 'usesLibrary' for libraries imported or referenced in narrative text.
- Abstain (do not emit) when the artifact does not clearly support the claim.
- Use lowercase canonical names (e.g., 'pytorch' not 'PyTorch') for objects.
"""

FEW_SHOT_EXAMPLES = """\
EXAMPLE 1
Repo: example/seg-net
README: "seg-net is a PyTorch implementation of semantic segmentation on Cityscapes."
Manifest requirements.txt: "torch>=2.0\\nnumpy"
Output:
{"triples":[
 {"subject":"example/seg-net","predicate":"usesLibrary","object":"pytorch","source":"readme"},
 {"subject":"example/seg-net","predicate":"writtenInLanguage","object":"python","source":"manifest:requirements.txt"},
 {"subject":"example/seg-net","predicate":"dependsOn","object":"torch","source":"manifest:requirements.txt"},
 {"subject":"example/seg-net","predicate":"implementsTask","object":"semantic segmentation","source":"readme"},
 {"subject":"example/seg-net","predicate":"usesDataset","object":"cityscapes","source":"readme"}
]}
"""


GEMINI_MODEL    = "gemini-2.5-flash-lite"   # higher free-tier RPD than 'flash' (1000 vs ~250)
GEMINI_API_KEY  = os.environ.get("GEMINI_API_KEY")
GEMINI_RPM_GAP  = 4.5   # ~13 RPM; safely under the 15-RPM cap for flash-lite

# Strict response schema -- with this set, Gemini guarantees valid JSON.
# Without it, the free-tier model occasionally drops commas on long outputs.
RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "triples": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "subject":   {"type": "STRING"},
                    "predicate": {
                        "type": "STRING",
                        "enum": [
                            "usesLibrary", "dependsOn", "writtenInLanguage",
                            "implementsTask", "addressesDomain", "appliesMethod",
                            "usesDataset", "hasIssueAbout",
                        ],
                    },
                    "object":    {"type": "STRING"},
                    "source":    {"type": "STRING"},
                },
                "required": ["subject", "predicate", "object", "source"],
            },
        },
    },
    "required": ["triples"],
}

# Module-level state for rate limiting
_last_call_t: float = 0.0


def _call_llm(prompt: str) -> str:
    """Call Gemini Flash-Lite via REST with strict schema-constrained JSON output.

    Free tier (as of 2026-05): 15 RPM, ~1000 RPD, 1M TPM for flash-lite.
    The gap below keeps us under the per-minute cap. We retry once on 429.
    If you exhaust the daily quota, the only fixes are:
        (a) wait until midnight Pacific Time for the daily reset, OR
        (b) switch GEMINI_MODEL to a paid-tier configuration.
    """
    global _last_call_t
    if not GEMINI_API_KEY:
        raise RuntimeError("Set the GEMINI_API_KEY environment variable.")

    # Naive rate limiter
    elapsed = time.time() - _last_call_t
    if elapsed < GEMINI_RPM_GAP:
        time.sleep(GEMINI_RPM_GAP - elapsed)

    url = (f"https://generativelanguage.googleapis.com/v1beta/"
           f"models/{GEMINI_MODEL}:generateContent?key={GEMINI_API_KEY}")
    payload = {
        "system_instruction": {"parts": [{"text": LLM_SYSTEM}]},
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseSchema": RESPONSE_SCHEMA,
            "maxOutputTokens": 8192,
        },
    }

    # Try up to 3 times with exponential backoff on 429
    for attempt in (0, 1, 2):
        r = requests.post(url, json=payload, timeout=120)
        _last_call_t = time.time()
        if r.status_code == 429:
            if attempt == 2:
                # Surface as an HTTP error so the caller logs it.
                # NOTE: if this happens on every call, your daily quota is gone.
                # Wait until midnight Pacific, or upgrade to paid tier.
                r.raise_for_status()
            wait = 60 * (2 ** attempt)   # 60s, 120s, 240s
            print(f"  [429 rate-limited; sleeping {wait}s "
                  f"(attempt {attempt + 1}/3 — if every call fails, "
                  f"daily quota may be exhausted)]")
            time.sleep(wait)
            continue
        break

    r.raise_for_status()
    body = r.json()
    try:
        return body["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError) as e:
        # most common cause: safety blocked; return empty so the row is logged
        print(f"  [unexpected response shape: {e}; body={body}]")
        return "{}"


def extract_llm() -> None:
    out_path   = DATA_DIR / "llm_triples.jsonl"
    debug_path = DATA_DIR / "failed_llm_responses.log"
    written: set[str] = set()
    if out_path.exists():
        for line in out_path.open():
            written.add(json.loads(line)["_repo"])

    with out_path.open("a") as f:
        for art_path in sorted((DATA_DIR / "artifacts").glob("*.json")):
            full_name = art_path.stem.replace("__", "/")
            if full_name in written:
                continue
            art = json.loads(art_path.read_text())

            user_msg = FEW_SHOT_EXAMPLES + "\n\n" + json.dumps({
                "repo": full_name,
                "description": art["repo"].get("description", ""),
                "readme": art["readme"][:LLM_INPUT_CAP],
                "issues": art["issues"],
                "manifests": {k: v[:1500] for k, v in art["manifests"].items()},
            }, ensure_ascii=False)

            raw: str = ""
            try:
                raw = _call_llm(user_msg)
                # With responseSchema, the body is already strict JSON.
                parsed = json.loads(raw)
                triples = parsed.get("triples", [])
            except Exception as e:
                triples = []
                # Save the raw response so we can diagnose any remaining failures
                with debug_path.open("a", encoding="utf-8") as df:
                    df.write(f"=== {full_name} | error: {e} ===\n{raw}\n\n")
                print(f"[WARN] LLM failure for {full_name}: {e} "
                      f"(raw saved to {debug_path.name})")

            f.write(json.dumps({"_repo": full_name, "triples": triples}) + "\n")
            f.flush()


# ---------------------------------------------------------------------------
# Stage 4: Regex + dictionary baseline
# ---------------------------------------------------------------------------
# A tiny seed dictionary -- expand to ~1200 entries from PyPI top-downloaded list
# (e.g., https://hugovk.github.io/top-pypi-packages/) before running.
LIBRARY_DICT = {
    "pytorch", "tensorflow", "numpy", "pandas", "scikit-learn", "scipy",
    "transformers", "huggingface", "keras", "matplotlib", "seaborn",
    "jax", "flax", "lightning", "pytorch-lightning", "fastapi", "flask",
    "requests", "beautifulsoup4", "spacy", "nltk", "gensim", "xgboost",
    "lightgbm", "catboost", "opencv-python", "pillow", "torchvision",
    # ... TODO: expand to ~1200
}

LANG_DICT = {"python", "javascript", "typescript", "rust", "go", "c++",
             "c", "java", "kotlin", "swift", "ruby", "scala"}

DEP_LINE_RE = re.compile(r"^([A-Za-z0-9_.\-]+)\s*([<>=!~]=?\s*\d[\w.\-]*)\s*$")


def extract_baseline() -> None:
    out_path = DATA_DIR / "baseline_triples.jsonl"
    with out_path.open("w") as f:
        for art_path in sorted((DATA_DIR / "artifacts").glob("*.json")):
            full_name = art_path.stem.replace("__", "/")
            art = json.loads(art_path.read_text())
            triples: list[dict[str, Any]] = []

            # writtenInLanguage from repo metadata
            lang = (art["repo"].get("language") or "").lower()
            if lang in LANG_DICT:
                triples.append({
                    "subject": full_name, "predicate": "writtenInLanguage",
                    "object": lang, "source": "manifest:gh-meta",
                })

            # dependsOn from manifests
            req = art["manifests"].get("requirements.txt", "")
            for line in req.splitlines():
                m = DEP_LINE_RE.match(line.strip())
                if m:
                    triples.append({
                        "subject": full_name, "predicate": "dependsOn",
                        "object": m.group(1).lower(),
                        "source": "manifest:requirements.txt",
                    })

            # usesLibrary from README keyword spotting
            readme_lc = art["readme"].lower()
            for lib in LIBRARY_DICT:
                if re.search(rf"\b{re.escape(lib)}\b", readme_lc):
                    triples.append({
                        "subject": full_name, "predicate": "usesLibrary",
                        "object": lib, "source": "readme",
                    })

            f.write(json.dumps({"_repo": full_name, "triples": triples}) + "\n")


# ---------------------------------------------------------------------------
# Stage 5: Wikidata entity linking
# ---------------------------------------------------------------------------
SOFTWARE_TYPES = ["Q341", "Q21146257", "Q9143", "Q1130645", "Q7397"]  # software classes


def link_to_wikidata(label: str) -> dict[str, Any] | None:
    """Return {qid, label, score} for the best Wikidata match, or None."""
    sparql = SPARQLWrapper(WIKIDATA_SPARQL)
    sparql.setReturnFormat(JSON)
    # Use wbsearchentities-style fuzzy search via the action API instead, since
    # SPARQL pure-label lookup is restrictive.
    api_resp = requests.get(
        "https://www.wikidata.org/w/api.php",
        params={"action": "wbsearchentities", "search": label,
                "language": "en", "format": "json", "limit": 10},
        timeout=15,
    ).json()
    best = None
    for hit in api_resp.get("search", []):
        score = fuzz.ratio(label.lower(), hit["label"].lower())
        if best is None or score > best["score"]:
            best = {"qid": hit["id"], "label": hit["label"], "score": score}
    if best and best["score"] >= LEV_THRESHOLD:
        return best
    return None


def link_entities(input_file: str) -> None:
    in_path = DATA_DIR / input_file
    out_path = DATA_DIR / input_file.replace(".jsonl", "_linked.jsonl")
    cache: dict[str, Any] = {}
    with out_path.open("w") as fo:
        for line in tqdm(list(in_path.open()), desc=f"linking {input_file}"):
            rec = json.loads(line)
            for t in rec["triples"]:
                obj = t["object"]
                if obj not in cache:
                    try:
                        cache[obj] = link_to_wikidata(obj)
                    except Exception:
                        cache[obj] = None
                    time.sleep(0.15)
                t["object_qid"] = cache[obj]["qid"] if cache[obj] else None
                t["object_link_score"] = cache[obj]["score"] if cache[obj] else None
            fo.write(json.dumps(rec) + "\n")


# ---------------------------------------------------------------------------
# Stage 6: Evaluation
# ---------------------------------------------------------------------------
def load_gold(path: str = "data/gold_standard.jsonl") -> dict[tuple[str, str, str], bool]:
    """Each gold record: {subject, predicate, object, label_correct: bool, rater_id}."""
    p = Path(path)
    if not p.exists():
        print(f"[INFO] No gold standard at {path}. Skipping P/R/F1.")
        return {}
    gold: dict[tuple[str, str, str], bool] = {}
    for line in p.open():
        g = json.loads(line)
        gold[(g["subject"], g["predicate"], g["object"])] = g["label_correct"]
    return gold


def prf1(triples: list[dict[str, Any]], gold: dict[tuple, bool]) -> dict[str, float]:
    """Compute micro-averaged P/R/F1 against the gold standard."""
    tp = fp = fn = 0
    extracted_keys = {(t["subject"], t["predicate"], t["object"]) for t in triples}
    for k in extracted_keys:
        if k in gold and gold[k]:
            tp += 1
        elif k in gold and not gold[k]:
            fp += 1
    for k, correct in gold.items():
        if correct and k not in extracted_keys:
            fn += 1
    p = tp / (tp + fp) if (tp + fp) else 0.0
    r = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return {"P": round(p, 3), "R": round(r, 3), "F1": round(f1, 3),
            "TP": tp, "FP": fp, "FN": fn}


def evaluate() -> None:
    gold = load_gold()
    out: dict[str, Any] = {}

    for name in ("llm_triples_linked.jsonl", "baseline_triples_linked.jsonl"):
        path = DATA_DIR / name
        if not path.exists():
            continue
        all_triples = []
        for line in path.open():
            rec = json.loads(line)
            all_triples.extend(rec["triples"])
        out[name] = {
            "n_triples": len(all_triples),
            "n_linked":  sum(1 for t in all_triples if t.get("object_qid")),
            **(prf1(all_triples, gold) if gold else {}),
        }

    (DATA_DIR / "eval_report.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import sys
    stage = sys.argv[1] if len(sys.argv) > 1 else "all"
    if stage in ("sample", "all"):
        repos = sample_repos()
        print(f"sampled {len(repos)} repos")
    if stage in ("fetch", "all"):
        fetch_artifacts(json.loads((DATA_DIR / "repos.json").read_text()))
    if stage in ("llm", "all"):
        extract_llm()
    if stage in ("baseline", "all"):
        extract_baseline()
    if stage in ("link", "all"):
        link_entities("llm_triples.jsonl")
        link_entities("baseline_triples.jsonl")
    if stage in ("eval", "all"):
        evaluate()
