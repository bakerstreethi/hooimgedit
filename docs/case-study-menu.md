# Case study 2: replace four photos and 18 lines of lettering on a torn-paper menu poster

Task: keep the layout, swap the 4 photos (dog sled, two portrait screenshots, a reindeer) and rewrite the card
as a sample "cast list" (placeholder names, not real people). The 4 inputs were phone screenshots, so the photos
were cropped out of the screenshots first (shared by both ways).

## Model usage for the task only (difference of usage snapshots before/after)

| | A: hooimgedit `recompose` | B: Claude writes its own script |
|---|---|---|
| Requests | 5 (first pass 3, correction 2) | 3 |
| Output tokens | 3,919 | 5,919 |
| New input (input + cache write) | 10,099 | 9,202 |
| Effective usage | about 221,000 | about 161,000 |
| Run time of the tool/script | 4 to 5 s | 2 s |

Both read the poster and a sheet of the new photos once. Tool pass 1 alone: 3 requests, 2,223 output tokens,
about 132,000 effective. The correction round was needed because paper tags lying on photos were lost
(a feature gap, fixed afterwards with `mode: "paper"`; building it is not counted).

## Result

Both outputs are almost identical: four photos swapped with the torn paper edge kept, all lettering replaced in a
matching serif, tags and stickers kept. Shared flaws: the white lettering on the ribbon sits half on the photo and
is hard to read; pill labels have a smeared end; the gift box and pine sprig are roughly cut; the photo
screenshots keep their play button / watermark.

## Honest reading

- No token advantage was shown here. The script in B was written by the same assistant that had just built the
  tool, so it used the same method and worked at the first try. A cold assistant would not (in case study 1 it
  needed 11 requests and about 17k output tokens).
- The tool still gives: one fixed, tested path; a 5 s run that does not depend on the assistant re-deriving
  segmentation; and the same result next time.
- What the assistant must supply either way: rough polygons for each photo, boxes for each line of text, colours.
  That is most of the output tokens in both ways.

## Limits

- Photo polygons and text boxes come from the assistant's eye (about 10 px accuracy); the tool repairs the edges.
- Real people in the screenshots: do not publish these images in a repository without permission.
