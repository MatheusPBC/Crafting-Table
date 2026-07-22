---
name: strong-review
description: Use when reviewing work produced by a cheaper or weaker model before accepting, continuing, committing, or shipping changes.
---

# Strong Review

## Overview

Use a strong model to verify whether weak-model work satisfied the brief without introducing regressions, scope creep, or hidden risk.

## When To Use

- After `small-exec` changes code.
- After a weak model summarizes code or test failures.
- Before accepting changes from a cheaper model.
- When deciding whether to run another weak-model iteration.

## Review Inputs

Require:

- Original task brief.
- Files changed.
- Diff or changed snippets.
- Verification output.
- Any blockers reported by the executor.

If inputs are missing, request them before approving.

## Review Checklist

- Did the executor stay inside `ALLOWED FILES`?
- Did it satisfy every `DO` item?
- Did it violate any `DO NOT` item?
- Is the change minimal?
- Are behavior and public contracts preserved unless explicitly changed?
- Is test coverage sufficient for the stated behavior?
- Are there security, data, auth, infra, or production risks?
- Is another weak-model pass safe, or does the task need strong-model implementation?

## Decision Rules

- Approve only with evidence.
- Request a weak-model retry only when the next task can be narrowly specified.
- Escalate to strong-model execution when the issue requires judgment, architecture, or ambiguous debugging.
- Never approve if verification was skipped unless the reason is explicit and acceptable.

## Output Contract

Return only this structure:

```text
DECISION:
[approve | retry-small | escalate-strong | reject]

REASON:
- [evidence-based reason]

FINDINGS:
- [severity] [path:line] [issue]

NEXT BRIEF FOR SMALL MODEL:
[only if decision is retry-small]

VERIFICATION NEEDED:
- [command/check]
```

## Common Mistakes

| Mistake | Fix |
| --- | --- |
| Trusting a clean summary | Inspect evidence or diff. |
| Asking weak model to debug ambiguity | Escalate to strong model. |
| Approving without tests | Require explicit verification or justified exception. |
| Reviewing only style | Prioritize correctness, regressions, and risk. |
