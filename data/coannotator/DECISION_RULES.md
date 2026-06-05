# Decision Rules — quick reference for annotators

Each row in the spreadsheet is a claim of the form:

> *(repository) — (predicate) — (object)*

For example: *`huggingface/transformers — usesLibrary — pytorch`*.

Read the `new_snippet` column. Mark `label = 1` if the snippet supports the claim. `label = 0` if it doesn't. Leave blank if you genuinely cannot tell.

---

## The 8 predicates

### `usesLibrary` — does this repo USE this library?

- ✅ **Yes**: README says "Built on PyTorch", "We use spaCy", "Requires NumPy"
- ❌ **No**: Comparison only ("Faster than TensorFlow"), or library only mentioned as an alternative the repo doesn't use

### `dependsOn` — explicit dependency in a manifest file

- ✅ **Yes**: snippet shows a line like `torch>=2.0` or similar from `requirements.txt` / `pyproject.toml` / `package.json`
- ❌ **No**: library is mentioned in narrative text only — that belongs to `usesLibrary`, not `dependsOn`

### `writtenInLanguage` — primary programming language

- Often the snippet is `(empty)` for this one — that's because the language is reported by GitHub's metadata, not from any text passage
- **For empty snippets**: judge from your knowledge — is this repo really written in this language? (Most ML repos = Python; tesseract = C++; etc.)
- ✅ **Yes**: the language IS the primary one (check the GitHub page if unsure)
- ❌ **No**: only a small example or a peripheral file is in this language

### `implementsTask` — what is this repo BUILT for?

The task should be the **core purpose**, not a peripheral example.

- ✅ **Yes**: "BERT for named entity recognition" → `named entity recognition`
- ✅ **Yes**: "A library for image segmentation" → `image segmentation`
- ❌ **No**: one of many examples shown in the README but not the repo's purpose

### `addressesDomain` — application domain

- ✅ **Yes**: "Library for medical imaging", "designed for finance", "for legal documents"
- ❌ **No**: One healthcare example among many → the repo isn't really domain-specific
- This is the most subjective relation. **When unsure, mark 0** — over-claiming domains is a known issue we want to capture.

### `appliesMethod` — algorithm or technique used

- ✅ **Yes**: "We implement gradient boosting" → `gradient boosting`
- ✅ **Yes**: "Transformer-based architecture" → `transformer`
- ❌ **No**: "Faster than transformer-based models" → comparison, not use

### `usesDataset` — dataset used by the repo

- ✅ **Yes**: "Trained on COCO", "Benchmarks: GLUE, SuperGLUE"
- ✅ **Yes**: dataset is used in the quickstart / examples
- ❌ **No**: dataset only mentioned in passing or in related work

### `hasIssueAbout` — topic of a closed issue

- ✅ **Yes**: snippet shows an issue title/body that's clearly about the claimed topic
- ❌ **No**: the topic was picked from a passing phrase in the issue, not its actual content

---

## When the snippet says `(empty)`

The system couldn't find a quotable text passage to show. This happens mainly for:
- `writtenInLanguage` rows from the regex baseline (data is in repo metadata, not in text)
- A few rare cases where the object word doesn't appear in any text source

For empty-snippet rows, judge from your knowledge of the repo — feel free to open `https://github.com/(repo)` in a browser tab and look at the actual repo page.

---

## Practical tips

1. **Calibrate first.** Label 10 rows slowly. Then look back: did you apply the same standard? Adjust if drift.
2. **Batch by predicate.** Sort the spreadsheet by the `predicate` column so all `usesLibrary` rows are together. Applying the same rule repeatedly is much faster.
3. **Trust your first read.** If you're staring at a row for 90 seconds, mark `0` and move on. Over-deliberation produces worse labels than quick first-reads.
4. **Use the `notes` column for tricky ones.** Half a sentence ("only mentioned as alternative", "single example") is enough.
5. **Don't try to label them all in one session.** Two 90-minute sessions with a break in between is much better than one 3-hour push.

---

## Format reminders

- Save as **CSV** (not .xlsx).
- Don't reorder or delete rows — just add labels.
- Don't worry if Excel adds quotes around fields with commas — that's standard CSV behaviour.
