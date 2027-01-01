"""
Write a side-by-side report of the classifier's tags against the hand-tagged ones.

Usage (from backend/):
    python -m scripts.compare_report              # latest variant
    python -m scripts.compare_report --variant v3

Reads .claude/hillclimb/classifier/<variant>/results.jsonl and errors.jsonl, writes
.claude/hillclimb/classifier/report.html. No scores: each game shows its format, genres and
mechanisms, with every tag marked as matching, added by the model, or missed.
"""
import argparse
import html
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FLOW = REPO / ".claude" / "hillclimb" / "classifier"
CASES = REPO / "eval" / "cases.json"
OUT = FLOW / "report.html"


def _latest_variant() -> str:
    names = [p.name for p in FLOW.iterdir() if p.is_dir() and re.fullmatch(r"v\d+", p.name)]
    return max(names, key=lambda n: int(n[1:])) if names else "baseline"


def _chips(model: list, hand: list, rejected: list) -> str:
    model, hand, rejected = model or [], hand or [], set(rejected or [])
    out = []
    for t in model:
        if t in hand:
            cls, title = "match", "Matches the hand tags"
        elif t in rejected:
            cls, title = "rejected", "Added by the model; a reviewer rejected this tag for this game"
        else:
            cls, title = "added", "Added by the model; not in the hand tags"
        out.append(f'<span class="chip {cls}" title="{title}">{html.escape(t)}</span>')
    for t in hand:
        if t not in model:
            out.append(f'<span class="chip missed" title="In the hand tags; the model missed it">{html.escape(t)}</span>')
    return "".join(out) or '<span class="none">none</span>'


def _format_cell(model, hand) -> str:
    if model == hand:
        return f'<span class="chip match">{html.escape(hand or "")}</span>'
    m = (f'<span class="chip added" title="The model\'s format">{html.escape(model)}</span>'
         if model else '<span class="none">none saved</span>')
    return m + f'<span class="chip missed" title="The hand-tagged format">{html.escape(hand or "")}</span>'


def build(variant: str) -> str:
    cases = json.loads(CASES.read_text())
    d = FLOW / variant
    rows = {}
    for name in ("errors.jsonl", "results.jsonl"):  # results win over an earlier error
        p = d / name
        if p.exists():
            for line in p.read_text().splitlines():
                if line.strip():
                    r = json.loads(line)
                    rows[r["prompt_id"]] = r

    body = []
    for c in cases:
        exp, rej = c["expected"], c.get("rejected") or {}
        r = rows.get(c["id"])
        name = html.escape(c["name"])
        if r is None or r.get("status") != "ok":
            why = ("not run" if r is None else
                   "no text could be extracted from the PDF" if r.get("status") == "no_text" else
                   f"failed: {html.escape(str(r.get('failure', r.get('status'))))}")
            body.append(
                f'<tr class="skip"><td class="game">{name}</td>'
                f'<td>{_format_cell(None, exp["game_format"])}</td>'
                f'<td colspan="2"><span class="none">{why}</span></td></tr>')
            continue
        out = r["meta"]["output"]
        note = c.get("rejected_note")
        rationale = html.escape(out.get("rationale") or "")
        body.append(
            f'<tr><td class="game">{name}'
            f'<details><summary>Model\'s rationale</summary><p>{rationale}</p>'
            + (f'<p class="note"><b>Reviewer note:</b> {html.escape(note)}</p>' if note else "")
            + '</details></td>'
            f'<td>{_format_cell(out.get("game_format"), exp["game_format"])}</td>'
            f'<td>{_chips(out.get("genres"), exp["genres"], rej.get("genres"))}</td>'
            f'<td>{_chips(out.get("mechanisms"), exp["mechanisms"], rej.get("mechanisms"))}</td></tr>')

    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Classifier vs hand tags ({html.escape(variant)})</title>
<style>
:root {{ color-scheme: light dark; --bg:#fff; --fg:#1d1d1f; --mute:#6e6e73; --line:#e5e5ea;
  --match-bg:#e3f4e8; --match-fg:#1b5e32; --add-bg:#fff1dc; --add-fg:#8a4b00;
  --miss-bg:transparent; --miss-fg:#b3261e; --rej-bg:#fde4e1; --rej-fg:#8c1d18; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#161618; --fg:#f2f2f7; --mute:#9a9aa0; --line:#2c2c30;
  --match-bg:#16351f; --match-fg:#9be0ae; --add-bg:#3a2a10; --add-fg:#f5c57a;
  --miss-fg:#ff8a80; --rej-bg:#4a1a17; --rej-fg:#ffb4ab; }} }}
body {{ margin:0; padding:24px; background:var(--bg); color:var(--fg);
  font:14px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }}
h1 {{ font-size:20px; margin:0 0 4px; }}
.sub {{ color:var(--mute); margin:0 0 16px; }}
.legend {{ display:flex; gap:16px; flex-wrap:wrap; margin-bottom:16px; color:var(--mute); }}
table {{ border-collapse:collapse; width:100%; }}
th {{ text-align:left; font-weight:600; color:var(--mute); border-bottom:1px solid var(--line); padding:8px; position:sticky; top:0; background:var(--bg); }}
td {{ vertical-align:top; border-bottom:1px solid var(--line); padding:8px; }}
td.game {{ font-weight:600; width:22%; }}
.chip {{ display:inline-block; margin:2px 4px 2px 0; padding:1px 8px; border-radius:10px; font-size:13px; white-space:nowrap; }}
.match {{ background:var(--match-bg); color:var(--match-fg); }}
.added {{ background:var(--add-bg); color:var(--add-fg); }}
.rejected {{ background:var(--rej-bg); color:var(--rej-fg); font-weight:600; }}
.missed {{ background:var(--miss-bg); color:var(--miss-fg); border:1px dashed currentColor; text-decoration:line-through; }}
.none {{ color:var(--mute); font-style:italic; }}
tr.skip td {{ opacity:.6; }}
details {{ font-weight:400; margin-top:4px; }}
summary {{ color:var(--mute); cursor:pointer; font-size:12px; }}
details p {{ font-size:13px; margin:6px 0; }}
.note {{ color:var(--mute); }}
</style></head><body>
<h1>Classifier tags vs hand tags</h1>
<p class="sub">Run <b>{html.escape(variant)}</b>, {sum(1 for r in rows.values() if r.get("status") == "ok")} of {len(cases)} games classified.
Hover a tag for its meaning.</p>
<div class="legend">
<span><span class="chip match">tag</span> in both</span>
<span><span class="chip added">tag</span> added by the model</span>
<span><span class="chip rejected">tag</span> added, and a reviewer rejected it</span>
<span><span class="chip missed">tag</span> hand-tagged, model missed it</span>
</div>
<table><thead><tr><th>Game</th><th>Format</th><th>Genres</th><th>Mechanisms</th></tr></thead>
<tbody>
{chr(10).join(body)}
</tbody></table>
</body></html>
"""


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--variant", help="baseline, v1, v2, ... (default: the latest)")
    a = p.parse_args()
    variant = a.variant or _latest_variant()
    OUT.write_text(build(variant))
    print(f"wrote {OUT.relative_to(REPO)} for {variant}")


if __name__ == "__main__":
    main()
