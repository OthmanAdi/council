<p align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="docs/council.png">
    <img src="docs/council.gif" width="460" alt="Three little reviewers fly into formation, carrying a magnifier, a terminal and a scroll.">
  </picture>
</p>

<h1 align="center">/council</h1>

<p align="center">
  <strong>Is it new? Is it true? Where does it break?</strong>
</p>

<p align="center">
  <a href="#install">Install</a> ·
  <a href="#try-it">Try it</a> ·
  <a href="#we-tried-it-on-our-own-pitch">See a real review</a> ·
  <a href="#which-council-caught-more-bugs">Benchmarks</a>
</p>

Give Council an idea you’re excited about. One reviewer looks for someone who already built it. Another checks the claim you’re betting on. A third tries to make the idea fail.

They work independently. You get the strongest objection, the evidence behind it and a concrete way to settle what’s still open.

> `/council` I want to build a meeting bot that turns decisions into assigned tasks. Who already does this? Is there evidence that it cuts missed deadlines?

## Install

Choose the host you use. Start a fresh session after installing.

**Claude Code** · Type `/council` followed by your question.

```sh
git clone https://github.com/OthmanAdi/council.git ~/.claude/skills/council
```

**Codex** · Type `$council` followed by your question.

```sh
git clone https://github.com/OthmanAdi/council.git ~/.agents/skills/council
```

In Windows PowerShell, replace `~` with `$env:USERPROFILE`. The [skill](SKILL.md) uses the agents your host can launch. No separate provider key is needed for that workflow. If only one agent is available, the report says so.

## We tried it on our own pitch

We thought about calling Council the first tool that sends work to independent AI reviewers and checks their findings. We gave three Claude Code reviewers a dated README each and asked whether we could defend that claim.

[![Council rejected our first-to-market claim. Code Jury already documented independent review, reproduction and follow-up.](docs/idea-check.png)](examples/idea-review.md)

*Claude Code response, condensed and typeset for GitHub. [Read the evidence and the narrower claim that survived.](examples/idea-review.md)*

## Try it

| Bring | Ask the council |
|---|---|
| An [idea](references/ideas.md) | Who solves this already, even if they call it something else? |
| A [decision](references/business.md) | Which assumption would make this a bad bet? What would change your mind? |
| A [pull request](references/engineering.md) | Can you reproduce the bug on the old version and make the same test pass on this branch? |
| A [design](references/product-design.md) | Can a first-time user finish checkout on a phone? Show me the first step where they hesitate. |
| A [lesson](references/teaching.md) | Do the homework with only the handout. Where does it first require something I forgot to teach? |

One earlier example can sink a claim to originality. A search that turns up nothing leaves the question open. Ask for the sources and the dates.

## What happens after a fix?

Suppose a reviewer reports three bugs. You fix one, improve one and forget the third. **Two should still be open.** An early version of our own tally said zero.

Council now keeps the original finding IDs. Each returning reviewer repeats their check and records what changed. A partial fix, a missing response or a fix without supporting evidence stays open. The lead verifies the evidence before signing off.

<details>
<summary>See the review dashboard and replay that failure</summary>

![Three local reviewers recorded four findings before the recheck.](docs/review.png)

Run this in a fresh checkout with Python 3.10 or later. It compares the historical and current tally without using a model.

```sh
python benchmarks/demo.py .council/example
```

The [runner walkthrough](references/runner.md) uses these same observations for a live two-round review. It includes a local dashboard, per-reviewer retries and a record of each attempt.

</details>

## Which council caught more bugs?

We ran Council and [Hex’s Claude Council](https://github.com/hex/claude-council) on historical versions of **Django, pflag, Planning with Files and Marked**. We reproduced twelve bugs, then verified each correction against its upstream commit. Reviewers never saw the answer key.

[![Source only, Claude Code 5 vs 5 and Codex 8 vs 8. With tools, Claude Code 5 vs 6 and Codex 9 vs 9. Each score is out of 12, Council first.](docs/benchmark.png)](benchmarks/field/RESULTS.md)

With tools, both Codex panels found **9 of 12**. On Claude Code, Hex found **6** and Council found **5**. The difference was a Markdown paragraph that [fell into a code block](https://github.com/markedjs/marked/commit/5108300eb43a054eda750f95e1769be672110f0a). The source-only panels tied on each host.

Every panel missed a bug in our own Planning with Files that could mark a phase complete while a task was still unchecked. We added that kind of contradiction to the [engineering review](references/engineering.md#checking-a-contract).

[Results by bug](benchmarks/field/RESULTS.md) · [Method and limitations](benchmarks/field/README.md) · [Run the twelve checks](benchmarks/field/oracle/README.md)

## Which tool fits your question?

| When you want to… | Start with |
|---|---|
| Have models rank anonymous answers and combine them | [LLM Council](https://github.com/karpathy/llm-council) |
| Ask several providers the same question and have them debate it | [Claude Council](https://github.com/hex/claude-council) |
| Hand a pull request to reviewers and a judge that can apply fixes | [Code Jury](https://github.com/agentsdance/codejury) |
| Challenge an idea, inspect evidence and bring the same reviewers back after changes | [Council](references/ideas.md) |

## Run it your way

- **[Choose the reviewers](references/seats.md).** Give them different jobs and the same brief. Keep a dissenting finding if you can reproduce it.
- **[Use multiple providers](references/providers.md).** Run a text-only panel with Ollama, OpenAI, Gemini or Anthropic. Preview the prompts before you allow external calls.
- **[Check the record](references/briefs.md#checking-the-reports).** Use the strict tally to catch a missing reviewer or unresolved finding.
- **[Check staged changes](references/review-gate.md).** An optional local Git check invalidates a sign-off if the staged work, reports or saved evidence change.

The Python helpers use the standard library. Run `python -B -m unittest discover -s tests -v` for the offline tests. Browser reviews use your project’s own Playwright setup.

[MIT license](LICENSE) · [Credits and influences](CREDITS.md) · [Earlier controlled tests](benchmarks/README.md)
