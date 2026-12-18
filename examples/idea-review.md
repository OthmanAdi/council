# Would a meeting bot prevent missed deadlines?

> `/council` my idea for a meeting bot that assigns follow-up tasks. Who already does this? Is there evidence it cuts missed deadlines?

This example shows how to review a pitch before making a product claim. The meeting excerpt is fictional.

> **Alex** I can send the quote on Friday if Finance signs off.
>
> **Sam** Hold off. I’ll ask Finance first.

## What should the bot do?

The only firm commitment is Sam’s offer to ask Finance. Alex’s offer depends on approval. If the bot assigns Alex a Friday deadline, it invents an obligation. If it later counts that task as overdue, it also distorts the metric the product promises to improve.

## Three reviewers, three checks

| Reviewer | Question | What would settle it |
|---|---|---|
| Mira, researcher | Which existing tools already capture this handoff? | Check dated product documentation and try the same exchange. Record whether each tool preserves the condition. |
| Jo, analyst | Do teams actually miss fewer deadlines? | Compare overdue rates for commitments that owners confirmed. Track false assignments separately. |
| Dev, project lead | What goes wrong if the bot acts immediately? | Replay the exchange. A task assigned to Alex before approval is a concrete failure. |

## Decision

Test a narrower idea. Let the bot draft Sam’s follow-up and keep Alex’s offer conditional until Finance responds. Show both people the exact words behind each proposed task.

Whether that workflow is new remains open until someone checks earlier products. Whether it reduces missed deadlines remains open until teams use it. The transcript already gives us one reason to change the design before building it.

[How to run an idea review](../references/ideas.md)
