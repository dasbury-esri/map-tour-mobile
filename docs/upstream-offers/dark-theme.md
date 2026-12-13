# Offer to Geo Trail Maps: dark window theme

- Branch: `offer/dark-theme`, one new file. Cut from the last upstream commit this fork has merged, not from
  `upstream/main`: the upstream email check refuses to push a later upstream commit (GitHub's web-merge address).
  It merges into `upstream/main` without conflict.
- Open it, when the owner chooses to, from
  <https://github.com/dnkextra/geo-trail-maps/compare/main...dasbury-esri:map-tour-mobile:offer/dark-theme>
- Status: prepared 2026-12-13, not sent.

## Title

Declare a dark window theme for dark mode

## Body

With Android's expanded dark theme turned on, colors on the map screen show with their lightness flipped: in
screenshots a yellow line came out dark brown and white outlines came out black.

The app draws itself dark when the phone is in dark mode, but its only window theme is
`android:Theme.Material.Light.NoActionBar`. The [Android 16 QPR2 post](https://developer.android.com/blog/posts/android-16-qpr-2-is-released)
says the system uses the app's `isLightTheme` attribute to decide whether to invert it.

This adds `res/values-night/themes.xml` with a dark parent and `isLightTheme="false"`. Light mode is unchanged.

I found no existing `values-night` folder or `isLightTheme` on your branches (checked 2026-12-13).

Tested on one phone (GrapheneOS) in a fork with other changes: with the file added, colors are correct in dark mode.
Not tested on upstream's own build.
