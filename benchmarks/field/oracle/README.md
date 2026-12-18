# Replay the twelve historical defects

Each project's `meta.json` pins a common pre-fix revision and the upstream commit for each correction. The same input runs on both. [Recorded observations](results.json) include exact return values, rendered HTML or the plan checker's exit code and first output line. Source hashes cover the reviewed file after CRLF normalization. Those hashes cover full files, including all of Marked's tokenizer.

| Project and license at the reviewed revision | Inputs and fix commits | Scope |
|---|---|---|
| [Django](https://github.com/django/django/blob/57d05f94c36fd88378e94470e13d1e1dc935748a/LICENSE) | [A1–A3](app/meta.json) | Date and duration parsing |
| [pflag](https://github.com/spf13/pflag/blob/4f8e9056816a26ecbac9fe26cde50968eb3626f8/LICENSE) | [G1–G3](cli/meta.json) | String maps in command-line flags |
| [Planning with Files](https://github.com/OthmanAdi/planning-with-files/blob/ff36ab8b95e480c4cd3f671504d9edec53658c86/LICENSE) | [P1–P3](pwf/meta.json) | PowerShell plan completion |
| [Marked](https://github.com/markedjs/marked/blob/388c322f83910187389b8a55f449a023818d866e/LICENSE) | [J1–J3](web/meta.json) | Markdown lists |

## Run the checks

Use a disposable environment. These commands download historical public source snapshots and execute project code locally. Run from the Council root with Python 3.10, pip, Go, Node 24 and PowerShell 7 (`pwsh`). On Windows, use `py -3.10` in place of `python` if needed.

```sh
python benchmarks/field/oracle/prepare.py .council/replay
python -m pip install --target .council/replay/app/deps --only-binary=:all: pytz==2021.3 asgiref==3.4.1 sqlparse==0.4.4
python -B benchmarks/field/oracle/verify.py .council/replay
```

Preparation requires a new scratch directory. To reuse downloaded GitHub ZIPs, append `--archives PATH` to the first command and store each archive as `<full-commit-sha>.zip`. Verification runs offline. It prints a line per defect and stops on a source hash or output mismatch. No model or provider credentials are needed.

For the [paired comparison](../PROTOCOL.md), pass `--sources .council/replay`. Give reviewers only their designated `source/` snapshots and the runtime dependencies. Keep this answer key, the fixed copies and the probe outputs out of their inputs.
