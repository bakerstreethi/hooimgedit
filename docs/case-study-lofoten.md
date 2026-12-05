# Case study: swap the background and the title of a stylised poster

**Task.** Keep the people, replace the background with a Lofoten photo, change the title
to "冬天去罗浮敦过圣诞". The input is a stylised AI poster (cartoon lettering, sticker
outlines, doodles). The images are not included because they show real people; the
numbers and observations are.

## Model usage for the task only

Difference of usage snapshots taken before and after each run.

| | Assistant writes its own image code | `recompose` v1 | `recompose` v2 |
|---|---|---|---|
| Requests | 11 | 3 | 4 (first pass + one failed correction) |
| Output tokens | 16,943 | 3,586 | 2,712 |
| New input (input + cache write) | 28,920 | 11,259 | 10,474 |
| Effective usage* | about 545,000 | about 98,500 | about 140,500 |

\*Effective usage weighs cache reads at 0.1, cache writes at 2 and output at 5. Cache
reads grow with the length of the surrounding conversation (the v2 run was in a longer
one), so compare output and new input first. Building the tool is not counted. The
assistant that wrote the boxes had already seen the poster.

## Results

- **Assistant alone:** complete; some old snow left near the tree.
- **`edit_poster` (OCR route):** not usable. OCR split the stylised title into fragments
  and the edit landed in the wrong place. This is why `recompose` exists.
- **`recompose` v1:** people clean; title colour wrong; tree top lost; doodles lost.
- **`recompose` v2, first pass:** framing and title style close to the assistant's
  result; doodles carried over; tree mostly kept. Leftovers: old ground at the tree base
  and a stone wall between two people. A correction with an over-large `exclude` box
  erased part of a person, so the first pass was kept (this is why the skill says to
  keep `exclude` boxes tight and to revert when a correction makes things worse).

## What we learned

- The saving is in what the AI no longer writes (segmentation code, trial and error),
  not in the image reading; both routes look at the poster.
- OCR is the wrong first step for stylised lettering. An AI that reads the image and
  points at it is more reliable; the tool should only measure and draw.
- Decor that follows a subject (outlines) must be regenerated from the new shape;
  scattered decor can be copied or re-scattered.
- Not covered: font matching, swapping a person (outline redraw is tested only on
  synthetic masks), thin structures against pale backgrounds (a larger segmentation
  model such as BiRefNet-lite might help but was not testable in our sandbox).

## 摘要

在一张艺术字海报上换背景和标题：AI 自己写图像代码约用 1.7 万输出 token，清单方式约 0.3 万。
清单方式的画面已接近但仍有残留，属于实验功能。换人和字体匹配尚未验证。
