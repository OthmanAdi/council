# Check staged changes before a commit

Use this optional check when a substantial change needs review. It reads the local Git index and the seat reports. It makes no provider calls, installs no hooks and leaves the index alone.

## Review and sign

Run these commands from the target repository. Use the path to your copy of the skill for `scripts/review_gate.py`. Keep the run folder outside version control. Replace the sample path and names with your own.

```sh
python scripts/review_gate.py check .council/current --expect Ayo --expect Lea
```

1. If review is due, the check stops with exit code 1 and prints a staged review ID. Keep that ID with the brief. Inspect `git diff --cached` and give the council the staged changes, including any relevant binary artifacts. A working copy can have extra edits.
2. Run the [engineering review](engineering.md) and file the [seat reports](briefs.md). Verify the evidence yourself. After staging a fix, run the check again and recheck the new staged version.
3. Only when you have checked that the reports cover **this exact staged version**, replace `REVIEW_ID` below with its 16-character ID. Never automate the confirmation.

```sh
python scripts/review_gate.py sign .council/current --expect Ayo --expect Lea --confirm-reviewed REVIEW_ID
python scripts/review_gate.py check .council/current --expect Ayo --expect Lea
```

Signing requires a passing strict tally. It writes `review-receipt.json` in the run folder. Each subsequent check repeats the tally and compares the full staged fingerprint, required names and report hashes. A changed report, a missing reviewer or a different staged version needs fresh review. Keep earlier runs in their own folders.

## Optional pre-commit trigger

Add the **check** command to your existing pre-commit workflow and propagate its exit status. For a shell hook that loads a trusted skill from a fixed location, one line might read

```sh
python "$HOME/.agents/skills/named-council/scripts/review_gate.py" check .council/current --expect Ayo --expect Lea || exit 1
```

Without a receipt, the default trigger is 50 staged lines added and deleted in total. Renames count as a deletion and an addition. A binary file, a mode-only change or an empty file also triggers review. Use `--min-lines 1` for every change. An existing receipt is checked on any staged change, even below the threshold. An empty staged diff passes without a review.

The ID covers the paths, modes and object IDs in the index plus staged change statistics. The receipt covers the report text, inline proofs, standard briefs and regular files under `evidence/`. Save the exact test outputs or screenshots there before signing. Adding, changing or removing one invalidates the receipt. External links are outside this check. Review the content yourself. Anyone who controls the files can replace a receipt or skip a local hook. A clean checkout in CI has no staged diff and needs a separate review process.
