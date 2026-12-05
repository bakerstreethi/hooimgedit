# Cases: how the demo images were made / 示例图是怎么做出来的

All three posters are original CC0 art from [`examples/`](../../examples) (made by `examples/generate.py`), so they can be shown here. Timings are wall-clock on a small cloud machine; each includes text recognition on the first run. / 三张海报都是 `examples/` 里的原创 CC0 作品。耗时是在一台小型云主机上的实测，首次运行含文字识别。

## 1. Translate three lines to Chinese / 三行译成中文
Poster `examples/slow-days.png` → `docs/cases/zh-before.png`, `zh-after.png`.
```bash
python3 hoo.py edit slow-days.png \
  -r "MAKE ROOM" "慢下来" -r "FOR SLOW DAYS" "给慢日子留白" \
  -r "WALK / REST / BEGIN AGAIN" "散步 / 休息 / 重新开始" -o slow-days-zh.png
```
Result: 3 lines changed, 0 warnings, **3.1 s**. The small English lines I did not mention stay untouched. / 3 行已改，无警告，**3.1 秒**；没提到的小字原样保留。

## 2. Change words / 改几个词
Poster `examples/scenic-route.png` → `text-before.png`, `text-after.png`.
```bash
python3 hoo.py edit scenic-route.png \
  -r "SCENIC ROUTE" "SLOW ROUTE" -r "LESS RUSH. MORE ROOM." "LESS RUSH. MORE VIEW." -o scenic-edited.png
```
Result: 0.35 s after the poster was analysed once. The tool warned that the font could not be matched for two lines: size and colour were measured, the typeface is a look-alike (the new text is slightly narrower). / 海报分析过一次后 0.35 秒。工具提示有两行没能匹配字体：字号和颜色已测量，字体是相近的（新字略窄）。

## 3. Swap a photo / 换照片
Manifest (rough polygon of the photo area, one paper-tag sticker kept on top) and a new image `new-photo.png`:
```json
{"paper": [360, 200],
 "photos": [{"polygon": [[0,540],[40,525],[100,545],[180,560],[260,560],[330,545],[420,535],[520,525],[600,490],[720,470],[720,960],[0,960]],
             "image": "new-photo.png", "focus": [0.5, 0.5]}],
 "subjects": [{"box": [585, 300, 662, 440], "mode": "paper"}]}
```
```bash
python3 hoo.py recompose scenic-route.png manifest.json -o scenic-photo.png
```
Result: 0.7 s, no warnings. The torn white edge and the red ring stay; only the photo area changed. The old sun is gone because the whole area is replaced. / 0.7 秒，无警告。撕纸白边和红圈保留，只有照片区域变了；旧的太阳随整块区域一起被替换。

## Real-job numbers / 真实任务的数据
See [case-study-lofoten.md](../case-study-lofoten.md) and [case-study-menu.md](../case-study-menu.md) (the second one honestly shows no token saving).
