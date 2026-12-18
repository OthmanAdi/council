# Review a change before a turn ends

Install this optional check if you want a second opinion as Claude Code or Codex finishes a turn. One selected provider reviews the staged and unstaged text changes in the current Git checkout. An actionable verdict can ask the host to investigate once more. Automatic review starts off. It never signs the [staged review receipt](review-gate.md).

## Inspect before enabling

Run these commands **from the repository you want reviewed**. Replace the script path with its absolute path in your trusted Council installation. Keep that installation outside the work you review. The examples below use a shell with Council installed under `~/.agents/skills`.

```sh
python -I "$HOME/.agents/skills/council/scripts/auto_review.py" preview --show-diff
```

Preview only reads Git. It shows the exact prompt and patch when reviewable. The hook includes all tracked changes in this checkout, including changes made by other people and other sessions. It ignores untracked files and submodule contents. It does not read chat history, screenshots or the message the agent just wrote.

Choose **one** destination. To use a model already installed in a local Ollama server with cloud features disabled, run

```sh
python -I "$HOME/.agents/skills/council/scripts/auto_review.py" enable --model ollama:qwen2.5:14b
```

For a signed-in Codex reviewer, the following choice authorizes sending future reviewable patches in this checkout to its provider. Use it only if the project permits that transfer. Replace both instances of `codex` with `claude-cli` for Claude Code. The [provider guide](providers.md) covers API seats, sign-ins and network behavior.

```sh
python -I "$HOME/.agents/skills/council/scripts/auto_review.py" enable --model codex:default --allow-remote codex
```

Enabling records your decision locally. It never modifies your host settings. Add `--max-blocks 0` for notices only. The default permits one continuation per session and checkout. Two or three are also available. Even after the cap, new changes can trigger a paid review and an informational warning. There is no automatic switch to another provider.

## Connect the host

Print the configuration for your host.

```sh
python -I "$HOME/.agents/skills/council/scripts/auto_review.py" snippet --host claude
python -I "$HOME/.agents/skills/council/scripts/auto_review.py" snippet --host codex
```

Merge the chosen entry into the existing `hooks.Stop` array. Keep other hooks intact and avoid duplicate registrations. Restart the host or reload hooks. Check that the generated command uses your own trusted copy of Python and Council.

- [Claude Code](https://code.claude.com/docs/en/hooks#stop) accepts the JSON in `.claude/settings.local.json`. The snippet uses the executable and argument list form.
- [Codex](https://developers.openai.com/codex/hooks/) accepts the JSON in a trusted project's `.codex/hooks.json`. Use `/hooks` to review and trust the exact command. On Windows the generated Codex command targets PowerShell. On macOS and Linux it uses shell quoting. If you have configured a different shell, adapt the quoting first.

You can also put the entry in your user settings to avoid storing local paths in a shared project. A checkout without your separate user-local opt-in gets no review. A host configuration can run arbitrary commands, so inspect it before you trust it.

## What happens at Stop

The hook runs synchronously. An unchanged diff among the last 16 valid reviews in the session is skipped, along with a clean tree or a turn already extended by a stop hook. The hook rejects large patches, known sensitive paths, likely credentials, binary diffs and unreadable text. These checks are conservative and cannot guarantee that private material stays out of a patch. Use a sanitized manual review if any contents are sensitive.

The reviewer returns `PASS` or one blocking category and a numbered location. A valid block highlights a possible crash, data error, behavior regression or test failure. The original reviewer text is never forwarded as an instruction. The host should verify the location against the code. A malformed reply, stale patch, lock conflict or reviewer error permits the turn to end with a warning. A warning or a quiet return does not certify the work.

The combined patch limit is 96 KiB. Each staged or unstaged list is limited to 80 paths and 12,000 bytes. The reviewer gets a 60-second timeout and the host hook a 100-second timeout. The user-local settings, session fingerprints and counts live under `~/.council/auto-review/`. Council stores no prompt, diff, transcript, credentials or reviewer prose there.

## Turn it off

From the same checkout run

```sh
python -I "$HOME/.agents/skills/council/scripts/auto_review.py" disable
```

This removes the project approval. To stop the host from invoking the inert script, also remove just the generated hook entry from its settings. Session fingerprints stay local.
