---
name: session-log
description: Write a session log for the work just done, in manager-readable form.
disable-model-invocation: true
---

# Write a session log capturing the work from this session into `session-logs/YYYY-MM-DD-NNNN-session-log.md`

Steps:

1. Find the highest existing `NNNN` in `session-logs/` and use the next integer,
   zero-padded to 4 digits (e.g. if the highest is `0006`, use `0007`). Only
   consider filenames matching
   `^\d{4}-\d{2}-\d{2}-\d{4}-session-log\.md$` when computing the highest
   `NNNN`; ignore all others. If no matching files exist, start with
   `NNNN = 0001`.
2. Use the local system date in the workspace timezone (not UTC unless
   explicitly configured), formatted as `YYYY-MM-DD`, for the filename prefix.
   If the target filename already exists, increment `NNNN` until an unused
   filename is found.
3. Use `session-logs/SESSION-LOG-TEMPLATE.md` as the structure. If the template
   is missing or unreadable, stop and report:
   `Template not found at session-logs/SESSION-LOG-TEMPLATE.md; cannot generate session log.`
4. Write in **past tense**, in terms a **manager could read directly** — these
   lines are quoted verbatim in weekly reports. Describe outcomes, not vague
   activity ("Fixed the export that was dropping the last record," not "fixed
   the thing").
5. Fill in only what actually happened. Leave optional sections out if they do
   not apply (e.g. Photos/Supplies for a non-hardware session).

After writing the log, remind me to run `update-status` only if completed work
changed project status, priorities, blockers, or deliverable readiness.

## Migration note

Meta-note for maintainers only; do not include or act on this in generated
output.

The source prompt contained the unsupported prompt frontmatter key
`agent: agent`. Prompt agents and skills do not expose this key with equivalent
semantics, so it was not copied into skill frontmatter.
