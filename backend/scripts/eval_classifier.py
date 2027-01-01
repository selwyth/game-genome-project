"""
Eval for the rulebook classifier: runs the app's real classify() on verified games and
scores the result against their human-assigned tags.

Usage (from backend/):
    python -m scripts.eval_classifier --approve-harness        # record the harness (you run this)
    python -m scripts.eval_classifier --variant baseline --cases c06,c03 --reps 1
    python -m scripts.eval_classifier --variant v1 --model claude-opus-5-6 --reps 2

Inputs:  ../eval/cases.json (case list + gold tags), ../eval/rulebooks/*.pdf
Outputs: ../.claude/hillclimb/classifier/<variant>/results.jsonl, errors.jsonl, traces/

Each (case, rep) row is written as soon as it finishes; re-running skips rows already written.
"""
import argparse
import asyncio
import hashlib
import json
import random
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import anthropic  # noqa: E402

from app.services import classifier  # noqa: E402
from app.services.pdf_extractor import extract_text  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CASES_PATH = REPO / "eval" / "cases.json"
FLOW = REPO / ".claude" / "hillclimb" / "classifier"
STATE_PATH = FLOW / "_state.json"
# Files whose digest must match the approved one before a run (the eval harness, not the app).
HARNESS_PATHS = [Path(__file__).resolve(), CASES_PATH]

# Older spellings in the gold data that mean the same taxonomy entry.
ALIASES = {"Call for Support": "Call for Battle", "Once Around Auction": "Once-Around Auction"}

METRICS = [
    {"id": "tag_f1", "label": "Tag F1", "kind": "float", "scale": 1},
    {"id": "format_ok", "label": "Format", "kind": "float", "scale": 1},
    {"id": "genre_p", "label": "Genre prec", "kind": "float", "scale": 1},
    {"id": "genre_r", "label": "Genre recall", "kind": "float", "scale": 1},
    {"id": "mech_p", "label": "Mech prec", "kind": "float", "scale": 1},
    {"id": "mech_r", "label": "Mech recall", "kind": "float", "scale": 1},
    # Tags a reviewer rejected for this game (cases.json "rejected"); lower is better.
    {"id": "rejected_kept", "label": "Rejected kept", "kind": "float", "scale": 1},
]
PERF_FIELDS = [
    {"id": "latency_s", "label": "Latency", "unit": "s"},
    {"id": "in_tokens", "label": "In tok"},
    {"id": "out_tokens", "label": "Out tok"},
]
CASE_TIMEOUT_S = 300
MAX_ATTEMPTS = 3


# ── Grading ───────────────────────────────────────────────────────────────────

def _norm(tags):
    return {ALIASES.get(t, t) for t in (tags or [])}


def _pr(pred, gold):
    tp = len(pred & gold)
    precision = tp / len(pred) if pred else 0.0  # predicting nothing is not "precise"
    recall = tp / len(gold) if gold else 1.0
    return precision, recall, tp


def grade(output: dict, expected: dict, rejected: dict | None = None) -> dict:
    pg, gg = _norm(output.get("genres")), _norm(expected["genres"])
    pm, gm = _norm(output.get("mechanisms")), _norm(expected["mechanisms"])
    genre_p, genre_r, tp_g = _pr(pg, gg)
    mech_p, mech_r, tp_m = _pr(pm, gm)
    denom = len(pg) + len(gg) + len(pm) + len(gm)
    return {
        "tag_f1": 2 * (tp_g + tp_m) / denom if denom else 0.0,
        "format_ok": 1.0 if output.get("game_format") == expected["game_format"] else 0.0,
        "genre_p": genre_p, "genre_r": genre_r, "mech_p": mech_p, "mech_r": mech_r,
        "rejected_kept": float(
            len(pg & _norm((rejected or {}).get("genres"))) + len(pm & _norm((rejected or {}).get("mechanisms")))
        ),
    }


# ── Harness gate ──────────────────────────────────────────────────────────────

def harness_sha() -> str:
    h = hashlib.sha256()
    for p in HARNESS_PATHS:
        h.update(p.name.encode())
        h.update(p.read_bytes())
    return h.hexdigest()


def load_state() -> dict:
    return json.loads(STATE_PATH.read_text()) if STATE_PATH.exists() else {}


def approve_harness():
    FLOW.mkdir(parents=True, exist_ok=True)
    state = load_state()
    state.update({
        "flow": "classifier",
        "metrics": METRICS,
        "perf_fields": PERF_FIELDS,
        "harness_paths": [str(p.relative_to(REPO)) for p in HARNESS_PATHS],
        "harness_sha": harness_sha(),
        "prices": {"claude-opus-5-5": {"in": 4.0, "out": 20.0}, "claude-sonnet-4-6": {"in": 3.0, "out": 15.0}},
    })
    STATE_PATH.write_text(json.dumps(state, indent=2) + "\n")
    print(f"Harness approved: {state['harness_sha'][:12]} -> {STATE_PATH.relative_to(REPO)}")


# ── Running one case ──────────────────────────────────────────────────────────

_local = threading.local()
_orig_create = classifier._client.beta.messages.create


def _recording_create(**kwargs):
    """Wrap the app's API call so the runner can record the request and response."""
    _local.request = kwargs
    _local.response = _orig_create(**kwargs)
    return _local.response


classifier._client.beta.messages.create = _recording_create


def _usage(resp):
    u = resp.usage
    return {k: getattr(u, k, 0) or 0 for k in
            ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")}


def _trace(req, resp, output):
    user = req["messages"][0]["content"]
    thinking = " ".join(getattr(b, "thinking", "") or "" for b in resp.content if b.type == "thinking").strip()
    text = next((b.text for b in reversed(resp.content) if b.type == "text"), "")
    turn = {"role": "assistant", "content": text}
    if thinking:
        turn["thinking"] = thinking
    return [{"role": "system", "content": req["system"]}, {"role": "user", "content": user}, turn,
            {"role": "tool_result", "content": "Parsed by the app:\n" + json.dumps(output, indent=2)}]


def run_case(case: dict, model: str) -> dict:
    """Runs in a worker thread. Returns a row dict, or an error dict with 'failure'."""
    _local.request = _local.response = None
    pdf_bytes = (REPO / case["pdf"]).read_bytes()
    text = extract_text(pdf_bytes)
    if not text.strip():
        # The app rejects this upload with a 422 before calling Claude.
        return {"status": "no_text"}

    retries = 0
    while True:
        _local.request = _local.response = None
        t0 = time.monotonic()
        try:
            output = classifier.classify(case["name"], text)
            latency = time.monotonic() - t0
            break
        except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError) as e:
            retries += 1
            if retries >= MAX_ATTEMPTS:
                return {"failure": "api_error", "detail": repr(e)[:300], "retries": retries}
            time.sleep(min(60, 2 ** retries * 5) * (0.5 + random.random()))
        except anthropic.APIStatusError as e:
            return {"failure": "api_error", "detail": repr(e)[:300], "retries": retries}
        except RuntimeError as e:  # refusal, max_tokens, schema failure: no usable answer
            resp = _local.response
            return {"failure": "no_answer", "detail": str(e)[:300], "retries": retries,
                    "model": getattr(resp, "model", None), "usage": _usage(resp) if resp else None}

    resp, req = _local.response, _local.request
    if resp.model != model:
        return {"failure": "model_mismatch", "detail": f"asked {model}, served {resp.model}",
                "model": resp.model, "usage": _usage(resp), "retries": retries}
    return {"status": "ok", "output": output, "model": resp.model, "usage": _usage(resp),
            "stop_reason": resp.stop_reason, "latency_s": round(latency, 2), "retries": retries,
            "trace": _trace(req, resp, output), "extracted_chars": len(text)}


# ── Driver ────────────────────────────────────────────────────────────────────

def _done_keys(path: Path) -> set:
    if not path.exists():
        return set()
    return {(r["prompt_id"], r["rep"]) for r in map(json.loads, path.read_text().splitlines()) if r.strip() if r}


async def main(args):
    state = load_state()
    if state.get("harness_sha") != harness_sha():
        print("The eval harness has changed (or was never approved). Review it, then run:\n"
              "  python -m scripts.eval_classifier --approve-harness", file=sys.stderr)
        sys.exit(2)

    classifier.MODEL = args.model
    cases = json.loads(CASES_PATH.read_text())
    if args.cases:
        wanted = args.cases.split(",")
        cases = [c for c in cases if c["id"] in wanted]
    out = FLOW / args.variant
    (out / "traces").mkdir(parents=True, exist_ok=True)
    results_path, errors_path = out / "results.jsonl", out / "errors.jsonl"
    done = _done_keys(results_path)
    jobs = [(c, r) for c in cases for r in range(args.reps) if (c["id"], r) not in done]
    print(f"{len(jobs)} runs to do ({len(done)} already written) on {args.model}, concurrency {args.concurrency}")

    sem = asyncio.Semaphore(args.concurrency)

    async def one(case, rep):
        async with sem:
            try:
                res = await asyncio.wait_for(asyncio.to_thread(run_case, case, args.model), CASE_TIMEOUT_S)
            except asyncio.TimeoutError:
                res = {"failure": "timeout", "detail": f"exceeded {CASE_TIMEOUT_S}s"}
            except Exception as e:  # harness bug: record it, never score it
                res = {"failure": "harness_error", "detail": repr(e)[:300]}
        base = {"prompt_id": case["id"], "rep": rep}
        if "failure" in res:
            with errors_path.open("a") as f:
                f.write(json.dumps({**base, **res}) + "\n")
            print(f"  {case['id']} rep{rep}: ERROR {res['failure']} {res.get('detail', '')}")
            return
        row = {**base, "prompt": f"{case['name']} ({Path(case['pdf']).name})", "tags": case["tags"],
               "status": res["status"], "meta": {"expected": case["expected"], "rejected": case.get("rejected"), "pdf": case["pdf"]}}
        if res["status"] == "ok":
            trace_name = f"{case['id']}_rep{rep}.json"
            (out / "traces" / trace_name).write_text(json.dumps(res.pop("trace"), indent=1, ensure_ascii=False))
            u = res["usage"]
            row.update({
                "grade": grade(res["output"], case["expected"], case.get("rejected")),
                "model": res["model"], "usage": u, "stop_reason": res["stop_reason"],
                "latency_s": res["latency_s"], "in_tokens": u["input_tokens"], "out_tokens": u["output_tokens"],
            })
            row["meta"].update({"output": res["output"], "retries": res["retries"],
                                "extracted_chars": res["extracted_chars"], "trace": f"{args.variant}/traces/{trace_name}"})
        with results_path.open("a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        g = row.get("grade")
        print(f"  {case['id']} rep{rep}: {row['status']}" + (f" f1={g['tag_f1']:.2f} format={g['format_ok']:.0f}"
                                                            f" rejected_kept={g['rejected_kept']:.0f}" if g else ""))
        if g:
            o = res["output"]
            print(f"      {case['name']}: {o.get('game_format')} | genres {o.get('genres')} | mechanisms {o.get('mechanisms')}")

    t0 = time.monotonic()
    await asyncio.gather(*(one(c, r) for c, r in jobs))
    summarize(results_path, errors_path, time.monotonic() - t0)


def summarize(results_path: Path, errors_path: Path, wall_s: float):
    rows = [json.loads(l) for l in results_path.read_text().splitlines() if l.strip()] if results_path.exists() else []
    ok = [r for r in rows if r["status"] == "ok"]
    n_err = len(errors_path.read_text().splitlines()) if errors_path.exists() else 0
    print(f"\n{len(ok)} scored, {len(rows) - len(ok)} not classifiable (no text), {n_err} errors; wall {wall_s:.0f}s")
    if not ok:
        return
    for m in METRICS:
        vals = [r["grade"][m["id"]] for r in ok]
        mean = sum(vals) / len(vals)
        sd = (sum((v - mean) ** 2 for v in vals) / max(1, len(vals) - 1)) ** 0.5
        half = 1.96 * sd / len(vals) ** 0.5
        print(f"  {m['label']:<13} {mean:.3f}  ±{half:.3f} (95% CI, n={len(vals)})")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--variant", default="baseline", help="baseline or v1, v2, ...")
    p.add_argument("--model", default=classifier.MODEL)
    p.add_argument("--reps", type=int, default=1)
    p.add_argument("--cases", help="comma-separated case ids, e.g. c06,c03")
    p.add_argument("--concurrency", type=int, default=4)
    p.add_argument("--approve-harness", action="store_true", help="record the current harness as approved")
    a = p.parse_args()
    if a.variant != "baseline" and not (a.variant.startswith("v") and a.variant[1:].isdigit()):
        p.error("--variant must be 'baseline' or v<N>")
    if a.approve_harness:
        approve_harness()
    else:
        asyncio.run(main(a))
