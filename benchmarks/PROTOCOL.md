# Paired contract review

This tests **defect classification by the reviewers**, before any lead sees their answers. A model can identify the right requirement for the wrong reason. Review the examples before relying on its explanation.

## Fixed design

- Four small independent Python projects and an excerpt of the historical tally implementation at 4b6df62. Each has six binary requirements. An independent fixture author wrote the probes. The reviewer inputs contain neither the probe code nor the labels. The runner never imports the answer key.
- Each arm gets the identical question and source. Three blind, fresh calls per project, no tools, chat history, patches, added context, answer cache hits or feedback. Two repeats with base seeds 173 and 941, incremented by seat index. Alternate who goes first within pairs. The two arms together make 60 calls per model. Each arm makes 60 panel decisions across the two repeats (30 distinct requirements).
- Hex uses its unmodified query-council.sh at 76d4aab304cfdd5839c1b7e5597bf094bc91da1d, with the devil, maintainability and dx roles. Run each role separately because upstream addresses one Ollama seat by provider ID. Named uses the code review cast and provider from this checkout. Only the role, instructions and client differ.
- Both use the same local qwen2.5:14b model via the same loopback chat endpoint. A meter fixes temperature at 0.7, sets the same seed and 1024 output token limit, saves the payloads and counts, and checks delivery of each question. No model switch or resampling for poor answers. A transport failure stops the run, which can resume at the unfinished call.
- Score both using the same two-of-three rule so neither lead can bias the comparison. A missing, duplicated or unexplained vote abstains. A panel without two matching votes is incorrect. Primary metric is number of correct panel decisions. Also report defect precision, recall and F1, missed defects, false alarms, abstentions, per-project and per-repeat scores. Count unresolved defects as misses. Show any-reviewer coverage separately to reveal useful minority reports.
- Classification uses requirement IDs and labels. Reasons are retained for audit. No score for eloquence or number of findings. Report generation tokens and elapsed time separately. Repeats share requirements and are not independent projects. No claim about overall superiority, cross-vendor diversity, debate, tool use or patch quality follows from this experiment.

## Additional checks

The primary trial used 14B. Before scoring it, we added an identical 3B run to test sensitivity to model size. Each has 30 calls per arm. We corrected the call count wording above after collection. The inputs, labels, parser, aggregation and sampling settings stayed fixed.

We also ran one exploratory comparison with Python available, after observing weak detection in the first trial. It puts the two sets of reviewer instructions on one Codex host. Host fingerprints were recorded after the run to detect subsequent changes. They cannot establish that an agent used a given model. See [the reproduction notes](README.md).
