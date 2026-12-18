# Can Council claim to be first?

> Council is the first tool that sends a question to several independent AI reviewers and checks what they get right.

**Drop “first.”** Earlier projects cover both ordinary readings of “checks.” One ranks answers. Another requires evidence that a defect can be reproduced. The useful question is what happens when a reviewer misses something on the second pass.

## What already existed

The cutoff for this comparison is [Council's first repository commit, November 15, 2026](https://github.com/OthmanAdi/council/commit/4b6df6248a1a503888dcd3d104da9e56660d09bb). Commit dates show when someone recorded the work. The idea may be older.

| Dated source | What it establishes |
|---|---|
| [LLM Council, November 22, 2025](https://github.com/karpathy/llm-council/blob/92e1fccb1bdcf1bab7221aa9ed90f9dc72529131/README.md#L5-L11) | Andrej Karpathy's app sends a question to multiple models. They rank anonymous answers and a final model synthesizes them. A ranking tells you which answer the reviewers preferred. |
| [Code Jury, October 24, 2026](https://github.com/agentsdance/codejury/blob/731db2e9aed15accc6a3e5495b640c8bac71275d/README.md#L193-L198) | The documented PR review requires reproduction evidence and a test description before a judge accepts a finding. Reviewers receive feedback and can check again. |
| [Hex's Claude Council, October 25, 2026](https://github.com/hex/claude-council/blob/3af8832b148fac5cef9310910db9fdfc36fc49df/README.md#L45-L48) | Providers answer independently. The [synthesis instructions](https://github.com/hex/claude-council/blob/3af8832b148fac5cef9310910db9fdfc36fc49df/prompts/synthesis.md#L12-L19) ask which shared assumption still needs testing. |

Earlier work and direct influence are separate questions. Council's [original credits](https://github.com/OthmanAdi/council/blob/4b6df6248a1a503888dcd3d104da9e56660d09bb/README.md#L65-L67) name Felipe Rodrigues's *the-jury* as the source for blind first rounds and scripted tallying.

**Strongest objection.** A code review and an open-ended idea review are different jobs. The combination of prior-art research, fact checking and follow-up across domains might be unusual. These three sources leave that narrower question open. They give us no basis for a universal priority claim.

## What we could test

Council's [original instructions](https://github.com/OthmanAdi/council/blob/4b6df6248a1a503888dcd3d104da9e56660d09bb/README.md#L24-L27) already asked reviewers to return after fixes. Did the software actually keep track of their unfinished work?

Run this from a fresh checkout. The [demo](../benchmarks/demo.py) compares the historical tally logic with the current script using the same three findings. It needs no model or network.

```sh
python benchmarks/demo.py .council/idea-check
```

| Original finding | What came back | Historical tally | Current tally |
|---|---|---|---|
| TM-01 | Fixed with evidence | Closed | Closed |
| TM-02 | Improved, still incomplete | Missing from open list | Open |
| TM-03 | Omitted from the recheck | Missing from open list | Open |

The historical open list was empty. The [current tally](../scripts/tally.py) retained both unresolved IDs. This tests record keeping. A reviewer can still supply an inaccurate observation, so the lead has to check the evidence.

## A claim we can publish

Council gives reviewers different checks to run. When they return, an omitted finding or a partial fix stays open.

**What would change the verdict?** If the [regression tests](../tests/test_tally.py) let either finding disappear, withdraw that narrower claim. To revisit originality, first name a specific capability the earlier tools lack, then compare it against dated implementations that address the same job.

[Run this review on another idea](../references/ideas.md)
