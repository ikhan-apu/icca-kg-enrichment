# Restricted 221-triple analysis (sanity check)

This recomputes P/R/F1 using only the 221 two-rater triples from the original 15-repository sample. It addresses the reviewer concern that 701/922 labels are first-author-only.

## Micro-averaged comparison

| Extractor | Full 922 P/R/F1 | Restricted 221 P/R/F1 | F1 delta |
|---|---|---|---:|
| Gemini | 0.80/0.56/0.66 | 0.76/0.91/0.83 | +0.165 |
| Claude | 0.94/0.64/0.76 | 0.00/0.00/0.00 | -0.761 |
| Baseline | 1.00/0.19/0.32 | 1.00/0.14/0.24 | -0.075 |

## Per-relation F1 comparison (Claude only, the leading extractor)

| Relation | Full F1 | Restricted F1 | n (restricted) |
|---|---:|---:|---:|
| `usesLibrary` | 0.58 | 0.00 | 0 |
| `dependsOn` | 0.90 | 0.00 | 0 |
| `writtenInLanguage` | 0.95 | 0.00 | 0 |
| `implementsTask` | 0.72 | 0.00 | 0 |
| `addressesDomain` | 0.95 | 0.00 | 0 |
| `appliesMethod` | 0.45 | 0.00 | 0 |
| `usesDataset` | 0.63 | 0.00 | 0 |
| `hasIssueAbout` | 0.61 | 0.00 | 0 |

*Note: Claude was not annotated on the original 15 repos in the 2-rater pass; Claude triples for those repos were added later as the Claude-supplement and included in the full evaluation. On the restricted 221 (which contains only Gemini and baseline triples from the two-rater protocol), Claude has no rows.*
