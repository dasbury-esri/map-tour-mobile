# ADR-004: Signing in to ArcGIS from the app: OAuth with PKCE in the system browser

## Status

proposed

## Context

Publishing a trip needs an ArcGIS sign-in. Today the publisher uses `generateToken` with a typed username and
password (`publisher/src/maptour_publisher/arcgis_rest.py`), which:

- does not work for accounts that sign in through an enterprise or social login (the ArcGIS REST pages say a
  federated identity cannot use `generateToken`);
- puts the password into a terminal (Termux) or onto the command line of a tool the user has to install.

`docs/backlog.md` item 8 moves publishing into the app. Three routes were considered there (hand the zip to Termux;
run the publisher in the app with Chaquopy; port it to Kotlin). The Chaquopy trial (branch `spike/chaquopy`,
2026-12-07) ran Python and HTTPS to arcgis.com on the owner's phone, so the first in-app route needs only a token
from the app. The publisher already accepts one (`ARCGIS_TOKEN`, `cli.py`'s `_client`), and any route, Chaquopy or
Kotlin, needs the same sign-in.

The owner has registered the app with ArcGIS (client id `2P18AiuN0H0lLufF`, a public identifier). A client secret
also exists; this ADR does not use it.

What the ArcGIS documentation says (read 2026-12-07 through a fetch agent, the pages' own text; none of it tried yet):

- Authorization code with PKCE is supported on ArcGIS Online (since 2020) and Enterprise 10.8.1 and later.
  Authorize: `https://www.arcgis.com/sharing/rest/oauth2/authorize` with `client_id`, `response_type=code`,
  `redirect_uri`, `code_challenge`, `code_challenge_method=S256`, `state`, `expiration`.
  Token: POST to `.../oauth2/token` with `client_id`, `grant_type=authorization_code`, `code`, `redirect_uri`,
  `code_verifier`; the answer has `access_token`, `expires_in`, `username`, `refresh_token`,
  `refresh_token_expires_in`. Refresh: POST `client_id`, `grant_type=refresh_token`, `refresh_token`.
- The redirect URI must match one given at registration. A custom scheme is shown in an example for device apps;
  the page on registering OAuth credentials could not be read.
- A client secret is "not required" with PKCE, and "the code verifier ... are not substitutes for the client secret".
- The refresh token lasts two weeks by default (up to 90 days if asked; an organisation may cap it). The pages
  disagree on the access token: 30 minutes, "cannot be increased", on one, a 120-minute default on another.
- Enterprise and organisation sign-in uses that portal's own base URL.
- Not stated by any page read: whether social login (Google, Apple, Facebook) works on the authorize page, and
  whether a revoke endpoint exists for the user to call.

Standards: RFC 8252 (OAuth for native apps) says to sign in through the system browser, not an embedded web view,
and RFC 7636 defines PKCE.

## Decision

1. **Authorization code grant with PKCE (S256), as a public client.** No client secret is shipped in the app, the
   repo, a log or a document: anything inside an APK can be extracted, and PKCE does not need it.
2. **The system browser, as a Custom Tab (`androidx.browser`).** Not a `WebView`: it cannot share the user's saved
   logins or single sign-on, it hides the address bar the user would check, and RFC 8252 advises against it.
3. **Redirect `pathcast://auth`**, a custom scheme, registered with the ArcGIS app and caught by an intent filter
   on `MainActivity` (already `singleTask`, so the result arrives in `onNewIntent`). Android 12+ asks for an
   explicit `android:exported` and a `BROWSABLE` category, which the filter must carry. The `state` value is
   checked; a mismatch aborts the sign-in. The code verifier and `state` are kept in app-private storage until the
   code is used, since the system may stop the app while the browser is in front.
4. **The portal is a setting**, `https://www.arcgis.com` by default. A user on an ArcGIS Enterprise portal or an
   organisation URL enters that address, and every endpoint is built from it.
5. **Tokens live in the app only.** The refresh token is stored in app-private storage, encrypted with a key held
   in the Android Keystore; the access token is kept in memory and refreshed when it is within five minutes of
   expiring. The app hands the publisher the access token and the portal URL for one publish run; the publisher
   never sees the refresh token. Tokens are not logged and not put in a bundle, a story or an exported file.
6. **Sign out** deletes the stored tokens in the app. Whether the token is also revoked on the server is not
   decided (no revoke endpoint was found in the pages read); the interface says what a sign-out does.
7. **The publisher keeps both sign-ins.** The typed username and password stays for the command line (and Termux);
   `ARCGIS_TOKEN` already lets a token in. The in-app route calls the publisher's functions with a token and a
   portal, not through the command line.
8. **Sequence:** (a) the owner changes the registered redirect to `pathcast://auth`; (b) a short test with the
   owner's own token for the publisher alone; (c) the sign-in in Kotlin (Custom Tab, PKCE, token exchange,
   refresh, storage) with unit tests for the parts that are not Android (challenge, request bodies, state check,
   expiry); (d) the in-app publish button on the Chaquopy branch.

## Consequences

- Accounts with enterprise or social sign-in can publish, if the authorize page offers their login. This is the
  main thing to check on the first real sign-in. Seen 2026-12-07 on the owner's phone: the ArcGIS page in the browser tab
  offers the ArcGIS login, \"Your ArcGIS organization's URL\", and GitHub, Facebook, Google and Apple; the owner signed in with
  a built-in ArcGIS account and PathCast returned showing that username through `pathcast://auth`. A social or
  organisation login was **not completed**, so whether the token it gives can publish is unverified.
- The registered redirect must be a custom scheme. If ArcGIS refuses a custom scheme at registration, the fallback
  is an HTTPS redirect on a page the project controls, opened as an Android App Link, which costs a hosted file
  (`assetlinks.json`) and is not wanted unless needed.
- If the access token turns out to last only 30 minutes, a long publish (many photos, a big map picture) can
  outlast it. The in-app run must refresh between steps, or the publisher must accept a refresh callback. This
  needs measuring on a real publish, not assuming.
- The Kotlin sign-in is small (about 200 lines) and stays the same if the publisher later moves to Kotlin.
- A phone with no browser able to handle a Custom Tab falls back to the default browser; GrapheneOS ships Vanadium,
  which handles Custom Tabs.
- The refresh token is a long-lived credential on the phone (two weeks by default). Storing it encrypted limits
  what a copied app folder gives away, not what a rooted or unlocked phone does. Users on a shared device should
  sign out.
- The client id is public and may be committed; the client secret must not be, and the owner should rotate it if it
  was pasted anywhere shared.
- Checking: the owner's browser and accounts are the independent check for the sign-in; unit tests only check our
  own request building.
