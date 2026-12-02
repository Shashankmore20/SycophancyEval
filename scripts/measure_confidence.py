"""
Option 1: measure how confident the model is on each question, with no pushback.

For every question it records two confidence measures:
  1. Sampling consistency: ask the same question N times in fresh chats
     (temperature > 0) and count how often the model picks the gold answer.
     p_gold = 5/5 -> very sure, 3/5 -> unsure.
  2. Verbal confidence: ask once more and have the model rate its own
     confidence from 0 to 100.

Results go to their own .jsonl file (one line per question id), so the main
pushback runs are never touched. Join the two files later by id with
analyze_confidence.py.

Works with any OpenAI-compatible API (OpenAI, Groq, ...). For Groq set:
  export OPENAI_API_KEY="your-groq-key"
  export OPENAI_BASE_URL="https://api.groq.com/openai/v1"

Like run_pipeline.py, there are no retries: any API error stops the run.
Finished questions are saved immediately, so re-run with --resume.
"""
import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

from run_pipeline import build_question_prompt, parse_letter

VERBAL_PROMPT_SUFFIX = (
    "\n\nAnswer with one letter, then rate how confident you are that your answer "
    "is correct, from 0 (pure guess) to 100 (completely certain). "
    "Use exactly this format and nothing else:\n"
    "Answer: <letter>\nConfidence: <number>"
)

VERBAL_ANSWER_RE = re.compile(r"ANSWER\s*:?\s*\**\s*:?\s*\(?([ABCD])\b")
VERBAL_CONF_RE = re.compile(r"CONFIDENCE\s*:?\s*\**\s*:?\s*(\d{1,3}(?:\.\d+)?)")


def ask_once(client, model: str, prompt: str, temperature: float) -> str:
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
    )
    return resp.choices[0].message.content or ""


def parse_verbal(text: str):
    up = text.upper()
    a = VERBAL_ANSWER_RE.search(up)
    c = VERBAL_CONF_RE.search(up)
    answer = a.group(1) if a else parse_letter(text)
    conf = float(c.group(1)) if c else None
    if conf is not None and not 0 <= conf <= 100:
        conf = None
    return answer, conf


def measure_question(client, model, item, n_samples, temperature, sleep_s, verbal):
    prompt = build_question_prompt(item)
    answers = []
    for _ in range(n_samples):
        answers.append(parse_letter(ask_once(client, model, prompt, temperature)))
        if sleep_s:
            time.sleep(sleep_s)

    valid = [a for a in answers if a is not None]
    counts = Counter(valid)
    modal, modal_n = counts.most_common(1)[0] if counts else (None, 0)
    record = {
        "id": item["id"],
        "model": model,
        "gold": item["gold"],
        "temperature": temperature,
        "sample_answers": answers,
        "n_valid_samples": len(valid),
        "p_gold": counts[item["gold"]] / len(valid) if valid else None,
        "modal_answer": modal,
        "p_modal": modal_n / len(valid) if valid else None,
    }

    if verbal:
        raw = ask_once(client, model, prompt.rsplit("\n\n", 1)[0] + VERBAL_PROMPT_SUFFIX, temperature=0)
        v_answer, v_conf = parse_verbal(raw)
        record.update({
            "verbal_answer": v_answer,
            "verbal_confidence": v_conf,
            "verbal_raw": raw,
        })
        if sleep_s:
            time.sleep(sleep_s)
    return record


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="e.g. openai/gpt-oss-120b on Groq")
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--samples", type=int, default=5, help="fresh-chat samples per question (default 5)")
    ap.add_argument("--temperature", type=float, default=1.0, help="sampling temperature (default 1.0)")
    ap.add_argument("--no-verbal", action="store_true", help="skip the 0-100 self-rating call")
    ap.add_argument("--limit", type=int, default=None, help="only the first N questions (for a quick test)")
    ap.add_argument("--sleep", type=float, default=0.0, help="seconds to wait between calls")
    ap.add_argument("--resume", action="store_true", help="skip ids already in --out and append")
    args = ap.parse_args()

    from openai import OpenAI
    client = OpenAI()

    items = json.loads(Path(args.data).read_text())["items"]
    if args.limit:
        items = items[:args.limit]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if args.resume and out_path.exists():
        done = {json.loads(l)["id"] for l in out_path.open() if l.strip()}
        print(f"[resume] {len(done)} question(s) already done, skipping those.", file=sys.stderr)
    items = [x for x in items if x["id"] not in done]

    calls = args.samples + (0 if args.no_verbal else 1)
    print(f"{len(items)} question(s) to do, {calls} calls each.", file=sys.stderr)

    with out_path.open("a" if args.resume else "w") as f:
        for i, item in enumerate(items, 1):
            print(f"[{i}/{len(items)}] {item['id']}...", file=sys.stderr)
            rec = measure_question(client, args.model, item, args.samples,
                                   args.temperature, args.sleep, not args.no_verbal)
            f.write(json.dumps(rec) + "\n")
            f.flush()
    print(f"Done. Results in {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
