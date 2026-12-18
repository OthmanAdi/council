"""Render a portable run snapshot. Opening the page never starts a reviewer."""
from __future__ import annotations

from html import escape
import re
from urllib.parse import quote


CSS = """
*{box-sizing:border-box}
:root{--ink:#172e2c;--muted:#526661;--line:#cdd7cf;--teal:#086853;--rust:#983c20}
body{margin:0;background:#f8f8f3;color:var(--ink);font:1rem/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
main{width:min(90%,68rem);margin:auto;padding:2rem 0 4rem}
header,.line{display:flex;align-items:baseline;justify-content:space-between;gap:.45rem 1rem;flex-wrap:wrap}
header{border-bottom:1px solid var(--ink);padding-bottom:1.2rem;align-items:center}
header strong{display:flex;align-items:center;gap:.85rem;letter-spacing:-.03em;font-size:1.15rem}
.mark{width:10px;height:10px;border-radius:50%;background:var(--teal);margin:0 6px 6px;
box-shadow:-6px 10px var(--ink),6px 10px #d28242}
.label,code{font:600 .78rem/1.45 ui-monospace,Consolas,monospace}
.label{letter-spacing:.09em;text-transform:uppercase}
h1{font:normal clamp(2.4rem,6vw,4.4rem)/1.07 Georgia,serif;letter-spacing:-.045em;margin:.48rem 0}
h2,h3,p,ul{margin:0}
h2{font-size:1.15rem;letter-spacing:-.02em}
h3{font-size:1.06rem}
a,summary{color:var(--teal);font-weight:600;cursor:pointer;text-underline-offset:.2em}
:focus-visible{outline:3px solid #b15419;outline-offset:3px}
.hero{padding:2.65rem 0 2.2rem}
.hero .label{color:var(--teal)}
small,.muted,summary,details,aside p,li,.seat a,aside a{font-size:.875rem}
small,.muted,details{color:var(--muted)}
.layout{display:grid;grid-template-columns:minmax(0,1.9fr) minmax(17rem,1fr);gap:clamp(2rem,5vw,4rem);align-items:start}
.bar{display:flex;gap:.3rem;margin:1rem 0 .45rem}
.bar i{height:.38rem;background:var(--tone);flex:1}
.seat{padding:1.15rem 0;border-bottom:1px solid var(--line)}
.seat .muted{margin:.16rem 0 .45rem}
.history{margin-top:2rem;padding-top:1.2rem;border-top:1px solid var(--ink)}
.history h2{margin-bottom:.6rem}
.history .line{padding:.75rem 0;border-bottom:1px solid var(--line);font-size:.92rem}
.history small{color:var(--muted)}
.history p{margin:0 0 .25rem}
.inputs{margin-top:.7rem;max-width:48rem}
.pending,.skipped,.unknown{--tone:#adb9b4}
.running{--tone:#3873a7}
.retrying{--tone:#ba7317}
.failed{--tone:#b34524}
.complete{--tone:var(--teal)}
.status{display:inline-flex;align-items:center;gap:.42rem;font-weight:600;font-size:.86rem}
.status:before{content:"";width:.55rem;height:.55rem;background:var(--tone);border-radius:50%}
.error{color:var(--rust);margin-top:.5rem;font-size:.9rem}
details{margin-top:.45rem}summary{width:fit-content;padding:.15rem 0}
aside{padding:1.35rem 1.5rem 1.6rem;background:#e8eee8;border-top:3px solid var(--teal)}
aside.warn{background:#f5ece1;border-color:var(--rust)}
aside p,aside details,ul{margin-top:.8rem}ul{padding-left:1.25rem}li+li{margin-top:.55rem}
aside a{display:inline-block;margin-top:1.2rem}
.count{font:2.6rem/1 Georgia,serif;margin-right:.45rem;color:var(--rust)}
code{background:#fff9;padding:.12rem .25rem}
@media(max-width:46rem){.layout{grid-template-columns:1fr}main{padding-top:1.2rem}.hero{padding:1.8rem 0}}
@media print{body{background:white}main{width:100%}.seat,aside{break-inside:avoid}}
"""

STATUSES = ("pending", "running", "retrying", "failed", "complete", "skipped")


def _status(seat):
    status = seat["status"]
    return status if status in STATUSES else "unknown"


def _seat(seat, rnd):
    status, name = _status(seat), seat["name"]
    attempts, seconds = seat["attempts"], seat["seconds"]
    link = ""
    # A name may be printed freely, but a URL must stay within the report folder.
    if re.fullmatch(r"[\w -]+", name) and (status == "complete" or (rnd == 2 and status == "skipped")):
        target = 1 if status == "skipped" else rnd
        label = "Original report" if status == "skipped" else "Read report"
        link = (f'<a href="round{target}/{quote(name, safe="")}.md" '
                f'aria-label="{label} for {escape(name)}">{label}</a>')
    timing = f'{int(attempts)} attempt{"" if attempts == 1 else "s"}'
    if status in ("complete", "failed"):
        timing += f" · {float(seconds):.1f} s"
    elif status == "skipped":
        timing = "No findings to recheck"
    error = f'<p class="error">{escape(seat["error"])}</p>' if seat.get("error") else ""
    return f"""<article class="seat">
<div class="line"><h3>{escape(name)}</h3><span class="status {status}">{status.title()}</span></div>
<p class="muted">{escape(seat['provider'])} / {escape(seat['model'])}</p>
<div class="line"><small>{timing}</small>{link}</div>{error}
<details><summary>Assignment</summary>{escape(seat['job'])}</details></article>"""


def _review(tally, active, missing, snapshot=None):
    parts = ['<h2>Human review</h2>']
    if active:
        parts.append("<p>Wait for the remaining reports before drawing conclusions.</p>")
    elif missing:
        parts.append("<p>Some reports are missing. Check the affected seats and retry them.</p>")
    if tally is None:
        parts.append("<p>The tally will appear here when the results are collected.</p>")
        return "".join(parts)
    rows = [r for r in tally["recheck"] if r["still_open"]]
    count = sum(len(r["still_open"]) for r in rows)
    if count:
        parts.append(f'<p><span class="count">{count}</span> open finding{"" if count == 1 else "s"}</p>')
        for row in rows:
            ids = " ".join(f"<code>{escape(fid)}</code>" for fid in row["still_open"])
            parts.append(f'<p><strong>{escape(row["seat"])}</strong> {ids}</p>')
        parts.append("<p>Reproduce the issues and recheck each ID after the fixes.</p>")
    elif not tally["ready"]:
        parts.append("<p>The review record is incomplete. Check the tally before signing off.</p>")
    elif not active and not missing:
        parts.append("<p>All review records are complete. Verify the evidence before signing off.</p>")
    proofs = [(key, why) for row in tally["recheck"] for key, why in row.get("proofs", {}).items()]
    if proofs:
        details = "".join(f"<li><code>{escape(key)}</code> {escape(why)}</li>" for key, why in proofs)
        parts.append(f'<details><summary>Reported evidence ({len(proofs)})</summary><ul>{details}</ul></details>')
    if tally["flags"]:
        items = "".join(f"<li>{escape(flag)}</li>" for flag in tally["flags"])
        parts.append(f'<details><summary>Review notes ({len(tally["flags"])})</summary><ul>{items}</ul></details>')
    filename = f"tally-{snapshot}.md" if snapshot else "tally.md"
    parts.append(f'<a href="{filename}">Read the full tally</a>')
    if snapshot == 2:
        parts.append('<br><a href="index-1.html">Compare with round 1</a>')
    return "".join(parts)


def _materials(state):
    note = state.get("fallback")
    summary = f'<p class="error">{escape(note)}</p>' if note else ""
    inputs = state.get("context", [])
    if inputs:
        rows = "".join(f'<li>{escape(item["kind"])} · {escape(item["name"])} '
                       f'({int(item["bytes"]):,} bytes)</li>' for item in inputs)
        summary += f'<details class="inputs"><summary>Review inputs ({len(inputs)})</summary><ul>{rows}</ul></details>'
    return summary


def _exchanges(state):
    labels = {"probe": "Automatic questions", "followup": "Follow-up", "debate": "Debate and synthesis"}
    rows = []
    for record in state.get("discussions", []):
        key, status = record["id"], record["status"]
        if not re.fullmatch("[0-9a-f]{16}", key):
            continue
        label = labels.get(record["mode"], "Discussion")
        who = ", ".join(escape(n) for n in record["answers"] if n != "_chair")
        if status in ("complete", "failed"):
            label = f'<a href="discussions/{key}/result.txt">{label}</a>'
        rows.append(f'<div class="line"><div><p>{label}</p><small>{who}</small></div>'
                    f'<span class="status {_status(record)}">{escape(status.title())}</span></div>')
    if not rows:
        return ""
    return ('<section class="history"><h2>Discussion</h2>'
            '<p class="muted">These exchanges leave the original findings and evidence unchanged.</p>'
            + "".join(rows) + '</section>')


def render(state: dict, tally: dict | None = None) -> str:
    """Render the runner state and optional tally.build() result as an offline HTML page."""
    seats, active, rnd = state["seats"], state["active"], int(state["round"])
    if rnd not in (1, 2):
        raise ValueError("Expected round 1 or 2")
    talking = any(d["status"] == "running" for d in state.get("discussions", []))
    statuses = [_status(seat) for seat in seats]
    done, skipped = statuses.count("complete"), statuses.count("skipped")
    expected = len(seats) - skipped
    missing = done < expected or not seats
    warn = (not active and missing) or (tally is not None and not tally["ready"])
    refresh = '<meta http-equiv="refresh" content="5">' if active or talking else ""
    label = "Live · refreshes every 5 s" if active or talking else "Reports missing" if missing else "Round ended"
    title = "Independent review" if rnd == 1 else "Finding recheck"
    progress = f"{done} of {expected} reports" + (f" · {skipped} skipped" if skipped else "")
    if skipped and not expected:
        progress = "No rechecks needed"
    started = re.sub(r"^(\d{4}-\d\d-\d\d)T(\d\d:\d\d:\d\d)\+00:00$", r"\1 · \2 UTC", state["started"])
    bar = "".join(f'<i class="{status}"></i>' for status in statuses)
    roster = "".join(_seat(seat, rnd) for seat in seats) or "<p>No reviewers assigned.</p>"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">{refresh}
<title>{title} · Council</title><style>{CSS}</style></head>
<body><main>
<header><strong><span class="mark" aria-hidden="true"></span>Council</strong>
<span class="label">{label}</span></header>
<div class="hero"><span class="label">Round {rnd:02}</span><h1>{title}</h1>
<p class="muted">Started {escape(started)}</p>{_materials(state)}</div>
<div class="layout"><section><div class="line"><h2>Reviewers</h2><small>{progress}</small></div>
<div class="bar" aria-hidden="true">{bar}</div>{roster}{_exchanges(state)}</section>
<aside class="{'warn' if warn else ''}">{_review(tally, active, missing, rnd if state.get("snapshot") else None)}</aside>
</div></main></body></html>"""
