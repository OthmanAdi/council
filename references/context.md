# Give a reviewer the right evidence

Start with the exact question, then add only the material needed to check it. An ordinary review has no automatic file search or chat history. These examples preview the selection without contacting a model.

```sh
python scripts/council.py run .council/preview --host claude --question "Check the dashboard against this screenshot" --file scripts/dashboard.py --image docs/review.png --show-prompts
python scripts/council.py run .council/login --host codex --question "What happens when login fails?" --root ./app --auto-context
python scripts/council.py run .council/decision --host claude --question "Which assumption drove our choice?" --chat ./conversation.jsonl --turns 4
```

Check the selected names, byte counts and fingerprints. Use `--show-prompts` to read the outgoing text. Open each original screenshot to inspect its visible content and metadata. Only add `--execute` when you have permission to share those inputs with the named reviewers. Signed-in cloud clients still send material to their providers. See [provider choices](providers.md).

Use `--expect-inputs FINGERPRINT` at execution to reject changes since your preview. For a host-selected excerpt of the current conversation, `--chat -` accepts the same UTF-8 JSON or JSONL through standard input. Supply the selected messages again when executing. Council never reads a host's entire conversation store. Prepared screenshots stay under the private run's evidence folder and are checked by hash on resume.

## Files

Repeat `--file` to attach up to 32 UTF-8 files. Relative paths start at the current directory or `--root`. To select a file outside that directory, name its absolute path. Only its basename appears in the manifest. Choose regular files, without parent traversal, symlinks or junctions.

`--auto-context` matches words from the question or brief against Git-tracked paths beneath the root. It ranks filename matches above folder matches and reads the current working copies, including unstaged edits. It adds up to five source or documentation files totaling at most 40 KiB. Explicit files take priority. Hidden paths, common secret files, generated directories, binaries and oversized files are skipped. If the preview misses a key file, remove `--auto-context` and name the files yourself. The question and all attached text together must fit in 256 KiB.

## Screenshots

Repeat `--image` for up to four PNG, JPEG, GIF or WebP files totaling at most 10 MiB. The reader checks signatures and limits, then passes the original bytes. It does not remove metadata, redact images or extract text. Use a sanitized copy and a model that supports the format. Provider limits may be lower.

## Chat

`--chat` takes one explicit export, up to 8 MiB. The reader never looks for conversations in your account or on disk. It accepts a JSON array, a JSON object with a `messages` array, or JSONL records from Claude Code and Codex. For example, a small export could contain

```json
[
  {"role":"user","content":"Which setting broke the preview?"},
  {"role":"assistant","content":"The output folder changed."}
]
```

The digest includes the last ten user exchanges by default. Select 1–100 with `--turns`. Each exchange contains the user message and the last visible assistant reply if present. The reader excludes structured system and developer records, tool calls and results, reasoning blocks, slash-command wrappers and marked commentary. It rejects malformed exports and detected mixed sessions. If the export is too large, save a smaller one first.

The reader masks common credential patterns in attached text. A secret pasted into ordinary prose, code or a screenshot can still get through. The question and `--brief` are supplied as written. Check them yourself and keep run folders private.
