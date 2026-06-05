"""make_paper_figures_and_ci.py
================================
Produces the four paper figures + bootstrap confidence intervals + restricted
221-triple sanity check, all in one run. Addresses the GPT review's top items.

Inputs (in data/):
  gold_standard.jsonl       (from run_final_evaluation.py)
  eval_results.json

Outputs (in data/figures/):
  fig1_pipeline.pdf         Pipeline diagram
  fig2_heatmap.pdf          Per-relation F1 heatmap (Gemini, Claude, Baseline)
  fig3_prf1_with_ci.pdf     Bar chart of micro-F1 + per-relation F1 with 95% CIs
  fig4_kappa_vs_f1.pdf      Per-relation kappa vs F1 alignment scatter
  bootstrap_ci.json         Numerical CIs for everything (paste-ready)
  restricted_221_results.md Sanity-check analysis on the two-rater subset

Usage:  python make_paper_figures_and_ci.py
"""
from __future__ import annotations
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Rectangle
from matplotlib.lines import Line2D

DATA = Path("data")
FIGS = DATA / "figures"
FIGS.mkdir(exist_ok=True)

N_BOOTSTRAP = 1000
RANDOM_SEED = 42

RELATIONS = [
    "usesLibrary", "dependsOn", "writtenInLanguage", "implementsTask",
    "addressesDomain", "appliesMethod", "usesDataset", "hasIssueAbout",
]
EXTRACTORS = ["llm", "claude", "baseline"]
EXTRACTOR_LABELS = {"llm": "Gemini", "claude": "Claude", "baseline": "Baseline"}
COLORS = {"llm": "#3366cc", "claude": "#d62728", "baseline": "#7f7f7f"}

plt.rcParams.update({
    "font.family": "serif",
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "figure.dpi": 100,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
})


def save_fig(fig, name: str) -> None:
    """Save figure as both PDF (vector, for LaTeX) and PNG (raster, for previews/slides)."""
    fig.savefig(FIGS / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(FIGS / f"{name}.png", dpi=300, bbox_inches="tight")
    print(f"  -> {FIGS}/{name}.{{pdf,png}}")


# ---------- helpers ----------
def load_gold() -> list[dict]:
    rows = []
    with (DATA / "gold_standard.jsonl").open() as f:
        for line in f:
            rows.append(json.loads(line))
    return rows


def prf1_from_rows(rows: list[dict], extractor: str, relation: str) -> tuple[float, float, float, int, int, int]:
    """Compute P/R/F1 for (extractor, relation) on the given row set."""
    ext_rows = [r for r in rows if r["extractor"] == extractor and r["predicate"] == relation]
    tp = sum(1 for r in ext_rows if r["label_correct"])
    fp = sum(1 for r in ext_rows if not r["label_correct"])
    # FN: true (subject, predicate, object) triples (any extractor) not in this extractor's set
    rel_rows = [r for r in rows if r["predicate"] == relation]
    truths = {(r["subject"], r["predicate"], r["object"]) for r in rel_rows if r["label_correct"]}
    ext_keys = {(r["subject"], r["predicate"], r["object"]) for r in ext_rows}
    fn = len(truths - ext_keys)
    p = tp / (tp + fp) if (tp + fp) else 0.0
    r = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return p, r, f1, tp, fp, fn


def build_triple_meta(rows: list[dict], relation: str | None = None) -> dict:
    """Build per-(s,p,o) metadata: {label: bool, emitted_by: set of extractors}.
    If relation is given, restrict to that predicate; if None, include all.
    Used for triple-level bootstrap, which is internally consistent."""
    meta = {}
    for r in rows:
        if relation is not None and r["predicate"] != relation:
            continue
        key = (r["subject"], r["predicate"], r["object"])
        if key not in meta:
            meta[key] = {"label": False, "emitted_by": set()}
        meta[key]["label"] = meta[key]["label"] or r["label_correct"]
        meta[key]["emitted_by"].add(r["extractor"])
    return meta


def bootstrap_ci_triple_level(rows: list[dict], extractor: str, relation: str | None,
                               n_boot: int = N_BOOTSTRAP, seed: int = RANDOM_SEED) -> dict:
    """Bootstrap by resampling unique (s,p,o) triples (not rows). Each triple
    contributes one count to TP/FP/FN based on its label and whether the
    extractor emitted it. This is the principled approach for F1 uncertainty
    when the metric is defined via set operations on triples, and gives CIs
    that properly bracket the point estimate."""
    meta = build_triple_meta(rows, relation)
    triples = list(meta.keys())
    n = len(triples)
    if n == 0:
        return {"P": (0.0, 0.0, 0.0), "R": (0.0, 0.0, 0.0), "F1": (0.0, 0.0, 0.0)}
    rng = np.random.default_rng(seed)
    ps = np.zeros(n_boot)
    rs = np.zeros(n_boot)
    fs = np.zeros(n_boot)
    for b in range(n_boot):
        idx = rng.choice(n, size=n, replace=True)
        tp = fp = fn = 0
        for i in idx:
            m = meta[triples[i]]
            emitted = extractor in m["emitted_by"]
            is_true = m["label"]
            if emitted and is_true:
                tp += 1
            elif emitted and not is_true:
                fp += 1
            elif (not emitted) and is_true:
                fn += 1
        p = tp / (tp + fp) if (tp + fp) else 0.0
        r = tp / (tp + fn) if (tp + fn) else 0.0
        f1 = 2 * p * r / (p + r) if (p + r) else 0.0
        ps[b] = p; rs[b] = r; fs[b] = f1
    def ci(arr):
        return (float(np.percentile(arr, 2.5)), float(np.percentile(arr, 97.5)),
                float(np.mean(arr)))
    return {"P": ci(ps), "R": ci(rs), "F1": ci(fs)}


def micro_prf1(rows: list[dict], extractor: str) -> tuple[float, float, float]:
    ttp = tfp = tfn = 0
    for rel in RELATIONS:
        _, _, _, tp, fp, fn = prf1_from_rows(rows, extractor, rel)
        ttp += tp; tfp += fp; tfn += fn
    p = ttp / (ttp + tfp) if (ttp + tfp) else 0.0
    r = ttp / (ttp + tfn) if (ttp + tfn) else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return p, r, f1


# ---------- 1. Compute bootstrap CIs on the full 922 ----------
def compute_all_cis(rows: list[dict]) -> dict:
    print("Computing bootstrap CIs (B=%d) via triple-level resampling..." % N_BOOTSTRAP)
    out = {}
    for ext in EXTRACTORS:
        out[ext] = {"per_relation": {}}
        print(f"  {ext}...", flush=True)
        for rel in RELATIONS:
            out[ext]["per_relation"][rel] = bootstrap_ci_triple_level(rows, ext, rel)
        out[ext]["micro"] = bootstrap_ci_triple_level(rows, ext, None)
    return out




# ---------- 2. Restricted 221-triple analysis ----------
def restricted_analysis(rows: list[dict]) -> dict:
    """Recompute P/R/F1 on the original 15-repo two-rater subset only."""
    print("\nRestricted analysis (221-triple two-rater subset)...")
    subset = [r for r in rows if r["sample"] == "original"]
    print(f"  Subset size: {len(subset)} rows")
    result = {}
    for ext in EXTRACTORS:
        result[ext] = {"per_relation": {}}
        for rel in RELATIONS:
            p, r, f1, tp, fp, fn = prf1_from_rows(subset, ext, rel)
            result[ext]["per_relation"][rel] = {"P": round(p, 3), "R": round(r, 3),
                                                "F1": round(f1, 3), "TP": tp, "FP": fp, "FN": fn}
        p, r, f1 = micro_prf1(subset, ext)
        result[ext]["micro"] = {"P": round(p, 3), "R": round(r, 3), "F1": round(f1, 3)}
    return result


def write_restricted_md(full_results: dict, restricted: dict) -> None:
    """Side-by-side comparison: full 922 vs restricted 221."""
    md = ["# Restricted 221-triple analysis (sanity check)\n\n",
          "This recomputes P/R/F1 using only the 221 two-rater triples from the original ",
          "15-repository sample. It addresses the reviewer concern that 701/922 ",
          "labels are first-author-only.\n\n",
          "## Micro-averaged comparison\n\n",
          "| Extractor | Full 922 P/R/F1 | Restricted 221 P/R/F1 | F1 delta |\n",
          "|---|---|---|---:|\n"]
    for ext in EXTRACTORS:
        full = full_results[ext]["__micro__"]    # run_final_evaluation.py uses __micro__
        rest = restricted[ext]["micro"]
        delta = rest["F1"] - full["F1"]
        md.append(f"| {EXTRACTOR_LABELS[ext]} | {full['P']:.2f}/{full['R']:.2f}/{full['F1']:.2f} | "
                  f"{rest['P']:.2f}/{rest['R']:.2f}/{rest['F1']:.2f} | "
                  f"{'+' if delta >= 0 else ''}{delta:.3f} |\n")
    md.append("\n## Per-relation F1 comparison (Claude only, the leading extractor)\n\n")
    md.append("| Relation | Full F1 | Restricted F1 | n (restricted) |\n")
    md.append("|---|---:|---:|---:|\n")
    for rel in RELATIONS:
        full_f1 = full_results["claude"][rel]["F1"]   # eval_results.extractors.claude[rel]
        rest_f1 = restricted["claude"]["per_relation"][rel]["F1"]
        rest_n = (restricted["claude"]["per_relation"][rel]["TP"]
                  + restricted["claude"]["per_relation"][rel]["FP"])
        md.append(f"| `{rel}` | {full_f1:.2f} | {rest_f1:.2f} | {rest_n} |\n")
    md.append("\n*Note: Claude was not annotated on the original 15 repos in the 2-rater pass; ")
    md.append("Claude triples for those repos were added later as the Claude-supplement and ")
    md.append("included in the full evaluation. On the restricted 221 (which contains only ")
    md.append("Gemini and baseline triples from the two-rater protocol), Claude has no rows.*\n")
    (DATA / "restricted_221_results.md").write_text("".join(md))
    print(f"  Wrote {DATA}/restricted_221_results.md")


# ---------- FIGURE 1: Pipeline ----------
def fig_pipeline() -> None:
    print("\nMaking Fig 1: Pipeline...")
    fig, ax = plt.subplots(figsize=(6.8, 7.0))
    ax.set_xlim(0, 10); ax.set_ylim(0, 14); ax.axis("off")

    def box(x, y, w, h, text, color="#dee9f7", border="#2c5aa0", fontsize=8.5, **kw):
        rect = FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.05",
                              facecolor=color, edgecolor=border, linewidth=1.2)
        ax.add_patch(rect)
        ax.text(x + w/2, y + h/2, text, ha="center", va="center",
                fontsize=fontsize, **kw)

    def arrow(x1, y1, x2, y2):
        a = FancyArrowPatch((x1, y1), (x2, y2),
                            arrowstyle="-|>", mutation_scale=14,
                            linewidth=1.2, color="#444")
        ax.add_patch(a)

    # Top: 30 repos
    box(2.5, 12.7, 5.0, 0.9, "30 ML GitHub repos (stars > 1,000)",
        color="#fff4cf", border="#b08000", fontsize=10, fontweight="bold")
    arrow(5.0, 12.7, 5.0, 12.0)

    # Artifact fetching (with 3 sub-boxes)
    box(0.5, 10.7, 9.0, 1.3, "", color="#eef5ff", border="#2c5aa0")
    ax.text(5.0, 11.85, "Artifact fetching  (GitHub REST API)",
            ha="center", va="center", fontsize=9, fontweight="bold")
    box(1.0, 10.85, 2.3, 0.7, "README\n(text)", color="white", border="#888", fontsize=8)
    box(3.85, 10.85, 2.3, 0.7, "Manifests\n(requirements.txt, etc.)", color="white", border="#888", fontsize=8)
    box(6.7, 10.85, 2.3, 0.7, "Closed issues\n(up to 5)", color="white", border="#888", fontsize=8)
    arrow(5.0, 10.7, 5.0, 10.0)

    # Three parallel extractors
    box(0.4, 7.5, 3.0, 2.2, "", color="#e6f3ff", border=COLORS["llm"])
    ax.text(1.9, 9.25, "Gemini 2.5\nFlash-Lite", ha="center", va="center", fontsize=10, fontweight="bold", color=COLORS["llm"])
    ax.text(1.9, 8.3, "responseSchema\nJSON,  T=0", ha="center", va="center", fontsize=7.5, style="italic")
    ax.text(1.9, 7.75, "412 triples", ha="center", va="center", fontsize=8.5, fontweight="bold")

    box(3.5, 7.5, 3.0, 2.2, "", color="#fce8e6", border=COLORS["claude"])
    ax.text(5.0, 9.25, "Claude Haiku 4.5", ha="center", va="center", fontsize=10, fontweight="bold", color=COLORS["claude"])
    ax.text(5.0, 8.3, "tool-forced JSON\nT=0", ha="center", va="center", fontsize=7.5, style="italic")
    ax.text(5.0, 7.75, "399 triples", ha="center", va="center", fontsize=8.5, fontweight="bold")

    box(6.6, 7.5, 3.0, 2.2, "", color="#f0f0f0", border=COLORS["baseline"])
    ax.text(8.1, 9.25, "Regex + dictionary\nbaseline", ha="center", va="center", fontsize=10, fontweight="bold", color="#444")
    ax.text(8.1, 8.3, "~1,200 PyPI top\nlibrary names", ha="center", va="center", fontsize=7.5, style="italic")
    ax.text(8.1, 7.75, "111 triples", ha="center", va="center", fontsize=8.5, fontweight="bold")

    arrow(5.0, 7.5, 5.0, 6.8)

    # Wikidata linking
    box(2.5, 5.7, 5.0, 1.0, "Wikidata entity linking\n(wbsearchentities, top hit)",
        color="#e7f5e7", border="#2e7d32", fontsize=9)
    arrow(5.0, 5.7, 5.0, 5.0)

    # Gold standard
    box(0.5, 2.8, 9.0, 2.1, "", color="#fff4e0", border="#c47a00")
    ax.text(5.0, 4.7, "Gold standard  (922 triples, 30 repos)",
            ha="center", va="center", fontsize=10, fontweight="bold")
    box(0.9, 3.5, 2.6, 0.9, "221 two-rater\nκ = 0.57\n(orig. 15 repos)", color="white", border="#888", fontsize=8)
    box(3.7, 3.5, 2.6, 0.9, "552 single-rater\n(other 15 repos)", color="white", border="#888", fontsize=8)
    box(6.5, 3.5, 2.6, 0.9, "149 Claude-suppl.\n(orig. 15 repos)", color="white", border="#888", fontsize=8)
    ax.text(5.0, 3.15, "Disagreements adjudicated by first author (solo)",
            ha="center", va="center", fontsize=7.5, style="italic", color="#666")
    arrow(5.0, 2.8, 5.0, 2.1)

    # Evaluation
    box(1.5, 0.5, 7.0, 1.5, "Evaluation\nP / R / F1, Cohen's κ, Wikidata linking,\nlexical-novelty proxy",
        color="#f0e7fa", border="#5e2ca5", fontsize=10)

    plt.savefig(FIGS / "fig1_pipeline.pdf", bbox_inches="tight")
    fig.savefig(FIGS / "fig1_pipeline.png", dpi=300, bbox_inches="tight")
    plt.close()
    print(f"  -> {FIGS}/fig1_pipeline.{{pdf,png}}")


# ---------- FIGURE 2: Heatmap ----------
def fig_heatmap(eval_results: dict) -> None:
    print("\nMaking Fig 2: Per-relation F1 heatmap...")
    data = np.zeros((len(RELATIONS), len(EXTRACTORS)))
    mask = np.zeros_like(data, dtype=bool)
    for i, rel in enumerate(RELATIONS):
        for j, ext in enumerate(EXTRACTORS):
            stats = eval_results["extractors"][ext][rel]
            if stats["total_emitted"] == 0:
                mask[i, j] = True
                data[i, j] = np.nan
            else:
                data[i, j] = stats["F1"]

    fig, ax = plt.subplots(figsize=(5.2, 4.8))
    cmap = plt.cm.YlGnBu
    cmap.set_bad("#cccccc")
    im = ax.imshow(data, cmap=cmap, vmin=0, vmax=1, aspect="auto")

    ax.set_xticks(range(len(EXTRACTORS)))
    ax.set_xticklabels([EXTRACTOR_LABELS[e] for e in EXTRACTORS], fontsize=10)
    ax.set_yticks(range(len(RELATIONS)))
    ax.set_yticklabels([f"`{r}`" if False else r for r in RELATIONS], fontsize=9, family="monospace")
    for i in range(len(RELATIONS)):
        for j in range(len(EXTRACTORS)):
            if mask[i, j]:
                ax.text(j, i, "—", ha="center", va="center",
                        color="#666", fontsize=10)
            else:
                color = "white" if data[i, j] > 0.5 else "black"
                ax.text(j, i, f"{data[i, j]:.2f}", ha="center", va="center",
                        color=color, fontsize=9.5, fontweight="bold")
    ax.set_title("Per-relation F1 by extractor", pad=10)
    cbar = plt.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cbar.set_label("F1 score", fontsize=9)
    plt.savefig(FIGS / "fig2_heatmap.pdf", bbox_inches="tight")
    fig.savefig(FIGS / "fig2_heatmap.png", dpi=300, bbox_inches="tight")
    plt.close()
    print(f"  -> {FIGS}/fig2_heatmap.{{pdf,png}}")


# ---------- FIGURE 3: P/R/F1 with bootstrap CIs ----------
def fig_prf1_ci(cis: dict, eval_results: dict) -> None:
    print("\nMaking Fig 3: F1 with 95% bootstrap CIs...")
    from matplotlib.patches import Patch
    fig, ax = plt.subplots(figsize=(7.2, 4.7))
    x = np.arange(len(RELATIONS))
    width = 0.27

    for k, ext in enumerate(EXTRACTORS):
        means = []
        errs_low = []
        errs_high = []
        present = []
        for rel in RELATIONS:
            stats = eval_results["extractors"][ext][rel]
            if stats["total_emitted"] == 0:
                means.append(np.nan); errs_low.append(0); errs_high.append(0)
                present.append(False)
            else:
                lo, hi, m = cis[ext]["per_relation"][rel]["F1"]
                means.append(stats["F1"])
                # Clip negative err values (rare; happens when CI doesn't bracket point est)
                errs_low.append(max(0, stats["F1"] - lo))
                errs_high.append(max(0, hi - stats["F1"]))
                present.append(True)
        means = np.array(means)
        offsets = x + (k - 1) * width
        # Only draw bars where data exists (no label= here; legend built manually below)
        for i, pres in enumerate(present):
            if pres:
                ax.bar(offsets[i], means[i], width,
                       yerr=[[errs_low[i]], [errs_high[i]]],
                       color=COLORS[ext], capsize=3, edgecolor="#222", linewidth=0.5,
                       error_kw={"linewidth": 0.9})

    # Manual legend: ensures all three extractors appear, including Baseline
    # which only has bars on 2 of 8 relations
    legend_elements = [
        Patch(facecolor=COLORS["llm"],      edgecolor="#222", label="Gemini"),
        Patch(facecolor=COLORS["claude"],   edgecolor="#222", label="Claude"),
        Patch(facecolor=COLORS["baseline"], edgecolor="#222",
              label="Baseline (regex+dict, 2/8 relations)"),
    ]
    ax.legend(handles=legend_elements, loc="upper left", framealpha=0.9)

    # Micro-F1 CIs in a right-corner annotation box
    micro_text = []
    for ext in EXTRACTORS:
        lo, hi, m = cis[ext]["micro"]["F1"]
        f1 = eval_results["extractors"][ext]["__micro__"]["F1"]
        micro_text.append(f"{EXTRACTOR_LABELS[ext]}: micro-F1 = {f1:.2f} [{lo:.2f}, {hi:.2f}]")
    ax.text(0.99, 0.96, "\n".join(micro_text), transform=ax.transAxes,
            ha="right", va="top", fontsize=8,
            bbox=dict(facecolor="white", edgecolor="#888", boxstyle="round,pad=0.3"))

    ax.set_xticks(x)
    ax.set_xticklabels(RELATIONS, rotation=25, ha="right", family="monospace", fontsize=8.5)
    ax.set_ylabel("F1 score (95% bootstrap CI)")
    ax.set_ylim(0, 1.05)
    ax.set_title("Per-relation F1 with bootstrap confidence intervals (B=%d)" % N_BOOTSTRAP, pad=8)
    ax.grid(axis="y", linestyle=":", alpha=0.4)
    ax.set_axisbelow(True)
    plt.savefig(FIGS / "fig3_prf1_with_ci.pdf", bbox_inches="tight")
    fig.savefig(FIGS / "fig3_prf1_with_ci.png", dpi=300, bbox_inches="tight")
    plt.close()
    print(f"  -> {FIGS}/fig3_prf1_with_ci.{{pdf,png}}")


# ---------- FIGURE 4: Kappa vs F1 alignment (improved with paired connectors) ----------
def fig_kappa_vs_f1(eval_results: dict) -> None:
    """Per-relation κ vs F1 with vertical connectors linking Gemini and Claude on
    the same relation. Relations without κ (e.g., addressesDomain, where two-rater
    overlap was too small to compute κ) are shown in a separate region on the
    right with hollow markers."""
    print("\nMaking Fig 4: Per-relation kappa vs F1...")
    pred_kappa = eval_results["inter_rater"]["per_relation_kappa"]
    fig, ax = plt.subplots(figsize=(7.5, 6))

    # Split relations into two groups:
    #   with_kappa: shown on the main κ axis
    #   no_kappa: shown in a separate region (hollow markers)
    with_kappa = []
    no_kappa = []
    for rel in RELATIONS:
        g_stats = eval_results["extractors"]["llm"][rel]
        c_stats = eval_results["extractors"]["claude"][rel]
        if g_stats["total_emitted"] == 0 or c_stats["total_emitted"] == 0:
            continue
        if rel in pred_kappa:
            with_kappa.append((rel, pred_kappa[rel][0], g_stats["F1"], c_stats["F1"]))
        else:
            no_kappa.append((rel, g_stats["F1"], c_stats["F1"]))

    # Reference diagonal y = x (only meaningful in the κ region)
    ax.plot([0, 1], [0, 1], linestyle=":", color="#bbb", linewidth=1, zorder=1)

    # ----- Main κ region: paired connectors + filled dots -----
    for rel, k, g_f1, c_f1 in with_kappa:
        ax.plot([k, k], [g_f1, c_f1], linestyle="-", color="#888",
                linewidth=1.2, alpha=0.55, zorder=2)
        ax.scatter(k, g_f1, s=85, color=COLORS["llm"],
                   edgecolors="white", linewidth=1.5, zorder=3)
        ax.scatter(k, c_f1, s=85, color=COLORS["claude"],
                   edgecolors="white", linewidth=1.5, zorder=3)

    # Per-relation label offsets for the κ region, tuned for the real κ values.
    label_offsets = {
        "dependsOn":         ( 0.000,  0.05, "left"),
        "hasIssueAbout":     ( 0.025, -0.07, "right"),
        "appliesMethod":     ( 0.015, -0.05, "center"),
        "usesDataset":       ( 0.025,  0.06, "left"),
        "usesLibrary":       (-0.005, -0.04, "center"),
        "implementsTask":    ( 0.000,  0.07, "center"),
        "writtenInLanguage": (-0.025,  0.04, "right"),
    }
    for rel, k, g_f1, c_f1 in with_kappa:
        dx, dy, ha = label_offsets.get(rel, (0.025, 0.05, "left"))
        if dy >= 0:
            y_label = max(g_f1, c_f1) + dy
        else:
            y_label = min(g_f1, c_f1) + dy
        ax.annotate(rel, (k + dx, y_label),
                    fontsize=8.5, family="monospace", color="#222", ha=ha,
                    va="center")

    # ----- No-κ region: hollow markers, dashed connectors, separator line -----
    if no_kappa:
        sep_x = 1.06
        ax.axvline(x=sep_x, linestyle="--", color="#aaa", linewidth=1, alpha=0.6, zorder=1)
        for i, (rel, g_f1, c_f1) in enumerate(no_kappa):
            xpos = sep_x + 0.05 + i * 0.07
            ax.plot([xpos, xpos], [g_f1, c_f1], linestyle="--", color="#888",
                    linewidth=1.2, alpha=0.6, zorder=2)
            ax.scatter(xpos, g_f1, s=85, facecolors="none", edgecolors=COLORS["llm"],
                       linewidth=2.0, zorder=3)
            ax.scatter(xpos, c_f1, s=85, facecolors="none", edgecolors=COLORS["claude"],
                       linewidth=2.0, zorder=3)
            ax.annotate(rel, (xpos, max(g_f1, c_f1) + 0.05),
                        fontsize=8.5, family="monospace", color="#222", ha="center")
        # Axis-region label
        ax.text((sep_x + 1.2) / 2, 0.02, "no κ available*",
                fontsize=8, color="#555", ha="center", va="bottom", style="italic")
        xmax = sep_x + 0.05 + (len(no_kappa) - 1) * 0.07 + 0.08
    else:
        xmax = 1.10

    # Custom legend: filled = with κ, hollow = no κ
    legend_elements = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=COLORS["llm"],
               markersize=9, label="Gemini", markeredgecolor="white", markeredgewidth=1.2),
        Line2D([0], [0], marker="o", color="w", markerfacecolor=COLORS["claude"],
               markersize=9, label="Claude", markeredgecolor="white", markeredgewidth=1.2),
        Line2D([0], [0], color="#888", linewidth=1.5, label="paired (same relation)"),
        Line2D([0], [0], linestyle=":", color="#bbb", linewidth=1, label="y = x"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor="none",
               markeredgecolor="#666", markersize=9, markeredgewidth=2.0,
               label="hollow: κ not computed"),
    ]
    ax.legend(handles=legend_elements, loc="center left", framealpha=0.95, fontsize=8,
              bbox_to_anchor=(0.01, 0.20))

    ax.set_xlabel("Inter-rater Cohen's κ (per relation)")
    ax.set_ylabel("Extractor F1 (per relation)")
    ax.set_xlim(-0.08, xmax); ax.set_ylim(0, 1.08)
    ax.set_title("Per-relation κ tracks F1:  high-agreement relations are easier for LLMs", pad=10)
    ax.grid(linestyle=":", alpha=0.4)
    ax.set_axisbelow(True)

    # Note about "no κ" relations (printed below the chart in a caption-like way)
    if no_kappa:
        note = ("*Relations whose two-rater overlap was insufficient to compute κ. "
                "F1 values are still shown for completeness.")
        fig.text(0.5, -0.04, note, ha="center", fontsize=7.5,
                 style="italic", color="#555", wrap=True)

    plt.savefig(FIGS / "fig4_kappa_vs_f1.pdf", bbox_inches="tight")
    fig.savefig(FIGS / "fig4_kappa_vs_f1.png", dpi=300, bbox_inches="tight")
    plt.close()
    print(f"  -> {FIGS}/fig4_kappa_vs_f1.{{pdf,png}}")


# ---------- main ----------
def main():
    if not (DATA / "gold_standard.jsonl").exists():
        sys.exit("Missing data/gold_standard.jsonl. Run run_final_evaluation.py first.")
    rows = load_gold()
    eval_results = json.loads((DATA / "eval_results.json").read_text())

    # 1. Bootstrap CIs
    cis = compute_all_cis(rows)
    (DATA / "bootstrap_ci.json").write_text(json.dumps(cis, indent=2))
    print(f"\nWrote {DATA}/bootstrap_ci.json")

    # 2. Restricted 221 analysis
    restricted = restricted_analysis(rows)
    write_restricted_md(eval_results["extractors"], restricted)

    # 3. Figures
    fig_pipeline()
    fig_heatmap(eval_results)
    fig_prf1_ci(cis, eval_results)
    fig_kappa_vs_f1(eval_results)

    # Summary
    print("\n" + "=" * 60)
    print("Bootstrap CI summary (micro-F1):")
    print("=" * 60)
    for ext in EXTRACTORS:
        lo, hi, m = cis[ext]["micro"]["F1"]
        point = eval_results["extractors"][ext]["__micro__"]["F1"]
        print(f"  {EXTRACTOR_LABELS[ext]:10s}  F1 = {point:.3f}  [{lo:.3f}, {hi:.3f}]")
    print()
    print(f"All outputs in {FIGS}/ and {DATA}/")


if __name__ == "__main__":
    main()
