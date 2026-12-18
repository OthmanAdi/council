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
  <a href="examples/idea-review.md">See an idea review</a> ·
  <a href="#what-happens-after-a-fix">Check a fix</a>
</p>

Give Council an idea you’re excited about. One reviewer looks for someone who already built it. Another checks the claim you’re betting on. A third tries to make the idea fail.

They work independently. You get the strongest objection, the evidence behind it and a concrete way to settle what’s still open.

> `/council` my idea for a meeting bot that assigns follow-up tasks. Who already does this? Is there evidence it cuts missed deadlines?

## Install

Choose the host you use. Start a fresh session after installing.

**Claude Code** · `/council this pitch before I send it.`

```sh
git clone https://github.com/OthmanAdi/council.git ~/.claude/skills/council
```

**Codex** · `$council this pull request before I merge it.`

```sh
git clone https://github.com/OthmanAdi/council.git ~/.agents/skills/council
```

In Windows PowerShell, replace `~` with `$env:USERPROFILE`. The [skill](SKILL.md) uses the agents your host can launch. No separate provider key is needed for that workflow. If only one agent is available, the report says so.

## Try it

| Bring | Ask the council |
|---|---|
| An [idea](references/ideas.md) | Who solves this already, even if they call it something else? |
| A [decision](references/business.md) | Which assumption would make this a bad bet? What would change your mind? |
| A [pull request](references/engineering.md) | Can you reproduce the bug on the old version and make the same test pass on this branch? |
| A [design](references/product-design.md) | Can a first-time user finish checkout on a phone? Show me the first step where they hesitate. |
| A [lesson](references/teaching.md) | Do the homework with only the handout. Where does it first require something I forgot to teach? |

A single earlier product can settle a claim to originality. A search that turns up nothing leaves the question open. [Walk through the meeting bot example](examples/idea-review.md).

## What happens after a fix?

Suppose a reviewer reports three bugs. You fix one, improve one and forget the third. **Two should still be open.** Council shows which two and why.

Council now keeps the original finding IDs. Each returning reviewer repeats their check and records what changed. A partial fix, a missing response or a fix without supporting evidence stays open. The lead verifies the evidence before signing off.

<details>
<summary>See the review dashboard and try the example</summary>

![Three local reviewers recorded four findings before the recheck.](docs/review.png)

Run this in a fresh checkout with Python 3.10 or later. It shows how Council accounts for every finding without using a model.

```sh
python examples/demo.py .council/example
```

The [runner walkthrough](references/runner.md) uses these same observations for a live two-round review. It includes a local dashboard, per-reviewer retries and a record of each attempt.

</details>

## Run it your way

The current host handles a normal review. Invite a second host only when you want another perspective.

> `/council` my pitch with Claude Code and Codex. Ask each reviewer what would change their mind, then let them debate it.

- **[Invite the other host](references/providers.md).** Use both signed-in CLIs with `--mix`. If the second one is unavailable, the review stays on the current host.
- **[Ask a follow-up or hold a debate](references/discussion.md).** One reviewer can answer privately. A debate starts after the independent reports are saved. The original findings remain intact.
- **[Supply evidence](references/context.md).** Attach files and screenshots, select a few recent chat turns or preview relevant files from Git.
- **[Keep working](references/background.md).** Start a background review, check its progress, retrieve the result or request cancellation.
- **[Review at the end of a turn](references/auto-review.md).** Opt in for a specific checkout. A reviewer can flag a change before the agent finishes.
- **[Choose the reviewers](references/seats.md).** Give them different jobs and the same brief. Keep a dissenting finding if you can reproduce it.
- **[Use other providers](references/providers.md).** Run a panel with Ollama, OpenAI, Gemini or Anthropic. Preview the inputs and recipients before allowing external calls.
- **[Check the record](references/briefs.md#checking-the-reports).** Use the strict tally to catch a missing reviewer or unresolved finding.
- **[Check staged changes](references/review-gate.md).** An optional local Git check invalidates a sign-off if the staged work, reports or saved evidence change.

The Python helpers use the standard library. Run `python -B -m unittest discover -s tests -v` for the offline tests. Browser reviews use your project’s own Playwright setup.

[MIT license](LICENSE) · [Credits and influences](CREDITS.md)
