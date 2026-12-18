# Challenge a finding and keep the original

A reviewer can ask for more evidence, contradict another reviewer or change their mind. Keep those replies alongside the first report. Only a separate [recheck](briefs.md#round-2) can resolve a finding.

## From a conversation

```text
/council my idea for a meeting bot. Check whether it already exists and debate the weakest claim.
$council this screenshot with both hosts. Ask Jo what evidence would change her mind.
```

For hands-on work, let the host gather the evidence first. A mixed panel can inspect screenshots, supplied sources and observations. It cannot run commands or search for missing sources. Tell the owner when a claim stays open for this reason.

## A mixed panel

From the skill folder, preview the exact recipients, inputs and first prompts. Choose the active host. Replace the example paths with your own.

```sh
python scripts/council.py run .council/pitch --host claude --mix --kind idea --brief pitch.txt --file research.md --image design.png --show-prompts
```

The example puts Mira and Dev on Claude Code and Jo on Codex. With `--host codex` the assignments reverse. Without the second signed-in client all three stay on the selected host. Without any CLI, use the normal host skill. A [custom roster](runner.md#choose-other-reviewers) gives you control over names, jobs, models and providers.

Add `--execute` to run the previewed command once you have approval to share those inputs. To require the same inputs and recipients at execution, copy the preview fingerprint into `--expect-inputs FINGERPRINT`. If a login, file or recipient changes the plan, Council asks for a fresh preview.

## Ask one reviewer

```sh
python scripts/council.py followup .council/pitch --seat Jo --host codex --question "Which source would disprove that?" --execute
python scripts/council.py status .council/pitch
```

The reviewer receives the original brief, images and their own report. Other seats receive nothing. To continue that exchange add `--after EXCHANGE_ID` and give the same reviewer a new question. Council includes the selected exchange's question and reply. Older exchanges stay out. Reattach any additional images you still need. You can also attach [new evidence](context.md).

Leave out `--seat` to ask everyone. Leave out the question and attachments to challenge each selected reviewer's own assumption automatically. Use `--mix` to permit both CLI recipients again, or repeat the explicit provider permissions for an API roster.

## Hold a debate

```sh
python scripts/council.py debate .council/pitch --mix --probe --question "Which benefit is supported by evidence?" --execute
```

1. The optional `--probe` step asks each reviewer to turn their weakest assumption into a testable claim, answer it and identify any missing evidence.
2. Every seat sees its first answer and the competing reports. When probing in the same command, it sees the clarifications too. Earlier private follow-ups stay out. Council strips explicit seat names and the machine-readable tally from peer reports. Writing style or a quotation might still identify a reviewer.
3. The first seat's model receives a fresh chair assignment. It summarizes the evidence, changes of position, remaining disagreements and the smallest decisive test. The chair does not vote or sign off.

A three-seat debate uses up to four fresh calls. Probing adds up to three. A targeted follow-up takes one. Each call includes the screenshots selected for that discussion, including the first round's images. A recheck uses only new attachments. For a single command, add `--probe --debate` to `run` after inspecting the recipients. The runner waits for every blind report before sharing any. Prompts based on answers that do not yet exist cannot be previewed in advance. Use separate commands if you want to inspect each stage.

## Read the result

Open `index.html` in the run folder and select a discussion, or read the indicated `result.txt`. A question or rebuttal does not edit the initial reports or affect the tally. Discussions happen before the recheck. Keep the original brief, images and reports unchanged.

Repeating an identical exchange checks saved answers and retries missing seats. Use a changed question to create a new exchange. A missing or malformed original report must be [recovered](runner.md#recover-a-run) first. Add `--background` to hand the run to a [tracked worker](background.md).
