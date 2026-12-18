# Named Council

Give several reviewers the same work and a different job each. One tries the checkout on a phone, one times the interaction and one traces the order through the code. After changes, each reviewer repeats their own checks. The tally shows which findings still need work.

Use it as a skill in Claude Code or Codex, or run a panel from a text brief with Python. The [provider runner](references/runner.md) supports a local Ollama model and explicit OpenAI, Gemini and Anthropic API seats. Its dashboard works offline.

![Three reviewers with four findings awaiting recheck](docs/review.png)

## What you type

```text
make a council and judge the new checkout page before I ship it, the dev server is on localhost:5173
council this pull request before I merge
I have to answer this client message, council it before I send
tomorrow I teach day 3, small council on the homework, cheap models only
```

## What you get

Three to five seats, cast for the task. A seat is a character like this one:

> Ayo, 34, interaction and motion designer who has shipped award-site work and native apps. You measure everything: durations in ms, easing curves, spring stiffness and damping. You love motion that tells you what an object weighs and what will happen next. You dislike decoration that delays the user, animation that cannot be interrupted, and hover effects that fire when you are just passing through.

The dislikes are the checklist. A seat tends to come back with exactly those problems, measured.

- Each seat works on the real artifact. One uses the app at phone size and times its tasks. Others read animation timings from the page, trace a code path, read your message as the person receiving it, or do the homework in an empty folder.
- One seat speaks for your taste and quotes your own words.
- The lead agent checks the important findings itself and reports what several seats found from different jobs, where they disagree, and what it could not verify. Scores are tallied by a script.
- Every finding has an ID. Missing answers, partial improvements and unsupported fixes stay open. A demonstrated false alarm is recorded separately from a fix.

A small edit or a lookup gets no council. The skill says so and does the work directly.

## Install

Claude Code:

```bash
git clone https://github.com/OthmanAdi/named-council ~/.claude/skills/named-council
```

Codex and other agents that read `~/.agents/skills`:

```bash
git clone https://github.com/OthmanAdi/named-council ~/.agents/skills/named-council
```

In Windows PowerShell, replace `~` with `$env:USERPROFILE`. Start a new session afterwards.

## Try the original tally bug

From this checkout, run the following command. It needs no model or network.

```sh
python benchmarks/demo.py .council/example
```

The original code lost two findings. One reviewer marked TM-02 better and left TM-03 out of the follow-up entirely. The old summary reported an empty list. The new tally keeps both IDs open. The [walkthrough](references/runner.md) shows how to take those exact observations through two rounds with live reviewers.

## What we measured

We compared Named Council and [Hex's Claude Council](https://github.com/hex/claude-council) on five small Python projects. Both tool-enabled panels caught all eight defects without a false alarm. In the 14B text-only trial, both panels missed 15 of 16 opportunities to detect a defect across two repeats. For code review, start with executable checks. The [benchmark report](benchmarks/README.md) includes the smaller model, votes, methods and limits.

## Requirements

- An agent host that can start subagents. Without them the skill runs a reduced form in one context and says so in its report.
- Python 3.10+ for the scripts, using only the standard library. Run `python -B -m unittest discover -s tests -v` for the offline tests. Git is needed for the staged review tests.
- Seats that drive a web app use Playwright from your own project. The skill installs nothing.

## Review controls

- [Recheck each ID](references/briefs.md) with `python scripts/tally.py RUN --strict --expect Mina --expect Tao --expect Rosa`. Substitute your own roster. A passing result means the records are complete. The lead still checks the evidence.
- [Check a list of requirements](references/engineering.md#checking-a-contract) when a single reproducible failure could block a release. A disagreement stays visible even if two other reviewers say the requirement passes.
- [Require review before committing](references/review-gate.md) with an optional local check. Changed staged content, reports or saved evidence invalidate a previous sign-off. Installation leaves your hooks untouched.

## Cost

Most of the cost comes from the number of steps each seat takes. In the author's runs in Claude Code in November 2026, a seat that only reasons used about 50,000 tokens. A hands-on seat with a prepared evidence pack used 130,000 to 250,000, and seats without limits used up to 425,000. The skill gives every seat a step limit, a time limit and at most 8 findings, and it states the expected total before a large council starts.

## What is in the repository

- `SKILL.md`: the method.
- `references/`: how to cast seats, prompt and report templates, guides for product and design work, engineering, business and messages, and teaching, plus notes for Claude Code and Codex.
- `scripts/` contains the preflight, tally, provider runner, coverage and staged review checks.
- [Benchmarks](benchmarks/README.md) include source fixtures, executable probes and paired results.

## Credits

[Hex's Claude Council](https://github.com/hex/claude-council) inspired the provider selection, progress display, retries and optional review trigger. Named Council implements them in Python. The benchmark runs a separate pinned checkout of Hex under its own MIT license.

The blind first round, the rule that a judge who changes position must give the reason, and tallying by script come from [the-jury](https://github.com/tech-leads-club/agent-skills) by Felipe Rodrigues (CC BY 4.0). Other ideas come from [roast-room](https://github.com/nateherkai/roast-room), the council skill in [agentops](https://github.com/boshu2/agentops) and marketing-council in [marketingskills](https://github.com/coreyhaines31/marketingskills).

## License

MIT. See [LICENSE](LICENSE).
