# Review a supplied brief

Use the host's hands-on reviewers when they can inspect or run the artifact. Use this runner for a local second opinion, a cross-provider challenge or a review that needs to resume after a failed call. Reviewers see supplied text and images. If the question turns on behavior, include actual test results, logs or measurements.

## Start with a question

```sh
python scripts/council.py run .council/pitch --host claude --kind idea --mix --question "Is this claim supported?" --file notes.md --probe --debate --background
```

This previews the review. Add `--execute` to start it. Use `--host codex` to start from Codex. Choose a brief file for sensitive material because command arguments can appear in process listings and shell history. See [subscription seats](providers.md), [files and chat](context.md), [follow-ups and debate](discussion.md) and [background results](background.md).

## Try it locally

Run these commands from the skill folder with Python 3.10 or later. Pick a private, ignored output folder that does not exist yet. Use a model already installed in a trusted local Ollama server with cloud features disabled. The runner never installs models.

The demo exercises the old and current tally on the same input. It creates two small text files. Check that the old tally leaves nothing open while the new tally keeps both the partial and omitted IDs open.

```sh
python examples/demo.py .council/example
python scripts/council.py run .council/review --brief .council/example/before.txt --model ollama:qwen2.5:14b --show-prompts
python scripts/council.py run .council/review --brief .council/example/before.txt --model ollama:qwen2.5:14b --execute
```

Open `.council/review/index.html` during the review. The page refreshes while the run is active. The terminal prints each change as it happens. No web server is required. An exit code of 1 after the first round means there are issues to look at. Open the reports and reproduce the claims. In this example, the second brief already contains the new measurement.

```sh
python scripts/council.py status .council/review
python scripts/council.py recheck .council/review --brief .council/example/after.txt --execute
python scripts/tally.py .council/review --strict --expect Mina --expect Tao --expect Rosa
```

On real work, substitute the owner's acceptance criteria and supporting material for the first brief. Provide new evidence from the changed artifact in the second. The second round sends each returning reviewer its own first report and the new brief. It skips seats with no findings. The host checks returned IDs against the exact first-round list. Open `index-1.html` and `index-2.html` to compare rounds. A model can still misinterpret a test result. Inspect the proof before accepting the conclusion.

## Choose other reviewers

The built-in code review jobs cover boundary cases, data flow and skeptical user review. For originality, factual support and objections use `--kind idea`. For a custom panel use `--roster roster.json` in place of `--model` or `--host`. Supply one to ten objects. Give each a unique name using letters, digits and underscores, starting with a letter. Here is a sample roster. Substitute real model IDs.

```json
[
  {"name":"Mina","job":"Trace the exact limits in the supplied test log.","provider":"ollama","model":"qwen2.5:14b"},
  {"name":"Ivo","job":"Look for a counterexample to the preferred explanation.","provider":"openai","model":"YOUR_MODEL"},
  {"name":"Lena","job":"Trace a repeat user's second visit through these events.","provider":"gemini","model":"YOUR_MODEL"}
]
```

Every operation previews by default. Use `--show-prompts` to see the actual text before any call. On each execution add `--execute` and an explicit `--allow-remote` for each selected cloud service, for example `--allow-remote openai --allow-remote gemini`. Obtain permission for the contents and destinations before sharing any private work. Credentials, endpoints and limitations are in [providers.md](providers.md). A key alone enables nothing.

## Recover a run

- Exit 0 means the preview or status command worked, or the executed review has complete records. Exit 1 means a finding or review issue is open. Exit 2 means invalid input, a failed call or malformed reviewer output.
- Check `run.json`, the dashboard and the per-attempt text in `calls-1/` or `calls-2/`. Run `python scripts/council.py resume .council/review --execute` to retry only unfinished seats. Repeat the remote permissions if needed. Completed answers and previous attempts stay on disk. A changed brief or completed report requires a fresh run.
- After an update, preview `resume` with `--refresh-prompts --show-prompts` if the prompt template changed. Only use the new template for unfinished seats when you accept the change. The old attempt remains available.
- Use `--jobs 1` for a busy local server, `--timeout 300` for slow responses or `--retries 1` for one automatic retry on a transient connection error. Defaults are three concurrent seats, 180 seconds per blocking socket operation and zero retries. A retry can incur a second charge.
- Work in a trusted private directory. The run stores prompts, briefs and responses as plain text. Reviewers cannot use tools, edit code, sign a receipt or publish anything. Treat their output as untrusted text.
