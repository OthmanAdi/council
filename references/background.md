# Keep working while Council reviews

Add `--background` (or `--async`) to a review, recheck, debate, follow-up or resume. Preview the input and recipients first. The runner only starts a worker when you also pass `--execute`. Keep the same provider permissions you would use in the foreground.

For example, with a trusted local Ollama server and an installed model, run these from the skill folder. Substitute your own brief and a new private run directory.

```sh
python scripts/council.py run .council/idea --brief idea.txt --model ollama:qwen2.5:14b --show-prompts
python scripts/council.py run .council/idea --brief idea.txt --model ollama:qwen2.5:14b --background --execute
```

The launcher hands the plan to a separate process and returns a job ID. Use that ID in place of `JOB_ID` below. The ID confirms handoff. Check the result for completion.

```sh
python scripts/council.py jobs
python scripts/council.py result JOB_ID
python scripts/council.py result JOB_ID --wait 60 --show
python scripts/council.py result JOB_ID --wait 30 --json
python scripts/council.py cancel JOB_ID
```

- Open the reported dashboard once the worker creates it. A folder can hold several successive jobs, so its dashboard shows the latest activity. Each completed job also keeps its own response snapshot in the run's `results/` directory. Add `--show` to see the tally and responses for that specific job. The result can contain private text.
- The result command waits only if you request it. Reaching the wait limit leaves the job running. All three management commands accept `--json`.
- Cancellation is cooperative. A provider call already in flight can finish and incur a charge. Repeating a cancellation request is safe. The manager never sends signals to processes.
- The worker can outlive the launching command. System shutdown or a host that closes all child processes can interrupt it. If work stops unexpectedly, check the job again. The manager detects a lost worker when reading its status, allowing a minute for interpreter startup.

| Result exit | Meaning |
|---|---|
| 0 | Complete. Confirm the evidence before sign-off. |
| 1 | Work finished with findings or review issues open. |
| 2 | Failed, interrupted, cancelled or invalid job. |
| 3 | Queued, running or cancelling. |

For a failed or interrupted job, inspect the run folder and its reports before following the [recovery steps](runner.md#recover-a-run). If the worker never created the run, start a new one. An interruption can happen after a provider received your question.

## Storage

Job metadata lives in `~/.council-jobs`. To separate accounts or projects, set `COUNCIL_JOB_DIR` to an absolute, private directory before launching and keep it set when checking that queue. Use an owner-only directory on Unix and a folder protected by your account permissions on Windows.

The job record contains the command, ID, timestamps, state, run folder and a handoff checksum. The worker receives the plan via a private pipe. The manager does not log prompts, credentials, answers or process output. The [review folder](runner.md) itself holds briefs and responses in plain text. Keep both locations private.
