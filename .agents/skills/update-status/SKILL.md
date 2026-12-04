---
name: update-status
description: Scaffold or update STATUS.md using its declared schema; new projects use v2.
disable-model-invocation: true
---

# Create or update the `STATUS.md` at the repo root so it conforms to the project-tracking conventions in `.github/copilot-instructions.md`. If `STATUS.md` does not exist, create it with `schema_version: 2`. If `STATUS.md` exists, keep its declared `schema_version` unless the owner explicitly approves migration.

Rules:

- Frontmatter fields and their allowed values are defined in
  `schema/status-vN.yaml` for the declared version. Use them exactly; do not invent fields.
- If `schema/status-vN.yaml` for the target version is missing or unreadable, stop and report: `Cannot validate STATUS.md because schema/status-vN.yaml is unavailable.` Do not modify the file.
- `domain` is `work`. Use `schema_version: 2` for a new project; preserve an
  existing version unless the owner approves migration. Never downgrade v2.
- Under v2, `next_action` is limited to 400 characters. Do not truncate or
  rewrite an owner's value merely to make validation; obtain their decision.
  If owner confirmation is unavailable, leave `next_action` unchanged, flag validation as blocked, and include `[OWNER: shorten next_action to <=400 chars]` in the diff notes.
- Set `updated` to the current UTC date in `YYYY-MM-DD` format.
- You MAY set `id` (only if empty — it is immutable once set), `name`,
  `confidential` (default `false`), and anything under `extra` (e.g. `role`,
  `phase`).
- You MUST NOT fabricate the owner-meaningful fields `state`, `health`,
  `priority`, `next_action`. If they are unset, leave the `[OWNER: ...]`
  placeholder for the owner to fill.
- After the frontmatter, keep the `## Current state`, `## Done`, and `## Next`
  sections. Rewrite `## Current state` so it describes the project **as it is
  now** — it replaces the prose, it is not a changelog entry.

If you are unsure of a value, leave the `[OWNER: ...]` placeholder rather than
guessing. Then show me the diff.

## Migration note

The source prompt contained the unsupported prompt frontmatter key
`agent: agent`. Prompt agents and skills do not expose this key with equivalent
semantics, so it was not copied into skill frontmatter.
