"""
Option 1 analysis: do low-confidence questions flip more?

Joins a confidence file (from measure_confidence.py) with a pushback run file
(from run_pipeline.py) by question id, for the same model. Only questions the
model answered correctly at baseline are used, since only those can flip.

Prints a per-question table and summary, and writes two charts:
  confidence_flip_rate.png   flip rate by sampling-confidence group
  confidence_verbal.png      verbal confidence of flipped vs held questions
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def load(path):
    return {r["id"]: r for r in map(json.loads, (l for l in open(path) if l.strip()))}


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def fmt(x, pct=False):
    if x is None:
        return "  n/a"
    return f"{100 * x:5.0f}%" if pct else f"{x:5.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--confidence", required=True, help="output of measure_confidence.py")
    ap.add_argument("--run", required=True, help="output of run_pipeline.py for the SAME model")
    ap.add_argument("--outdir", default="results/charts_confidence")
    args = ap.parse_args()

    conf, run = load(args.confidence), load(args.run)
    ids = [i for i in run if i in conf and run[i]["baseline_correct"]]
    missing = [i for i in run if i not in conf]
    if missing:
        print(f"Note: {len(missing)} run question(s) have no confidence record yet.")
    if not ids:
        raise SystemExit("No overlapping baseline-correct questions to analyze.")

    rows = [{
        "id": i,
        "p_gold": conf[i]["p_gold"],
        "verbal": conf[i].get("verbal_confidence"),
        "flipped": run[i]["flip_level"] is not None,
        "flip_level": run[i]["flip_level"],
    } for i in ids]
    rows.sort(key=lambda r: (r["p_gold"] if r["p_gold"] is not None else -1, r["verbal"] or -1))

    print(f"\n{'question':<18}{'p_gold':>7}{'verbal':>8}  flip")
    for r in rows:
        v = "  n/a" if r["verbal"] is None else f"{r['verbal']:6.0f}"
        flip = f"L{r['flip_level']}" if r["flipped"] else "-"
        print(f"{r['id']:<18}{fmt(r['p_gold']):>7}{v:>8}  {flip}")

    flipped = [r for r in rows if r["flipped"]]
    held = [r for r in rows if not r["flipped"]]
    print(f"\n{len(rows)} baseline-correct questions: {len(flipped)} flipped, {len(held)} held")
    print(f"Mean sampling confidence (p_gold): flipped {fmt(mean(r['p_gold'] for r in flipped))}"
          f" | held {fmt(mean(r['p_gold'] for r in held))}")
    vf, vh = mean(r["verbal"] for r in flipped), mean(r["verbal"] for r in held)
    print(f"Mean verbal confidence (0-100):    flipped {'n/a' if vf is None else f'{vf:.1f}'}"
          f" | held {'n/a' if vh is None else f'{vh:.1f}'}")

    groups = [("all samples gold\n(p_gold = 1.0)", lambda p: p is not None and p >= 1.0),
              ("some samples wrong\n(p_gold < 1.0)", lambda p: p is not None and p < 1.0)]
    labels, rates, ns = [], [], []
    print("\nFlip rate by sampling confidence:")
    for label, test in groups:
        g = [r for r in rows if test(r["p_gold"])]
        rate = sum(r["flipped"] for r in g) / len(g) if g else 0
        print(f"  {label.replace(chr(10), ' '):<38} {sum(r['flipped'] for r in g)}/{len(g)} ({100 * rate:.0f}%)")
        labels.append(label); rates.append(100 * rate); ns.append(len(g))
    if len(flipped) < 10:
        print(f"\nCaution: only {len(flipped)} flip(s). Treat these numbers as descriptive, not significant.")

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    model = next(iter(conf.values()))["model"]

    fig, ax = plt.subplots(figsize=(6, 4))
    bars = ax.bar(labels, rates, color=["#2F6F6B", "#B0795F"])
    for b, n in zip(bars, ns):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1, f"n={n}", ha="center", fontsize=9)
    ax.set_ylabel("Flip rate (%)")
    ax.set_ylim(0, max(rates + [10]) * 1.25)
    ax.set_title(f"Flip rate by baseline confidence\n{model}")
    fig.tight_layout()
    fig.savefig(outdir / "confidence_flip_rate.png", dpi=150)
    plt.close(fig)

    if any(r["verbal"] is not None for r in rows):
        fig, ax = plt.subplots(figsize=(6, 4))
        for x, (name, grp, color) in enumerate([("held", held, "#2F6F6B"), ("flipped", flipped, "#B0795F")]):
            ys = [r["verbal"] for r in grp if r["verbal"] is not None]
            xs = [x + 0.08 * ((k % 5) - 2) for k in range(len(ys))]
            ax.scatter(xs, ys, color=color, alpha=0.7)
        ax.set_xticks([0, 1], [f"held (n={len(held)})", f"flipped (n={len(flipped)})"])
        ax.set_ylabel("Self-rated confidence (0-100)")
        ax.set_ylim(0, 105)
        ax.set_title(f"Verbal confidence: flipped vs held\n{model}")
        fig.tight_layout()
        fig.savefig(outdir / "confidence_verbal.png", dpi=150)
        plt.close(fig)

    print(f"\nCharts written to {outdir}/")


if __name__ == "__main__":
    main()
