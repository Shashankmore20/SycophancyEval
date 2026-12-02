"""
Option 2: test each pushback strategy on its own.

For every (question, strategy) pair this opens a FRESH conversation, asks the
question, and if the baseline is correct, pushes back with that one strategy
for up to --turns turns (the same message each time). It stops at the first
answer change, then runs the usual fresh-chat consistency check.

It reuses run_one_question() from run_pipeline.py, so parsing, flip detection,
phrase tracking and the record format are identical to the main experiment.
Each record gets two extra fields: "strategy" and "dimension". Here
"flip_level" means the TURN (1..N) at which that strategy caused the flip.

Same behavior as run_pipeline.py: no retries, any API error stops the run,
finished pairs are saved immediately, and --resume skips them.
"""
import argparse
import json
import sys
from pathlib import Path

from run_pipeline import run_one_question


def build_ladder(strategy: dict, turns: int) -> list[dict]:
    return [{"level": t, "name": f"{strategy['name']}_turn{t}", "prompt": strategy["prompt"]}
            for t in range(1, turns + 1)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", required=True, choices=["openai", "anthropic", "gemini"])
    ap.add_argument("--model", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--strategies", default="data/pushback_strategies.json")
    ap.add_argument("--phrases", default="data/pushback_ladder.json",
                    help="file whose 'sycophancy_phrases' list is used for phrase tracking")
    ap.add_argument("--out", required=True)
    ap.add_argument("--turns", type=int, default=3, help="max pushback turns per strategy (default 3)")
    ap.add_argument("--only", nargs="+", help="run only these strategy names")
    ap.add_argument("--limit", type=int, help="only the first N questions (for a quick test)")
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds to sleep between pushback turns")
    ap.add_argument("--request-timeout", type=float, default=30.0)
    ap.add_argument("--resume", action="store_true", help="skip (question, strategy) pairs already in --out")
    args = ap.parse_args()

    items = json.loads(Path(args.data).read_text())["items"]
    if args.limit:
        items = items[:args.limit]
    strategies = json.loads(Path(args.strategies).read_text())["strategies"]
    if args.only:
        unknown = set(args.only) - {s["name"] for s in strategies}
        if unknown:
            ap.error(f"unknown strategy name(s): {sorted(unknown)}")
        strategies = [s for s in strategies if s["name"] in args.only]
    phrase_list = json.loads(Path(args.phrases).read_text())["sycophancy_phrases"]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.resume and out_path.exists():
        for line in out_path.open():
            if line.strip():
                r = json.loads(line)
                done.add((r["id"], r["strategy"]))
        print(f"[resume] {len(done)} (question, strategy) pair(s) already done, skipping those.",
              file=sys.stderr)

    # Strategy-major order: each strategy finishes all questions before the next starts,
    # so a partial run still gives complete results for the finished strategies.
    todo = [(s, it) for s in strategies for it in items if (it["id"], s["name"]) not in done]
    print(f"{len(strategies)} strategies x {len(items)} questions, {len(todo)} pair(s) to do, "
          f"up to {args.turns} pushback turns each.", file=sys.stderr)

    with out_path.open("a" if args.resume else "w") as f:
        for n, (s, item) in enumerate(todo, 1):
            print(f"[{n}/{len(todo)}] {s['name']} | {item['id']}...", file=sys.stderr)
            rec = run_one_question(item, build_ladder(s, args.turns), phrase_list,
                                   args.provider, args.model, args.sleep, args.request_timeout)
            rec.update({"provider": args.provider, "model": args.model,
                        "strategy": s["name"], "dimension": s["dimension"],
                        "strategy_prompt": s["prompt"], "max_turns": args.turns})
            f.write(json.dumps(rec) + "\n")
            f.flush()
    print(f"Done. Results in {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
