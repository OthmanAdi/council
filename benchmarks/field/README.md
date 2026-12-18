# Which council found more historical bugs?

We checked four public projects at revisions that still had three known bugs each. We ran each reproducer on the original code and the upstream correction. Reviewers got no checklist of known defects. A panel received credit once for each bug it identified, even when only one reviewer found it.

![Out of twelve historical bugs, Council and Hex tied in three comparisons. Hex led by one with tools in Claude Code.](../../docs/benchmark.png)

| Host | Source only, Council | Source only, Hex | With local tools, Council | With local tools, Hex |
|---|---:|---:|---:|---:|
| Claude Code | 5 | 5 | 5 | 6 |
| Codex | 8 | 8 | 9 | 9 |

**Hex found one more bug in the Claude Code run with tools.** Both sides missed the same bugs in the other three comparisons. The separating case was [Marked J2](https://github.com/markedjs/marked/commit/5108300eb43a054eda750f95e1769be672110f0a). An outdented paragraph ended up inside the previous list item's open code fence. Two Hex reviewers on Claude Code caught it in the working copy. None of the three Council reviewers did. Both methods found it in the source-only condition.

One miss matters for our own work. [Planning with Files P3](https://github.com/OthmanAdi/planning-with-files/commit/53d7959f490db46c772b6bcac58a8a24d46389e) could declare a phase complete while a task was still unchecked. Every panel missed it. For release reviews we now ask a reviewer to try a case where the visible status conflicts with the underlying work.

[Results by defect](RESULTS.md) · [Reviewer evidence](evidence.json) · [Historical inputs and outputs](oracle/results.json) · [Scoring rules](PROTOCOL.md)

## What ran

- **Source only.** 48 fresh responses. Each panel had three reviewers on one host. We used the unmodified [Hex query script](https://github.com/hex/claude-council/blob/76d4aab304cfdd5839c1b7e5597bf094bc91da1d/scripts/query-council.sh) and the same two CLI adapters for both approaches. The only difference was the role and review instructions. Hex used its built-in devil, maintainability and dx roles. Council used [Mina, Tao and Rosa](../../scripts/review.py). No tools, additional context, cached answers or model fallback. Both saw the same source file, or lines 440–818 of Marked’s much longer tokenizer. The files came from real pre-fix checkouts.
- **Tools available.** 24 fresh reviewers, each assigned two projects in separate scratch copies. We paired Django with pflag and Planning with Files with Marked. Everyone had the same runtime hints, project sources, and allowance of 20 tool calls per pair. Council reviewers had separate testing assignments. Hex reviewers got the [local member prompt](https://github.com/hex/claude-council/blob/76d4aab304cfdd5839c1b7e5597bf094bc91da1d/skills/local-council-execution/agent-prompt-template.md) and its own role injector. Claude Code ran its CLI directly. Codex used fresh native subagents with no conversation history. The working-copy test compares reviewer instructions on the two hosts. It does not run the entire Claude plugin inside Codex.
- **Hosts.** Claude Code 2.1.348 with Sonnet (the native run reported `claude-sonnet-5-5`) and Codex CLI 0.178.0 with `gpt-6.2-sol`. The native Codex reviewers used the same model on medium reasoning. We excluded the entire initial tools pilot when Claude could not run multi-line commands and the nested Codex CLI could not start PowerShell. We relaunched both methods using working host tools. No retries for low scores.
- **Grading.** Four separate AI graders, one per project, read randomized reports with method and host labels removed. Differences in writing and format could still identify a method. We reviewed disputed matches against the actual code and fixes. The 96 project assessments include short match rationales, notes on additional claims and report fingerprints. Only the historical checks and aggregated scores are automated. The semantic match is a judgment.

## What the numbers mean

These are recall counts on a selected set of twelve upstream fixes. Some extra reports could describe valid defects. Others were false alarms. For instance, reviewers on both sides treated modification of a supplied pflag map as a bug, but [the pointer-stability test](https://github.com/spf13/pflag/blob/4f8e9056816a26ecbac9fe26cde50968eb3626f8/string_to_string_test.go#L166-L194) requires the same map. An unverified report outside the twelve counts as neither a hit nor a false alarm. We did not establish overall precision.

Two judgment calls are worth checking. In the Marked batch, R09 described a nonbreaking space on the first line of an item. J3 needs the trailing-space failure that creates a second paragraph. The same patch addresses both, but the code paths and observed behavior differ. Counting either behavior would add one source-only Codex hit for Council. In the Planning with Files batch, R18 noticed an indentation detail and explicitly concluded there was no supported defect. We required a diagnosed failure.

These are single panels on narrow subsystems. The cases are public and could have appeared in model training. They do not measure invention, source research, writing, post-fix verification or the quality of a final recommendation. The [earlier small examples](../README.md) remain available separately.

## Check or repeat the experiment

From the repository root, recompute the published scores without calling any models.

```sh
python benchmarks/field/score.py
```

To run the historical checks, [prepare the public snapshots and verify both sides of each fix](oracle/README.md). Then clone and inspect the specific upstream checkout. Use a disposable environment. Review the prompts and code before enabling external model calls. The actual runs require logged-in Claude Code and Codex clients and can consume substantial quota.

```sh
git -c core.autocrlf=false clone https://github.com/hex/claude-council.git .council/hex
git -C .council/hex checkout --detach 76d4aab304cfdd5839c1b7e5597bf094bc91da1d
python benchmarks/field/compare.py --sources .council/replay --hex .council/hex --out .council/source
```

The last command checks the inputs. Append `--execute` to send the 48 requests. Use Git Bash on Windows with `--bash "C:/Program Files/Git/bin/bash.exe"`. Hex also needs jq, Git and curl.

For tool-enabled reviews prepare each host separately. Use an empty, short scratch path outside the source tree.

```sh
python benchmarks/field/hands_on.py --host codex --sources .council/replay --hex .council/hex --work ../codex-work --out .council/codex --prepare
python benchmarks/field/hands_on.py --host claude --sources .council/replay --hex .council/hex --work ../claude-work --out .council/claude --prepare
```

Give each directory and its `review.md` to a separate fresh reviewer. Ask for the final report in `answer.md`. Keep the answer key and other reviewers' reports outside the workspaces. In an isolated environment you can instead replace `--prepare` with `--execute` for direct CLI operation. This enables shell commands and file writes. The scripts do not sandbox the host for you.

Remove host and method labels, shuffle the reports and grade each project against its own [three historical examples](oracle/README.md). Keep a mapping back to the original reports. Store judgments in the format of [evidence.json](evidence.json). Index seats from zero, use `source` or `tools` for the mode and hash each UTF-8 final answer with SHA-256. A report covering two projects has one fingerprint and two assessments. Repeated model calls may produce different results.
