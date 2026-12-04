# S3b: alt text, attribution, video and edited images (2026-12-03)

The owner reopened the published story `efe8ae1048ae4489a12b57ac23455b85`
(first made by publisher 0.2.0, captured in `../s3-first-publish-2026-12-03/`)
in the builder:
- added places, photos and a video;
- used the builder's AI alt text on photos;
- added photo attribution;
- republished.

Captured with `curl`, without signing in. **Do not edit these files.**

| File | Source |
|---|---|
| `item.json` | item properties |
| `data.json` | item data (the published story) |
| `resources.json` | the item's resource list (names only; no binaries captured) |

## What it shows

- **Alt text** is `alt` on the `image` node's `data`, and plain text.
- **Attribution** is `attribution` on the `image` node's `data`. It is HTML:
  one value has an `<a href=…>` link.
- **There is no per-photo caption in a tour.** The text that sits beside the
  photos is the place's own paragraph nodes (`contents`). The paragraph
  nodes hold HTML: an apostrophe is stored as `&apos;`, and links as `<a>`.
- **AI alt text can fail.** Both `alt` values here are the builder AI's
  failure message, "There is not enough information available to suggest
  alternative text for this content", stored as if it were the description.
  The other two images have no `alt`.
- **Edited images:** photos edited in the builder's image editor get
  `expressImage` (a PNG resource) and `expressImageDataId` (an
  `express-image-data` resource), plus a `config.placement` crop.
- **Video:** a `video` node (`autoplay`, `hasControls`, `loop`) and a `video`
  resource with an `.mp4` file.
- `isExpandable: false` appears on images the owner touched; untouched images
  lack it.
