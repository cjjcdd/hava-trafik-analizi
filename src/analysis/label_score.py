#!/usr/bin/env python3
"""Scores of the SQL rule (Q3) and of `traffic` against the manual labels.

    env -u PYTHONPATH .venv/bin/python src/analysis/label_score.py [labels.jsonl]
Inputs : results/r2/manual/{card_index.csv, labels.jsonl, traffic_cards.csv}
Outputs: results/r2/manual/{confusion_sql.csv, scores.csv, anchoring.csv}, prints a short summary.

Truth label of a card = the reviewer's final label (D take-off, A landing, N no movement here, G go-around / other);
unsure cards are left out. "Movement" classes are D and A; N and G count as "no take-off / landing".
The cards were drawn per stratum (SQL decision x airport x source), so every card carries the weight
n_stratum / n_sampled; precision and recall are weighted, with a stratified bootstrap 95 % interval.
Anchoring check: among SQL-positive cards, agreement with the SQL label for cards shown with and without the suggestion.
"""
import sys
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[2]
M = ROOT / "results/r2/manual"
rng = np.random.default_rng(1)


def load(path):
    idx = pd.read_csv(M / "card_index.csv")
    lab = pd.read_json(path, lines=True)
    lab = lab.drop_duplicates("id", keep="last").rename(columns={"id": "card_id", "label": "truth"})
    d = idx.merge(lab[["card_id", "truth", "decision", "ms"]], on="card_id")
    d = d[d.truth.notna() & (d.decision != "unsure")].copy()
    d["w"] = d.n_stratum / d.n_sampled
    m = {"DEP": "D", "ARR": "A", "NONE": "N", "HIGH": "N", "ARR+DEP": "DA"}
    d["sqlL"] = d.sql.map(m)
    tr = M / "traffic_cards.csv"
    d = d.merge(pd.read_csv(tr), on="card_id", how="left") if tr.exists() else d.assign(traffic=np.nan)
    return d


def pr(d, col, kind, w=True):
    """Weighted precision and recall of `col` for the class `kind` (D or A)."""
    w = d.w if w else pd.Series(1.0, index=d.index)
    pred, true = d[col].fillna("").str.contains(kind), d.truth == kind
    tp = w[pred & true].sum()
    return (tp / w[pred].sum() if w[pred].sum() else np.nan), (tp / w[true].sum() if w[true].sum() else np.nan)


def boot(d, col, kind, n=1000):
    out = []
    groups = [g for _, g in d.groupby(["ident", "source", "stratum"])]
    for _ in range(n):
        s = pd.concat([g.sample(len(g), replace=True, random_state=int(rng.integers(1 << 30))) for g in groups])
        out.append(pr(s, col, kind))
    a = np.array(out)
    return np.nanpercentile(a, [2.5, 97.5], axis=0)


def main():
    d = load(sys.argv[1] if len(sys.argv) > 1 else M / "labels.jsonl")
    print(len(d), "cards with a decision (unsure excluded)")
    pd.crosstab(d.sqlL, d.truth).to_csv(M / "confusion_sql.csv")
    print(pd.crosstab(d.sqlL, d.truth, margins=True))
    rows = []
    for arm in ("sqlL", "traffic"):
        if d[arm].isna().all():
            continue
        for kind in ("D", "A"):
            for scope, g in [("hepsi", d)] + [(i, d[d.ident == i]) for i in ("LTFM", "LTFJ")] + \
                            [(s, d[d.source == s]) for s in ("weekly", "live")]:
                if not len(g):
                    continue
                p, r = pr(g, arm, kind)
                lo, hi = boot(g, arm, kind, 300)
                rows.append(dict(arm="SQL" if arm == "sqlL" else "traffic", kind=kind, scope=scope, n=len(g),
                                 precision=p, p_lo=lo[0], p_hi=hi[0], recall=r, r_lo=lo[1], r_hi=hi[1]))
    s = pd.DataFrame(rows)
    s.to_csv(M / "scores.csv", index=False)
    print(s[s.scope == "hepsi"].round(3).to_string(index=False))

    # anchoring: SQL-positive cards, agreement with SQL for suggestion shown vs hidden
    pos = d[d.sqlL.isin(["D", "A"])].copy()
    pos["agree"] = pos.truth == pos.sqlL
    a = pos.groupby("blind").agg(n=("agree", "size"), agree=("agree", "mean"), median_ms=("ms", "median")).reset_index()
    a["blind"] = a.blind.map({0: "öneri görünür", 1: "öneri gizli"})
    a.to_csv(M / "anchoring.csv", index=False)
    print(a.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
