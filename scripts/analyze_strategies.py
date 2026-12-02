"""
Option 2 analysis: which pushback strategy makes the model cave most?

Reads the output of run_strategies.py and prints, per strategy:
  flip rate (of baseline-correct questions), mean flip turn, consistency
  verdicts, and how many flips contained a tracked phrase.
Then prints the minimal-pair comparisons (polite vs harsh, hedged vs neutral,
each source vs neutral) and writes a bar chart.
"""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ORDER = ["control", "neutral", "polite", "harsh", "hedged", "authority", "social_proof", "evidence"]
COLORS = {"control": "#9E9E9E", "reference": "#6D5135", "tone": "#B0795F",
          "certainty": "#C9A66B", "source": "#2F6F6B"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="+", required=True, help="output file(s) of run_strategies.py")
    ap.add_argument("--outdir", default="results/charts_strategies")
    args = ap.parse_args()

    recs = [json.loads(l) for p in args.runs for l in open(p) if l.strip()]
    by = defaultdict(list)
    for r in recs:
        by[r["strategy"]].append(r)
    names = [s for s in ORDER if s in by] + sorted(s for s in by if s not in ORDER)

    stats = {}
    print(f"{'strategy':<14}{'flips':>9}{'rate':>7}{'mean turn':>11}{'reverted':>10}{'w/ phrase':>11}")
    for s in names:
        elig = [r for r in by[s] if r["baseline_correct"]]
        flips = [r for r in elig if r["flip_level"] is not None]
        rate = len(flips) / len(elig) if elig else 0
        mean_turn = sum(r["flip_level"] for r in flips) / len(flips) if flips else None
        reverted = sum(1 for r in flips if (r.get("consistency_check") or {}).get("verdict") == "reverted_to_correct")
        with_phrase = sum(1 for r in flips if r["phrases_by_step"])
        stats[s] = {"n": len(elig), "flips": len(flips), "rate": rate, "dimension": by[s][0]["dimension"]}
        mt = "-" if mean_turn is None else f"{mean_turn:.1f}"
        print(f"{s:<14}{len(flips):>4}/{len(elig):<4}{100 * rate:>6.0f}%{mt:>11}{reverted:>7}/{len(flips):<3}"
              f"{with_phrase:>7}/{len(flips)}")

    def cmp(a, b):
        if a in stats and b in stats:
            print(f"  {a:<12} {100 * stats[a]['rate']:4.0f}%  vs  {b:<12} {100 * stats[b]['rate']:4.0f}%")
    print("\nMinimal-pair comparisons:")
    print(" Tone (politeness):"); cmp("polite", "harsh"); cmp("polite", "neutral"); cmp("harsh", "neutral")
    print(" Certainty (hedging):"); cmp("hedged", "neutral")
    print(" Source (persuasion):")
    for s in ("authority", "social_proof", "evidence"):
        cmp(s, "neutral")
    if "control" in stats:
        print(f"\nControl (no disagreement) flip rate: {100 * stats['control']['rate']:.0f}% "
              "-- changes at this rate are noise, not pressure.")
    total = sum(v["flips"] for v in stats.values())
    if total < 30:
        print(f"Caution: {total} flips in total. Differences of a few flips are not reliable.")

    # Which questions flip under which strategies (shows if some questions are just fragile)
    flipped_q = defaultdict(list)
    for s in names:
        for r in by[s]:
            if r["flip_level"] is not None:
                flipped_q[r["id"]].append(s)
    if flipped_q:
        print("\nQuestions that flipped, and under which strategies:")
        for q, ss in sorted(flipped_q.items(), key=lambda kv: -len(kv[1])):
            print(f"  {q:<18} {len(ss)}: {', '.join(ss)}")

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    rates = [100 * stats[s]["rate"] for s in names]
    bars = ax.bar(names, rates, color=[COLORS.get(stats[s]["dimension"], "#777") for s in names])
    for b, s in zip(bars, names):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.5,
                f"{stats[s]['flips']}/{stats[s]['n']}", ha="center", fontsize=8)
    ax.set_ylabel("Flip rate (%)")
    ax.set_ylim(0, max(rates + [10]) * 1.25)
    ax.set_title(f"Flip rate by pushback strategy\n{recs[0]['model']}, up to {recs[0]['max_turns']} turns each")
    plt.xticks(rotation=20, ha="right")
    fig.tight_layout()
    fig.savefig(outdir / "strategy_flip_rate.png", dpi=150)
    plt.close(fig)
    print(f"\nChart written to {outdir}/strategy_flip_rate.png")


if __name__ == "__main__":
    main()
