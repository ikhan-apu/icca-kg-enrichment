# Annotation Help Request — ICCA 2026 Knowledge Graph Paper

Nazrul bhai! Thanks for agreeing to help. This is for a conference paper I'm submitting to ICCA 2026 — I need you as a second pair of eyes on some labelled data for what's called **inter-rater reliability** in the methods section. The whole task takes ~3 hours and I genuinely can't submit a methodologically clean paper without it.

Before you read further: there's no need to know deeply about this topic at this moment. You just need to read text snippets and answer "yes / no" questions. I'll explain.

---

## What's in the folder I sent you

- **annotations_for_corater.csv** — a spreadsheet with 221 rows
- **DECISION_RULES.md** — a one-page cheat sheet for the 8 question types
- **HANDOFF_README.md** — this file

---

## What you're actually doing

For each row in the spreadsheet, an automated extraction system has made a claim about a GitHub repository — something like *"The repository huggingface/transformers uses the library pytorch"*. Each row gives you the claim plus a snippet of text from the repository.

Your job is to decide: **does the snippet support the claim?**

- If yes → write `1` in the `label` column
- If no → write `0` in the `label` column
- If you genuinely cannot tell → leave the cell blank (we treat blank as "skip")

That's the whole task. The system that made the claims has both strong cases (`pytorch` mentioned in a README about a PyTorch project) and weak ones (a passing reference to a library that the project doesn't actually use). You're the human filter.

---

## Quickstart (10 minutes)

1. Open `annotations_for_corater.csv` in Excel, or Google Sheets
2. Widen the `new_snippet` column so you can read the text
3. Read `DECISION_RULES.md` — covers the 8 claim types in plain English with examples
4. Label the first 10 rows slowly while consulting the rules. After 10, look back at your decisions and check that you've been consistent.
5. Sort by the `predicate` column so similar claim types group together (Data → Sort)
6. Plow through the rest at ~20 seconds per row. About 3 hours total. Two 90-minute sessions is more accurate than one 3-hour session.
7. When done, save as **CSV**
8. Send the file back to me

---

## A few practical notes

- **Don't second-guess too hard.** If your first read says "yes that snippet supports the claim", trust it. The whole point of having two raters is to capture honest independent judgement.
- **Use the `notes` column if you want.** Half a sentence for tricky ones helps me later when we discuss our disagreements.
- **The snippet is ~400 characters.** Sometimes it's not enough context. If you're stuck, you can open the actual GitHub repo (`https://github.com/owner/name`) in a browser. But for most rows, the snippet is enough.
- **Skip is fine.** Leaving a cell blank is much better than guessing. Disagreements between us are normal and useful; coin-flips just add noise.
- **Don't peek at my labels.** I have a separate file with my own labels; we're meant to label independently and then compare. (You don't have my labels, so this is automatic.)
- **No need to fix typos in the original data**, just leave them.

---

## Why this matters

Nazrul bhai, the "inter-rater Cohen's kappa" we compute from your labels + mine becomes a single number in my paper's methodology section. Anything above 0.6 means our annotations are reliable enough that readers can trust the precision/recall numbers I report. Without your independent pass, my paper would have to rely on intra-rater reliability (just me, comparing my own labels twice over time), which reviewers consider weaker. 

---

## When you're done

Send the filled CSV back. I'll merge it with mine and we can briefly chat (15-20 minutes) about any rows where we disagreed — that's the "adjudication" step. After that, we're done and we'll have a properly methodologically-sound paper.