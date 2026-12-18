# Earlier small-project tests

For the real project comparison, start with [twelve historical bugs on four repositories](field/README.md). These earlier tests exercise the scoring rules on small, controlled inputs.

Five small Python projects cover queue ordering, print billing, sensor data, room scheduling and [the historical tally](projects/legacy.py). The suite has 30 requirements, eight failing and 22 passing, including one completely clean project. [Executable checks](truth.py) supply the labels. The historical code is an excerpt from this repository at 4b6df62.

| Conditions | Council | Hex | Defect detections | False alarms |
|---|---:|---:|---|---|
| [Qwen 2.5 14B, text](RESULTS.md) | 44/60 | 43/60 | 1/16 each | 1 vs 2 |
| [Qwen 2.5 3B, text](small/RESULTS.md) | 38/60 | 35/60 | 3/16 vs 2/16 | 8 vs 6 |
| [GPT-6.2 Sol, Python available](host-votes.csv) | 30/30 | 30/30 | 8/8 each | 0 each |

**There is no clear winner for defect detection.** With 14B, always saying PASS would have scored 44/60. With 3B, Named had fewer undecided requirements (2 vs 7) and more false alarms. The two text runs repeated the same cases twice, so 16 opportunities represent eight distinct defects. A correct label can also come with a faulty explanation.

In the hands-on follow-up, all six reviewers ran Python. All three Named reviewers kept a runnable probe and output as instructed. All three probes reproduced the saved output on replay. The Hex reviewers retained evidence in their ballots. The model, tools and prompts changed together from the text trials. These results cannot isolate which change improved detection. There are too few projects to infer a general advantage. A larger trial should include unseen repositories and real patches.

## Reproduce the text comparison

See the [protocol](PROTOCOL.md) for role selection, call order and scoring. Hex's [query script](https://github.com/hex/claude-council/blob/76d4aab304cfdd5839c1b7e5597bf094bc91da1d/scripts/query-council.sh) runs unchanged. Named uses the same reviewer cards, brief builder and Ollama adapter as its runner. The common output format replaces each product's normal reporting and synthesis. No model sees the test oracle. The benchmark measures first-round classification.

Use Python 3.10+, Git, Bash, jq, curl and local Ollama with the selected model already installed. Inspect the third-party checkout before running it. Run from this repository. On Windows choose Git Bash explicitly with `--bash "C:/Program Files/Git/bin/bash.exe"`. Use an ignored directory. No API keys are needed.

```sh
git -c core.autocrlf=false clone https://github.com/hex/claude-council.git .council/hex
git -C .council/hex checkout --detach 76d4aab304cfdd5839c1b7e5597bf094bc91da1d
python benchmarks/run.py --hex .council/hex --out .council/trial --model qwen2.5:14b
python benchmarks/score.py .council/trial --out .council/results
python benchmarks/run.py --hex .council/hex --out .council/small --model qwen2.5:3b
python benchmarks/score.py .council/small --out .council/small-results
```

The test server used an 8192-token context, one parallel slot and cloud disabled. Use `--port` for a nondefault loopback port. The meter sets the same sampling parameters on both clients. Ollama and hardware differences may change the answers even with the same seed. Repeating an interrupted command with the same output directory resumes the missing calls. Use a new directory for a new trial. Inspect the JSON files locally to audit full prompts, answers, elapsed times and usage.

## Reproduce the exploratory host comparison

```sh
python benchmarks/host.py .council/host --prepare .council/hex
```

Launch six fresh, independent GPT-6.2 Sol reviewers on medium reasoning. Give each exactly one of the folders a through f and tell it to complete the task in its prompt.md, write votes.tsv there, use only its own folder and local Python/shell, and start no subagents. Limit each to 12 tool calls. No agent gets the answer key. Hex uses its [local panel template](https://github.com/hex/claude-council/blob/76d4aab304cfdd5839c1b7e5597bf094bc91da1d/skills/local-council-execution/agent-prompt-template.md) and its own role injector. This ports the prompts onto the same Codex host. It does not exercise Claude Code itself. Named reviewers must keep their probes. Hex reviewers can choose whether to save probes. This comparison therefore tests the instructions as well as the model.

```sh
python benchmarks/host.py .council/host --score .council/host-votes.csv
```

The [host manifest](host-manifest.json) records the inputs and expected host settings. The scorer checks prompt, source and oracle hashes and requires exactly 30 explained votes per reviewer. The host supplies the model and enforces isolation through reviewer instructions. No scoring script proves that a seat respected its assignment.

## Verify the tally repair

```sh
python benchmarks/demo.py .council/example
python -B -m unittest discover -s tests -v
```

The demo compares the historical algorithm and the installed tally on the same data. The old code showed an empty list. The new tally keeps TM-02 and TM-03 open. To run actual reviewers on those observations, follow [the local example](../references/runner.md).
