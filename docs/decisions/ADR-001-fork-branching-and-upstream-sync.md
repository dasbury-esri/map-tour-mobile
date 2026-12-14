# ADR-001: Fork branching and upstream sync

## Status

proposed

## Context

`map-tour-mobile` is a GitHub fork of Geo Trail Maps
(<https://github.com/dnkextra/geo-trail-maps>, MIT). When the fork was made on
2026-12-03, upstream was nine days old, had one developer and took several
commits a day. We want to keep taking upstream's improvements, and to offer
general-purpose features (photo points, for example) back to it. We also carry
files upstream does not want: project tracking, the publisher, and the trip
bundle schema.

Upstream keeps real email addresses out of its history with `.githooks/`.
This fork is public, so the same rule protects the owner's work address.

## Decision

1. `main` = upstream plus our additions. Upstream is brought in with
   `git fetch upstream && git merge upstream/main`. Never rebase `main` onto
   upstream, and never force-push `main`.
2. Anything offered upstream is built on its own branch cut from
   `upstream/main`. It contains app changes only, with no tracking files, no
   `publisher/` and no fork-only renames. That branch is then merged into our
   `main` like any other.
3. Changes to upstream-owned files stay small. Fork-only behaviour goes in new
   files where possible, so merges from upstream rarely conflict.
4. Every commit uses a GitHub noreply identity. The fork's hook wrappers
   (`scripts/hooks/`) run upstream's `.githooks/` email checks on every clone
   that has run `scripts/install-hooks.sh`.
   One exception, approved by the owner on 2026-12-13: our pre-push accepts GitHub's own `noreply@github.com`,
   which upstream commits made on GitHub's website carry. It identifies no person.
5. Upstream's release workflow only runs in `dnkextra/geo-trail-maps`. The fork
   gets its own `applicationId`, signing key and release workflow, so it
   installs alongside Geo Trail Maps.

## Consequences

- Upstream merges stay cheap while our edits to its files stay few. A large
  upstream refactor of a file we changed will cost a manual merge.
- Upstream offers need a little extra discipline: a separate branch, app-only
  content.
- The work-repo template assumes a fresh repo, and project-tracking's
  `install-agent-rules.sh` skips forks. So this repo's ADR-015 and ADR-024 blocks
  were added by hand, and that script's `--check` does not cover them.
