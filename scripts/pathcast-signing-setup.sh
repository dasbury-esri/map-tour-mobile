#!/usr/bin/env bash
# Create the PathCast dev signing key and hand it to GitHub Actions.
#
# Run once, on the owner's own computer (not CI, not an agent box):
#   bash scripts/pathcast-signing-setup.sh --dry-run   # make a key in a temp folder, touch nothing on GitHub
#   bash scripts/pathcast-signing-setup.sh             # the real thing
#
# What it does:
#   1. generates a PKCS12 keystore with one RSA 4096 key (alias pathcast-dev), random password;
#   2. stores it in the repo as two Actions secrets, which .github/workflows/pathcast-dev-apk.yml reads:
#        PATHCAST_DEV_KEYSTORE_BASE64   the keystore, base64
#        PATHCAST_DEV_CREDENTIALS_ENV   credentials.env in the form app/build.gradle.kts reads
#      and the certificate's SHA-256 fingerprint as the Actions variable PATHCAST_DEV_CERT_SHA256,
#      which the workflow checks every APK against;
#   3. leaves the keystore and credentials.env in ~/pathcast-signing (mode 700) for you to put in
#      KeePassXC, then delete.
#
# It refuses to overwrite an existing keystore or existing secrets.
# Needs: keytool (a JDK), gh signed in with admin rights on the repo, python3, base64.

set -euo pipefail

REPO="dasbury-esri/map-tour-mobile"
ALIAS="pathcast-dev"
DRY_RUN=0
[[ "${1:-}" == "--dry-run" ]] && DRY_RUN=1
[[ $# -gt 0 && $DRY_RUN -eq 0 ]] && { echo "usage: $0 [--dry-run]" >&2; exit 2; }

fail() { echo "STOP: $*" >&2; exit 1; }

# Secret names and variables go through `gh api` (the REST API), which works on
# older gh releases whose `gh secret list` has no --json and that may lack `gh variable`.
secret_names() { gh api "repos/$REPO/actions/secrets" --jq '.secrets[].name'; }

for cmd in keytool python3 base64; do
  command -v "$cmd" >/dev/null || fail "$cmd not found"
done

if [[ $DRY_RUN -eq 1 ]]; then
  DIR="$(mktemp -d "${TMPDIR:-/tmp}/pathcast-signing-dryrun.XXXXXX")"
else
  command -v gh >/dev/null || fail "gh not found"
  echo "Using $(gh --version | head -1)"
  gh auth status --hostname github.com >/dev/null 2>&1 || fail "gh is not signed in to github.com (run: gh auth login)"
  perm="$(gh repo view "$REPO" --json viewerPermission --jq .viewerPermission)"
  [[ "$perm" == "ADMIN" ]] || fail "gh's account has $perm on $REPO; setting secrets needs ADMIN"
  existing="$(secret_names)" || fail "could not list the secrets on $REPO"
  for s in PATHCAST_DEV_KEYSTORE_BASE64 PATHCAST_DEV_CREDENTIALS_ENV; do
    if grep -qx "$s" <<<"$existing"; then
      fail "secret $s already exists on $REPO. Replacing a signing key means every installed dev build must be uninstalled first. If that is really intended: gh secret delete $s --repo $REPO, then run this again."
    fi
  done
  DIR="$HOME/pathcast-signing"
fi

KS="$DIR/pathcast-dev.keystore"
CREDS="$DIR/credentials.env"
[[ -e "$KS" ]] && fail "$KS already exists; not overwriting a signing key"

umask 077
mkdir -p "$DIR"
chmod 700 "$DIR"

PATHCAST_PW="$(python3 -c 'import secrets; print(secrets.token_urlsafe(24))')"
export PATHCAST_PW

echo "Generating the key (RSA 4096) in $KS ..."
keytool -genkeypair -storetype PKCS12 -keystore "$KS" -alias "$ALIAS" \
  -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=PathCast dev" \
  -storepass:env PATHCAST_PW -keypass:env PATHCAST_PW >/dev/null 2>&1 \
  || fail "keytool could not create the keystore"

# The workflow writes the keystore as release.keystore next to this file.
cat >"$CREDS" <<EOF
KEYSTORE_FILE=release.keystore
KEYSTORE_PASSWORD=$PATHCAST_PW
KEY_ALIAS=$ALIAS
KEY_PASSWORD=$PATHCAST_PW
EOF

# SHA-256 of the certificate, lowercase hex without colons (the form apksigner prints).
FP="$(keytool -list -v -keystore "$KS" -alias "$ALIAS" -storepass:env PATHCAST_PW \
      | sed -n 's/^[[:space:]]*SHA256:[[:space:]]*//p' | tr -d ':' | tr 'A-F' 'a-f')"
[[ "$FP" =~ ^[0-9a-f]{64}$ ]] || fail "could not read the certificate fingerprint (got '$FP')"
unset PATHCAST_PW

if [[ $DRY_RUN -eq 1 ]]; then
  echo
  echo "SUMMARY (dry run: nothing sent to GitHub)"
  echo "  keystore:     $KS"
  echo "  credentials:  $CREDS"
  echo "  fingerprint:  $FP"
  echo "  Delete the dry-run folder when done: rm -r '$DIR'"
  exit 0
fi

echo "Storing the secrets and the fingerprint on $REPO ..."
base64 -w0 "$KS" | gh secret set PATHCAST_DEV_KEYSTORE_BASE64 --repo "$REPO"
gh secret set PATHCAST_DEV_CREDENTIALS_ENV --repo "$REPO" <"$CREDS"
if gh api "repos/$REPO/actions/variables/PATHCAST_DEV_CERT_SHA256" >/dev/null 2>&1; then
  gh api -X PATCH "repos/$REPO/actions/variables/PATHCAST_DEV_CERT_SHA256" \
    -f name=PATHCAST_DEV_CERT_SHA256 -f value="$FP" >/dev/null
else
  gh api -X POST "repos/$REPO/actions/variables" \
    -f name=PATHCAST_DEV_CERT_SHA256 -f value="$FP" >/dev/null
fi

# Check from GitHub's side: both secret names listed, and the variable reads back.
listed="$(secret_names)"
for s in PATHCAST_DEV_KEYSTORE_BASE64 PATHCAST_DEV_CREDENTIALS_ENV; do
  grep -qx "$s" <<<"$listed" || fail "secret $s is not listed on $REPO after setting it"
done
[[ "$(gh api "repos/$REPO/actions/variables/PATHCAST_DEV_CERT_SHA256" --jq .value)" == "$FP" ]] \
  || fail "variable PATHCAST_DEV_CERT_SHA256 does not read back as $FP"

echo
echo "SUMMARY"
echo "  Secrets PATHCAST_DEV_KEYSTORE_BASE64 and PATHCAST_DEV_CREDENTIALS_ENV are set on $REPO."
echo "  Certificate SHA-256: $FP"
echo "    (also stored as the Actions variable PATHCAST_DEV_CERT_SHA256)"
echo
echo "  NOW, before deleting anything:"
echo "    1. In KeePassXC, make an entry 'PathCast dev signing key'."
echo "    2. Attach $KS and $CREDS to it (Advanced -> Attachments)."
echo "    3. Put the fingerprint above in its Notes."
echo "  Then delete the local copy: rm -r '$DIR'"
