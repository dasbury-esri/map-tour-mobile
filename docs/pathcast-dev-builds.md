# PathCast dev builds

Development APKs of the app are built by GitHub Actions
(`.github/workflows/pathcast-dev-apk.yml`), never on a developer machine.

| | |
|---|---|
| App name | PathCast dev |
| Package ID | `com.davidasbury.pathcast.dev` (installs alongside Geo Trail Maps) |
| Version | upstream's version + `-pathcast-dev.<run number>`; versionCode = run number + 100 |
| Signing key | RSA 4096, alias `pathcast-dev`, made by `scripts/pathcast-signing-setup.sh` |
| Certificate SHA-256 | `c2b44e3a39ca2124faf15c936307e8c17e0c71356efce904246cd0bcb593e14a` (key made 2026-12-03) |
| Where the key lives | GitHub Actions secrets, plus the owner's password manager; nowhere else |
| Releases | GitHub pre-releases tagged `pathcast-dev-v…` |

The app name and package ID are changed only in the CI checkout. Upstream's
`app/build.gradle.kts` and `strings.xml` stay as they are in git, so upstream
merges don't conflict. The permanent package ID waits until the account
question is settled (after the planning session the week of 2026-12-07).

## One-time setup (owner)

```
cd <your clone of map-tour-mobile> && git pull
bash scripts/pathcast-signing-setup.sh --dry-run
bash scripts/pathcast-signing-setup.sh
```

The dry run makes a throwaway key in a temp folder and sends nothing to
GitHub. The real run sets two secrets and one variable on the repo, then says
what to put in the password manager before deleting `~/pathcast-signing`.

## Building

```
gh workflow run pathcast-dev-apk.yml --repo dasbury-esri/map-tour-mobile
```

Or use **Actions → PathCast dev APK → Run workflow** on GitHub.

Each run:
- runs upstream's unit tests;
- builds the release APK;
- checks it with the SDK's own tools: `aapt2` confirms the package ID, version
  and label, and `apksigner` confirms the signing certificate matches
  `PATHCAST_DEV_CERT_SHA256`;
- publishes a pre-release.

## Installing with Obtainium

- Add the app from `github.com/dasbury-esri/map-tour-mobile`. Type it rather
  than pasting it: a mangled URL, such as `https//…`, makes Obtainium treat
  the page as plain HTML.
- Check that the options heading reads **"Additional options for GitHub"**.
  If it says HTML, set **Override source** to **GitHub**. The two options
  below exist only for the GitHub source.
- Turn on **Include prereleases**.
- Set **Filter release titles by regular expression** to `^PathCast dev`.
  Leave "Custom APK link filter" empty.
- Optionally, put the certificate SHA-256 above in **Expected signing
  certificate hashes**.

The certificate fingerprint is in each release's notes. Obtainium, or
AppVerifier, can compare it with the installed app.
