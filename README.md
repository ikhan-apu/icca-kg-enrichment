# icca-kg-enrichment

Knowledge graph enrichment from GitHub repositories using an LLM extractor, evaluated against a regex+dictionary baseline. Companion code and data for an ICCA 2026 submission (double-blind; track: Knowledge Graphs & Semantic Computing).

---

## Quick start

```bat
# 1. Create env and activate
conda env create -f environment.yml
conda activate icca-kg

# 2. Copy .env.example to .env and fill in your two keys
#    (see setup.md, section 2 for details)

# 3. Run the pipeline (each stage is resumable)
python experiment.py sample      # 30 ML repos from GitHub
python experiment.py fetch       # READMEs, issues, manifests
python experiment.py llm         # Gemini-based triple extraction
python experiment.py baseline    # regex + dictionary baseline
python experiment.py link        # link entities to Wikidata
python build_annotation_csv.py   # prep the gold-standard CSV
# (annotate; then 72h gap; then re-annotate 20%)
python import_annotations.py --rater2 data/annotations_rerun.csv
python experiment.py eval        # final P/R/F1 + novelty + linking
```

Full details: `setup.md` (Windows-specific environment + API keys) and `ANNOTATION_GUIDE.md` (decision rules per relation).

---

## Repository layout

```
icca-kg-enrichment/
├── .env.example                 Template for your two API keys
├── .gitignore                   Keeps secrets and bulk data out of Git
├── README.md                    You are here
├── ANNOTATION_GUIDE.md          How to label triples for the gold standard
├── setup.md                     Step-by-step environment setup
├── environment.yml              Conda environment spec
├── requirements.txt             pip alternative to environment.yml
├── experiment.py                End-to-end pipeline
├── build_annotation_csv.py      Builds the annotation CSV
├── prepare_reannotation.py      Selects 20% blinded subsample for intra-rater κ
├── import_annotations.py        Converts filled CSVs to gold_standard.jsonl
├── data/                        Gitignored; populated by experiment.py
└── paper/
    ├── ICCA2026_KG_Enrichment_Draft.docx
    └── pipeline_figure.png
```

---

## Method (one paragraph)

We sample ~30 top-starred ML repositories from GitHub, fetch READMEs, top closed issues, and dependency manifests, and extract triples conforming to an 8-relation schema using Gemini 2.5 Flash with structured JSON output. A regex+dictionary baseline runs in parallel for comparison. Extracted entities are linked to Wikidata via the search API with Levenshtein-similarity ranking, and merged into a software-topics Wikidata subset to measure novelty. A single annotator produces a gold-standard subsample (15 repos); 20% of those triples are re-annotated after 72 hours for intra-rater Cohen's κ.

---

## Why this repo is private

The repo is private to support double-blind review. After acceptance (or rejection + reformulation), it will be made public; a parallel **anonymous** mirror will be created on `anonymous.4open.science` for reviewer access.
