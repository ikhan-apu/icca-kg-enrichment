# Final evaluation results — paste-ready tables for the paper
**Inter-rater Cohen's kappa**: 0.570 (n=221 pairs, agreement 84.2%)
**Gold standard size**: 922 adjudicated triples across 30 repositories
  - 221 from original 15 repos (2-rater)
  - 552 from expansion 15 repos (single rater)
  - 149 Claude-supplement rows on original 15 repos (single rater)

## Table 2. Candidate triples per relation

| Relation | Gemini | Claude | Baseline |
|---|---:|---:|---:|
| `usesLibrary` | 152 | 73 | — |
| `dependsOn` | 101 | 150 | 93 |
| `writtenInLanguage` | 14 | 28 | 18 |
| `implementsTask` | 73 | 79 | — |
| `addressesDomain` | 3 | 36 | — |
| `appliesMethod` | 26 | 14 | — |
| `usesDataset` | 16 | 6 | — |
| `hasIssueAbout` | 27 | 13 | — |
| **Total** | **412** | **399** | **111** |

## Table 3. Precision / Recall / F1 by relation and extractor

| Relation | Gemini P/R/F1 | Claude P/R/F1 | Baseline P/R/F1 |
|---|---|---|---|
| `usesLibrary` | 0.77 / 0.75 / 0.76 | 0.90 / 0.43 / 0.58 | — / — / — |
| `dependsOn` | 0.95 / 0.53 / 0.68 | 0.99 / 0.83 / 0.90 | 1.00 / 0.52 / 0.69 |
| `writtenInLanguage` | 1.00 / 0.45 / 0.62 | 1.00 / 0.90 / 0.95 | 1.00 / 0.58 / 0.73 |
| `implementsTask` | 0.71 / 0.49 / 0.58 | 0.85 / 0.63 / 0.72 | — / — / — |
| `addressesDomain` | 1.00 / 0.08 / 0.15 | 0.97 / 0.92 / 0.95 | — / — / — |
| `appliesMethod` | 0.92 / 0.69 / 0.79 | 0.79 / 0.31 / 0.45 | — / — / — |
| `usesDataset` | 0.56 / 0.69 / 0.62 | 1.00 / 0.46 / 0.63 | — / — / — |
| `hasIssueAbout` | 0.56 / 0.58 / 0.57 | 0.92 / 0.46 / 0.61 | — / — / — |
| **Micro-avg** | **0.80 / 0.56 / 0.66** | **0.94 / 0.64 / 0.76** | **1.00 / 0.19 / 0.32** |

## Linking and novelty (gold-confirmed triples only)

| Extractor | Correct | Linked to Wikidata | Linking rate | Unlinked-novel rate |
|---|---:|---:|---:|---:|
| Gemini | 330 | 284 | 0.86 | 0.14 |
| Claude | 373 | 340 | 0.91 | 0.09 |
| Baseline | 111 | 106 | 0.95 | 0.04 |

## Inter-rater kappa per relation

| Relation | kappa | n pairs |
|---|---:|---:|
| `usesLibrary` | 0.724 | 77 |
| `dependsOn` | 0.000 | 38 |
| `writtenInLanguage` | 1.000 | 16 |
| `implementsTask` | 0.833 | 40 |
| `appliesMethod` | 0.199 | 25 |
| `usesDataset` | 0.250 | 12 |
| `hasIssueAbout` | 0.154 | 11 |

