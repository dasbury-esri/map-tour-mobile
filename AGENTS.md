# Agent rules

Canonical agent-rules file for this repository. It binds every agent working
here (GitHub Copilot, and Claude where `STATUS.md` lists it under
`extra.agents`). Copilot reads `.github/copilot-instructions.md`; give Claude
a one-line `CLAUDE.md` containing `@AGENTS.md` if it works here.

Stable rules only. What is true now lives in `STATUS.md`. Do not copy volatile
facts in here.

## Where the rules live

- **Tracking contract** (`STATUS.md` fields, session logs, session closure,
  boundary, repo-relative paths): `.github/copilot-instructions.md`. It
  applies to every agent, not only Copilot.
- **Project conventions** (document roles, OS-agnostic paths): `CONVENTIONS.md`.
- **Local decisions**: `docs/decisions/` — immutable once active.

## This repository is a fork

`map-tour-mobile` is a fork of Geo Trail Maps (`upstream` =
`https://github.com/dnkextra/geo-trail-maps`, MIT). The app code under `app/`,
the Gradle files, `.githooks/`, `.github/workflows/`, `README.md`, `GLOSSARY.md`,
`PRIVACY.md`, `LICENSE`, `licenses/` and `THIRD_PARTY_NOTICES.md` come from upstream.
The tracking files (`STATUS.md`, `AGENTS.md`, `CLAUDE.md`, `CONVENTIONS.md`,
`docs/`, `schema/`, `scripts/`, `session-logs/`, `.github/copilot-instructions.md`,
`.github/prompts/`) are ours.

- Branching and upstream sync: `docs/decisions/ADR-001-fork-branching-and-upstream-sync.md`.
- Architecture (trip bundle, publisher, Map Tour path): `docs/decisions/ADR-002-architecture.md`.
- Keep edits to upstream files small and purposeful; every changed upstream line
  is a future merge conflict.
- **Commit identity is a GitHub noreply address**, never a real email, and no
  real email may appear in a commit message. Upstream's `.githooks/` enforce
  this; `scripts/install-hooks.sh` installs wrappers that run them together
  with the STATUS.md validator. Run it once per clone.
- The installed app's name and icon must not present it as an Esri product.

---

<!-- ADR-015 -->
## Verify before you report (ADR-015 — GLOBAL)

**Never trust a claim that rests solely on code written by yourself or an agent.**
A method cannot audit itself. Until something independent agrees — a separate
artefact, a tool we did not write, a different code path, a semantic check, or
the owner's eyes — a result is a hypothesis, not a finding, and is never
recorded as established. Where nothing independent exists, say so in the same
breath. Unknown defaults to suspect. Destructive actions need independent
evidence, not a passing check.

Full text: `project-tracking/docs/resources/agent-global-rules.md`
Reasoning: `homelab-ops/docs/decisions/ADR-015-verify-before-you-report.md`
<!-- /ADR-015 -->

<!-- ADR-024 -->
## Hybrid repo — two agents, one set of rules (ADR-024)

This repository (or, in a shared repo, each project whose `STATUS.md` lists
`copilot-enterprise` under `extra.agents`) is worked on by BOTH GitHub Copilot
Enterprise and Claude. Neither can see the other's transcript, so:

- Same rules for both: the STATUS contract, session-log convention, ADR
  immutability, and ADR-015 above. No cosmetic-only carve-out; no wider scope.
- Attribute everything: a `Co-Authored-By` trailer on every agent commit and an
  `agent:` line in every session-log header. "Which agent did this?" must be
  answerable from git alone.
- Findings about how the tracking stack works or fails go in THIS repo's
  session log, past tense, where the other agent reads them next session.
- In a shared repo, projects whose `STATUS.md` does NOT list `copilot-enterprise`
  are read-only for Copilot.
- Fetch before drafting and before asserting something is absent — two agents on
  two boxes on one repo will collide otherwise.

Decision record: `project-tracking/docs/decisions/ADR-024-hybrid-repos-two-agent-channel.md`
<!-- /ADR-024 -->
