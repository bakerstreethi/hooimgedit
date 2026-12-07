# HooImgEdit: the one workflow

This is the single definition of how the plugin works. The skill text, the tool descriptions and the hosted guide all follow it. If they disagree, this page is right and the others are bugs.

## Roles

- **The AI** looks at the picture once and writes an **inventory** (the manifest). It decides what is in the picture. It never touches pixels: no cropping, resizing, masking, compositing, generating, and no page of its own.
- **The service** does every pixel step. One engine, one pipeline.
- **The person** gets a finished picture and, if they want, an editor for fine tuning.

## The pipeline

```
 1. get the picture      attached file / imageUrl / uploadId (create_upload when the host cannot pass files)
 2. inventory            AI -> manifest: text lines, picture areas (with shape), cut-out things, background, new pictures to place
 3. decompose  (service) read manifest -> measure paper colour -> per text line: measure fill/stroke, erase old lettering
                         -> per picture area: window (rectangle, tilted quad or ellipse), place the new picture whole
                         -> per cut-out thing: lift out, fill the hole from its surroundings
                         => ONE layer document (the same data the editor edits)
 4. (later) refine       optional AI pass before output: stylised lettering, effects
 5. output     (service) A. finished PNG: the layer document composed on the server   -> imageUrl
                         B. editor: the same layer document opened in the browser      -> editorUrl
```

Steps 1 to 4 happen once per call. Output A and B read the same document, so the finished picture and what the editor exports are the same picture.

## One tool

`edit_poster(image | imageUrl | uploadId, imageSize, photos?, manifest)` returns `imageUrl` (finished PNG), `editorUrl` (same layers, editable), `unlistedPictures`, `warnings`. The AI never chooses between "make a picture" and "open an editor". `create_upload` exists only for hosts that cannot pass files.

Older tool names (`open_poster_editor`, `recompose_poster`) are accepted as aliases of `edit_poster`.

## What stays untouched

Every element carries a "changed" flag. Unchanged elements are never erased, cut out or redrawn: their original pixels are used. Only elements the person named are touched. In the editor an element stays original until the person edits it.

## Picture windows

A picture area is a **window**, not a crop. The new picture is kept whole; the window shape (rectangle, tilted quad, ellipse) only masks it, with a smooth edge. In an upright window the person can zoom and move the picture inside the window (editor sliders; manifest `zoom`, `focus`). A tilted window keeps its tilt (the picture is laid on it with a perspective warp).

## When something fails

The AI reports plainly what failed or was blocked and stops. It does not generate, crop, composite or build a substitute and call it the result. The installed skill carries no scripts and no offline fallback: a host sandbox has no OpenCV and running anything there is a different, unverified route. The repository's CLI (`hoo.py`) is for people running the engine themselves, not for hosted AI agents.

## Known limits

- Replacing the background, `decor` and `outline` change pixels beyond the layers; for those the older compositor writes the PNG.
- Stylised lettering cannot be retyped; it is kept as a movable picture.
- Tilted windows keep a pre-fitted crop (no move/zoom inside yet).
- Cut-out quality depends on the saliency model, which needs a server with at least 900 MB of memory; smaller servers use the box-only path.
