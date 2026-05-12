# Annotation Guide

You've never done annotation before — that's fine. The job is simple in concept:
for every candidate triple the system produced, decide whether the source text
**actually supports** it. This guide gives you (1) the workflow, (2) decision
rules per relation, and (3) tips that save time.

---

## 1 · Workflow

```
After running experiment.py up through 'link':
  python build_annotation_csv.py        # generates data/annotations_to_do.csv
  → open in Excel / Numbers / Sheets
  → fill the 'label' column with 1 or 0
  → save as CSV (NOT xlsx)
  python import_annotations.py          # generates gold_standard.jsonl
  python experiment.py eval             # produces final P/R/F1
```

Each row of the CSV is **one triple**. You will see:

| Column | What it is |
|---|---|
| triple_id | Just a row number — leave alone |
| repo | The GitHub repo, e.g. `huggingface/transformers` |
| predicate | One of the 8 relations: `usesLibrary`, `dependsOn`, etc. |
| object | The thing the system claims is in that relation, e.g. `pytorch` |
| source_artifact | Where the system found this: `readme`, `manifest:requirements.txt`, or `issue:1234` |
| source_snippet | ~400 chars of text around the mention. **This is what you base your decision on.** |
| **label** | **YOU FILL THIS.** `1` = correct, `0` = incorrect, blank = skip |
| notes | Optional comments (your future self will thank you) |

If the snippet doesn't give you enough context, open the README/issue on GitHub
in another tab. The snippet is a starting point, not a substitute.

---

## 2 · Decision rules per relation

The single most important rule, applied across all eight relations:

> **A triple is correct iff a reasonable person reading the source text would
> agree the claim is true *for this repository*.**

The relation-specific rules below operationalise that.

### `usesLibrary` — does this repo actually use this library?

- ✅ Correct: README says "Built on PyTorch", "We use spaCy for tokenisation", "Requires NumPy"
- ❌ Incorrect: README compares the repo to a library it doesn't use
  ("Faster than TensorFlow"), or only mentions the library as alternative.
- ❌ Incorrect: the library name appears in a copyright header for unrelated code.
- Edge case: README says "supports PyTorch and TensorFlow backends" — both
  count as `usesLibrary` because the repo integrates with them.

### `dependsOn` — explicit version-pinned dependency from a manifest

- ✅ Correct: `torch>=2.0` in `requirements.txt`
- ❌ Incorrect: the library is mentioned in the README only. That belongs in
  `usesLibrary`, not `dependsOn`. The LLM should not produce this from text;
  if it did, mark it `0`.

### `writtenInLanguage` — primary programming language

- ✅ Correct: top-level `.py` files everywhere, `setup.py`/`pyproject.toml`
  present, README says "Python library".
- ❌ Incorrect: language mentioned only in a single example (e.g. a JS snippet
  for a Python library's web demo).

### `implementsTask` — task the repo is built to perform

The task should be the **core purpose**, not a side feature.

- ✅ Correct: "BERT for named entity recognition" → `named entity recognition`
- ✅ Correct: "A library for image segmentation" → `image segmentation`
- ❌ Incorrect: an example shows NER but the library is a general transformer
  toolkit → too narrow.
- Tip: if you have to read 3 paragraphs to find the task, the LLM probably
  over-reached. Lean `0`.

### `addressesDomain` — application domain

- ✅ Correct: "for medical imaging", "designed for finance", "built for
  legal document analysis"
- ❌ Incorrect: README has one healthcare example app among many → not really
  the domain of the repo.
- This relation has the most subjective edge cases. Use the notes column
  generously. **When in doubt, mark `0`** — over-generalisation is a known
  failure mode we want to report.

### `appliesMethod` — algorithm or technique the repo uses

- ✅ Correct: "We implement gradient boosting with histogram-based splits"
  → `gradient boosting`
- ✅ Correct: "Transformer-based architecture" → `transformer`
- ❌ Incorrect: "Faster than transformer-based models" → comparison, not use.

### `usesDataset` — dataset the repo uses

- ✅ Correct: "Trained on COCO", "Benchmarks: GLUE, SuperGLUE"
- ✅ Correct: dataset name appears as an example, but the example is part of
  the documented usage (e.g. quickstart on MNIST).
- ❌ Incorrect: dataset mentioned only in a footnote of related work.

### `hasIssueAbout` — topic of one closed issue

- ✅ Correct: issue title and body are about this topic. The object should
  summarise what the issue is about (e.g. `memory leak on Windows`).
- ❌ Incorrect: the object is a phrase the LLM cherry-picked from one sentence
  that wasn't the issue's actual topic.

---

## 3 · Process tips

**Calibrate first.** Annotate the first **10 triples slowly**. After that, pause
and re-read them — do they all use the same standard? Adjust if not. This
calibration prevents drift across the rest of the session.

**Batch by predicate, not by repo.** Sort the CSV by the `predicate` column and
do all `usesLibrary` first, then all `dependsOn`, and so on. You'll move much
faster because you're applying the same decision rule repeatedly.

**Don't annotate when tired.** Decisions made after 90 minutes of continuous
annotation are measurably worse. Plan two 60-min blocks rather than one
2-hour block.

**Use the notes column.** Whenever you mark something `0` and the reason isn't
obvious, write half a sentence in `notes`. Examples:
- "library only mentioned as alternative"
- "single example, not domain of the repo"
- "abbreviation — couldn't tell what it stood for"
This makes your **error taxonomy table (Table 4) writeable directly from your
notes** instead of re-reading triples later.

**Don't peek at the extractor.** The blinding (shuffling + hiding the
extractor column) only works if you don't open `_triples_meta.csv` while
annotating. Open it only after you're done.

---

## 4 · Reliability: solo workflow (your setup)

The paper claims **intra-rater Cohen's κ** from a 20% re-annotation pass. This is the standard fallback when you don't have a second annotator, and it's honestly labelled as such in §4 and §6.

### How it works

1. Annotate the full CSV. Fill the `label` column for every row.
2. Run `python prepare_reannotation.py`. This writes `data/annotations_rerun.csv` containing a random 20% of your labelled rows with the labels blanked out.
3. **Wait at least 48–72 hours.** This is non-negotiable — you need to forget your first decisions for the re-annotation to be meaningful. Use this time for the rest of the paper (figure, polish, references).
4. Re-annotate `data/annotations_rerun.csv` with fresh eyes. Don't peek at your first pass.
5. Run `python import_annotations.py --rater2 data/annotations_rerun.csv`. It writes:
   - `data/gold_standard.jsonl` — labels where your two passes agree (used by `experiment.py eval`)
   - `data/kappa_report.txt` — your intra-rater κ
6. Expected κ: **0.65–0.85** on a task like this. Below 0.40 means your decision rules need tightening — tighten them and re-annotate the affected relations.

### If you do get a second rater later

The same `import_annotations.py --rater2` workflow works for inter-rater κ. Just point `--rater2` at the second person's CSV instead. Inter-rater is methodologically stronger than intra-rater, so if a colleague offers help mid-week, take it.

---

## 5 · How long will this take?

Rough estimate for **15 repos × ~40 triples each ≈ 600 rows**:

| Phase | Time |
|---|---|
| First 10 rows (calibration) | 10 min |
| Steady state, batched by predicate | ~20–25 sec per row |
| 600 rows × 22 sec | ~3.7 hours |
| Add second rater | + same |
| Disagreement adjudication | ~30 min |

Plan two sessions of ~2 hours each. If your numbers come out very different
(e.g. 5 min per row), you're probably over-thinking each decision —
trust your first read and move on.

---

## 6 · What if my numbers don't look like the draft's placeholders?

The placeholders in the draft (F1 = 0.78, κ = 0.71, etc.) are illustrative.
**Use your actual numbers.** A few outcomes and how to frame them:

- **κ < 0.40** → bad. Tighten the decision rules (probably `addressesDomain`)
  and re-annotate that relation. Don't submit a paper claiming reliability
  the data doesn't support.
- **LLM F1 lower than baseline** → that's a real and publishable result.
  Reframe the contribution as "we measure where rule-based extraction is
  still competitive" — this is interesting, not a failure.
- **Almost everything is correct (F1 > 0.95)** → very plausible for
  `dependsOn` and `writtenInLanguage`. Less plausible for `addressesDomain`.
  If everything is too high, you're being too generous; re-read the decision
  rules and re-annotate a sample.
