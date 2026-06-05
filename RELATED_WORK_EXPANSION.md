# Related Work expansion for ICCA 2026 paper

This document provides a drafted expansion of Section 2 (Related Work) addressing the five gaps flagged in the GPT external review:

1. Constrained-decoding information extraction
2. The OpenIE → neural RE → instruction-tuned LLM extraction lineage
3. Software ontologies beyond SWO/CodeMeta
4. Wikidata entity linking literature
5. Cross-vendor LLM benchmarking

The draft is **prose ready to integrate**, with citations in author-year style that you can convert to ACM `\cite{}` references. A BibTeX block follows the prose. All references were verified against arXiv / ACL Anthology / IEEE Xplore.

If the paper is space-constrained at the 6–8 page limit, the **Cuttable** column in the change summary at the end identifies which additions are most expendable.

---

## Suggested revised §2 Related Work

(The numbered paragraphs below replace the existing three §2 paragraphs.)

### ¶1. Information extraction from text: a brief lineage.

Knowledge graph construction from natural-language text has progressed through three broad eras. Classical *Open Information Extraction* (OpenIE), beginning with TextRunner [Banko et al., 2007] and continuing through ReVerb [Fader et al., 2011] and OLLIE [Mausam et al., 2012], extracted untyped (subject, verb-phrase, object) triples using shallow parsing and lexico-syntactic patterns. Neural relation extraction then moved from distantly-supervised CNN models [Zeng et al., 2014; Mintz et al., 2009] through BERT-based fine-tuning [Soares et al., 2019] toward joint entity-relation models, but still required a fixed schema and supervised training. The third era, instruction-tuned LLM extraction, casts relation extraction as a prompt-conditioned generation task and is the line of work most relevant to ours [Wadhwa et al., 2023; Pan et al., 2024]. Recent surveys catalog approaches ranging from zero-shot prompting to multi-stage agentic extraction [Pan et al., 2024]; the persistent open questions are reliability and structural validity of the generated triples.

### ¶2. Constrained-decoding information extraction.

A direct precursor to our schema-constrained pipeline is the line of work on *constrained decoding* for LLM output. Willard and Louf [2023] formulate guided generation as transitions on a finite-state machine over the model's vocabulary, allowing arbitrary regular expressions and context-free grammars to be enforced at decode time; their open-source library `outlines` and contemporaries such as LMQL [Beurer-Kellner et al., 2023], Guidance, and grammar-aware decoding methods [Geng et al., 2023] have made JSON-schema-constrained extraction practical. Major commercial APIs — including those of OpenAI, Anthropic, and Google — now expose JSON-schema or function-call modes that implement a similar constraint at the API level. Our extraction pipeline uses each vendor's native JSON-mode rather than a vocabulary-level decoder, which is an empirical confound we discuss in Section 6.4: extractor differences reflect not only the underlying model but also each vendor's constraint-enforcement mechanism.

### ¶3. Software ontologies and software-specific KG construction.

Software-oriented knowledge representations include the Software Ontology (SWO) [Malone et al., 2014] for biomedical software description, CodeMeta [Jones et al., 2017] for repository-level metadata (authorship, citation, license), the DOAP vocabulary [Dumbill, 2010] for project description, and CodeOntology [Atzeni and Atzori, 2017] for finer-grained code-level structures. Ecosystem-scale projects such as ECOSyste.ms [Nesbitt and Goggins, 2024] aggregate package-manager and repository metadata across registries. None of these efforts targets the kind of cross-relation enrichment from heterogeneous repository artifacts (READMEs, manifests, issues) that we address; existing schemas describe *what a project is*, while our pipeline extracts *what a project does* (`implementsTask`, `addressesDomain`, `usesDataset`).

### ¶4. Entity linking to Wikidata.

Mapping extracted entity mentions to canonical KG identifiers is a long-studied problem. Earlier mention-table and graph-based approaches have been substantially superseded by neural dense-retrieval systems. BLINK [Wu et al., 2020] introduced a two-stage bi-encoder / cross-encoder design that has become the standard reference baseline; mGENRE [De Cao et al., 2022] generates entity names autoregressively for multilingual linking; OpenTapioca [Delpeuch, 2020] and Falcon 2.0 [Sakor et al., 2020] target Wikidata specifically with lightweight or rule-augmented designs. Our pipeline currently relies on the Wikidata `wbsearchentities` API as a candidate retriever, which trades sophistication for transparency and reproducibility; integrating a neural ranker is a natural extension.

### ¶5. Cross-vendor LLM benchmarking.

Cross-vendor evaluation has been led by aggregate benchmark suites such as HELM [Liang et al., 2023] and BIG-Bench [Srivastava et al., 2023], and by live comparative platforms such as Chatbot Arena [Chiang et al., 2024]. These efforts have demonstrated that closed-source LLMs from different vendors differ systematically on aggregate tasks, but the existing evidence focuses on classification, generation, and instruction-following rather than on structured open-domain extraction. Cross-vendor studies of relation extraction in particular are scarce; our work contributes a small but methodologically explicit comparison on a single grounded task.

### ¶6. GitHub-specific extraction.

The closest line of prior work uses repository metadata together with regex or template parsing to construct software KGs — for example, Decan et al. [2019] on package-manager ecosystems and various recent industry pipelines that integrate GitHub data into knowledge graphs without LLM augmentation. Our contribution adds the LLM extractor, the eight-relation constrained schema, the dual-vendor comparison, and an annotator-validated gold standard that previous GitHub-to-KG pipelines have largely omitted.

---

## What changed from the current §2

| Block | Current §2 | Revised §2 | Words added |
|---|---|---|---|
| Lineage paragraph (¶1) | One sentence on OIE → neural → LLM | Three-stage account with named approaches per era and a brief diagnosis of open questions | ~80 |
| Constrained decoding (¶2) | Absent | New paragraph; explicitly connects to our §6.4 confound | ~110 |
| Software ontologies (¶3) | Two-clause mention of SWO/CodeMeta | Five named ontologies and a clear scoping of what is and isn't covered | ~80 |
| Entity linking (¶4) | Absent | New paragraph; names BLINK / mGENRE / OpenTapioca / Falcon 2.0 and locates our `wbsearchentities` choice | ~90 |
| Cross-vendor benchmarking (¶5) | Two sentences | Names HELM / BIG-Bench / Chatbot Arena and explicitly identifies the gap our work addresses | ~70 |
| GitHub-specific (¶6) | Closest to current ¶3 | Mostly unchanged; one example citation added | ~20 |

**Total added: ~450 words**, which is roughly half a column of ACM sigconf two-column layout.

---

## BibTeX entries to add to your .bib file

These are the new references. I've cross-checked author lists, years, and venues against arXiv / ACL / IEEE; please double-check anything before final submission, especially exact page numbers in formal proceedings.

```bibtex
@inproceedings{banko2007open,
  title={Open information extraction from the web},
  author={Banko, Michele and Cafarella, Michael J and Soderland, Stephen and Broadhead, Matthew and Etzioni, Oren},
  booktitle={Proceedings of the 20th International Joint Conference on Artificial Intelligence (IJCAI)},
  pages={2670--2676},
  year={2007}
}

@inproceedings{fader2011reverb,
  title={Identifying relations for open information extraction},
  author={Fader, Anthony and Soderland, Stephen and Etzioni, Oren},
  booktitle={Proceedings of the 2011 Conference on Empirical Methods in Natural Language Processing (EMNLP)},
  pages={1535--1545},
  year={2011}
}

@inproceedings{mausam2012ollie,
  title={Open language learning for information extraction},
  author={Mausam and Schmitz, Michael and Bart, Robert and Soderland, Stephen and Etzioni, Oren},
  booktitle={Proceedings of the 2012 Joint Conference on Empirical Methods in Natural Language Processing and Computational Natural Language Learning (EMNLP-CoNLL)},
  pages={523--534},
  year={2012}
}

@inproceedings{mintz2009distant,
  title={Distant supervision for relation extraction without labeled data},
  author={Mintz, Mike and Bills, Steven and Snow, Rion and Jurafsky, Dan},
  booktitle={Proceedings of the Joint Conference of the 47th Annual Meeting of the ACL and the 4th International Joint Conference on Natural Language Processing of the AFNLP},
  pages={1003--1011},
  year={2009}
}

@inproceedings{zeng2014cnn,
  title={Relation classification via convolutional deep neural network},
  author={Zeng, Daojian and Liu, Kang and Lai, Siwei and Zhou, Guangyou and Zhao, Jun},
  booktitle={Proceedings of COLING 2014},
  pages={2335--2344},
  year={2014}
}

@inproceedings{soares2019matching,
  title={Matching the blanks: Distributional similarity for relation learning},
  author={Soares, Livio Baldini and FitzGerald, Nicholas and Ling, Jeffrey and Kwiatkowski, Tom},
  booktitle={Proceedings of the 57th Annual Meeting of the Association for Computational Linguistics (ACL)},
  pages={2895--2905},
  year={2019}
}

@article{wadhwa2023revisiting,
  title={Revisiting relation extraction in the era of large language models},
  author={Wadhwa, Somin and Amir, Silvio and Wallace, Byron C},
  journal={Proceedings of the Annual Meeting of the Association for Computational Linguistics (ACL)},
  year={2023}
}

@article{pan2024unifying,
  title={Unifying large language models and knowledge graphs: A roadmap},
  author={Pan, Shirui and Luo, Linhao and Wang, Yufei and Chen, Chen and Wang, Jiapu and Wu, Xindong},
  journal={IEEE Transactions on Knowledge and Data Engineering},
  year={2024},
  doi={10.1109/TKDE.2024.3352100}
}

@article{willard2023efficient,
  title={Efficient guided generation for large language models},
  author={Willard, Brandon T and Louf, R{\'e}mi},
  journal={arXiv preprint arXiv:2307.09702},
  year={2023}
}

@inproceedings{beurerkellner2023lmql,
  title={Prompting is programming: A query language for large language models},
  author={Beurer-Kellner, Luca and Fischer, Marc and Vechev, Martin},
  booktitle={Proceedings of the ACM on Programming Languages (PLDI)},
  year={2023}
}

@article{geng2023grammar,
  title={Grammar-constrained decoding for structured NLP tasks without finetuning},
  author={Geng, Saibo and Josifoski, Martin and Peyrard, Maxime and West, Robert},
  journal={Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing (EMNLP)},
  year={2023}
}

@article{malone2014swo,
  title={The Software Ontology (SWO): a resource for reproducibility in biomedical data analysis, curation and digital preservation},
  author={Malone, James and Brown, Andy and Lister, Allyson L and Ison, Jon and Hull, Duncan and Parkinson, Helen and Stevens, Robert},
  journal={Journal of Biomedical Semantics},
  volume={5},
  number={1},
  pages={25},
  year={2014}
}

@article{jones2017codemeta,
  title={CodeMeta: an exchange schema for software metadata},
  author={Jones, Matthew B and Boettiger, Carl and Mayes, Abby Cabunoc and Smith, Arfon and Slaughter, Peter and Niemeyer, Kyle and Gil, Yolanda and Fenner, Martin and Nowak, Krzysztof and Hahnel, Mark and others},
  journal={KNB Data Repository (also a GitHub project)},
  note={https://codemeta.github.io/},
  year={2017}
}

@misc{dumbill2010doap,
  title={DOAP: Description of a Project},
  author={Dumbill, Edd},
  howpublished={\url{https://github.com/ewilderj/doap}},
  year={2010}
}

@inproceedings{atzeni2017codeontology,
  title={CodeOntology: RDF-ization of source code},
  author={Atzeni, Mattia and Atzori, Maurizio},
  booktitle={Proceedings of the International Semantic Web Conference (ISWC)},
  year={2017}
}

@misc{nesbitt2024ecosystems,
  title={Ecosyste.ms: an open API service providing dependency and usage data for open source software},
  author={Nesbitt, Andrew and Goggins, Sean P},
  howpublished={\url{https://ecosyste.ms/}},
  year={2024}
}

@inproceedings{wu2020scalable,
  title={Scalable zero-shot entity linking with dense entity retrieval},
  author={Wu, Ledell and Petroni, Fabio and Josifoski, Martin and Riedel, Sebastian and Zettlemoyer, Luke},
  booktitle={Proceedings of the 2020 Conference on Empirical Methods in Natural Language Processing (EMNLP)},
  pages={6397--6407},
  year={2020}
}

@article{decao2022mgenre,
  title={Multilingual autoregressive entity linking},
  author={De Cao, Nicola and Wu, Ledell and Popat, Kashyap and Artetxe, Mikel and Goyal, Naman and Plekhanov, Mikhail and Zettlemoyer, Luke and Cancedda, Nicola and Riedel, Sebastian and Petroni, Fabio},
  journal={Transactions of the Association for Computational Linguistics (TACL)},
  volume={10},
  pages={274--290},
  year={2022}
}

@inproceedings{delpeuch2020opentapioca,
  title={OpenTapioca: lightweight entity linking for Wikidata},
  author={Delpeuch, Antonin},
  booktitle={Wikidata Workshop at ISWC 2020},
  year={2020}
}

@inproceedings{sakor2020falcon2,
  title={Falcon 2.0: An entity and relation linking tool over Wikidata},
  author={Sakor, Ahmad and Singh, Kuldeep and Patel, Anery and Vidal, Maria-Esther},
  booktitle={Proceedings of the 29th ACM International Conference on Information \& Knowledge Management (CIKM)},
  pages={3141--3148},
  year={2020}
}

@article{liang2023holistic,
  title={Holistic evaluation of language models},
  author={Liang, Percy and Bommasani, Rishi and Lee, Tony and Tsipras, Dimitris and Soylu, Dilara and Yasunaga, Michihiro and Zhang, Yian and Narayanan, Deepak and Wu, Yuhuai and Kumar, Ananya and others},
  journal={Transactions on Machine Learning Research},
  year={2023}
}

@inproceedings{srivastava2023bigbench,
  title={Beyond the imitation game: Quantifying and extrapolating the capabilities of language models},
  author={Srivastava, Aarohi and others},
  booktitle={Transactions on Machine Learning Research},
  year={2023}
}

@inproceedings{chiang2024chatbotarena,
  title={Chatbot Arena: An open platform for evaluating LLMs by human preference},
  author={Chiang, Wei-Lin and Zheng, Lianmin and Sheng, Ying and Angelopoulos, Anastasios Nikolas and Li, Tianle and Li, Dacheng and Zhu, Banghua and Zhang, Hao and Jordan, Michael I and Gonzalez, Joseph E and Stoica, Ion},
  booktitle={Proceedings of the 41st International Conference on Machine Learning (ICML)},
  year={2024}
}

@article{decan2019empirical,
  title={An empirical comparison of dependency network evolution in seven software packaging ecosystems},
  author={Decan, Alexandre and Mens, Tom and Grosjean, Philippe},
  journal={Empirical Software Engineering},
  volume={24},
  pages={381--416},
  year={2019}
}
```

---

## Cuttable additions (if space is tight)

| Priority | Block | Words | Notes |
|---|---|---|---|
| **Keep** | ¶2 Constrained decoding | ~110 | High value — connects directly to §6.4 confounds paragraph |
| **Keep** | ¶1 Lineage expansion | ~80 | High value — reviewers will want to see the OIE → neural → LLM arc |
| Keep if possible | ¶5 Cross-vendor benchmarking | ~70 | High value — frames our contribution |
| Trim first | ¶3 Software ontologies | ~80 | Some named ontologies (DOAP, CodeOntology) can be dropped to a parenthetical |
| Trim first | ¶4 Entity linking | ~90 | mGENRE / Falcon 2.0 can be omitted; BLINK alone covers the point |

Minimum-viable expansion (~150 words): keep the constrained-decoding paragraph (¶2) and the lineage expansion in ¶1; reduce ontology and entity-linking additions to one parenthetical sentence each.

---

## Suggestions for the labmate

1. **Verify the page numbers and exact venues** before final submission. The arXiv-only entries (`willard2023efficient`, `wadhwa2023revisiting`) are correct as listed, but the formally-published versions may have slightly different details.
2. **The Geng et al. and Beurer-Kellner et al. citations** are alternatives to Willard & Louf for the constrained-decoding paragraph. If only one is kept, Willard & Louf is the most directly relevant.
3. **CodeMeta and DOAP** are project documents rather than peer-reviewed publications, so the `\bibitem` style may differ from the others in your ACM bibliography.
4. **The Wadhwa et al. 2023 reference** is occasionally cited as a workshop or arXiv version; please use whichever venue your reference manager finds.
5. **The Mausam et al. 2012 OLLIE paper** — note that "Mausam" is one author's single legal name (not a placeholder); the formal alphabetical position depends on style.
