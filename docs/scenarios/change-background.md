# Change the background and keep the people (experimental) / 换背景、保留人物（实验功能）

**English** · [中文](#中文)

For stylised posters where OCR cannot read the lettering, or where the background must change but people and objects stay. The AI looks once and gives rough boxes for each subject and for the old lettering; code cuts the subjects out, puts them on the new scene, and sets the new title in the matched style.

```bash
python3 hoo.py recompose poster.jpg manifest.json -o poster-new.png
```

## Measured on a real job
Task: keep the people, replace the background with a Lofoten photo, change the title. The assistant writing its own image code: 11 requests, 16,943 output tokens. With `recompose`: 3 requests, 3,586 output tokens. First pass left old ground at a tree base and a stone wall between two people; a correction that was too large erased part of a person, so the first pass was kept. Details: [case-study-lofoten.md](../case-study-lofoten.md). The images are not published because they show real people.

## Good to know
- Experimental. Always compare with the original; the skill tells the AI to list what is left over.
- Boxes can be rough, but an `exclude` box must touch only the leftover, never a subject.
- Thin things like trees need `"mode": "color"`.

---

## 中文

适用于 OCR 读不出文字的风格化海报，或者背景要换而人物、物体要保留的情况。AI 看一遍，给出每个主体和旧文字的大致框；代码把主体抠出来放到新场景，并用匹配的样式写上新标题。

### 真实任务的数据
任务：保留人物，把背景换成罗弗敦照片，改标题。助手自己写图像代码：11 次请求、16,943 个输出 token；用 `recompose`：3 次请求、3,586 个输出 token。第一遍在树根留有旧地面、两人之间有一堵石墙；后来一次过大的修正擦掉了人物的一部分，所以保留第一遍。详见 [case-study-lofoten.md](../case-study-lofoten.md)。因为画面里有真人，图片未公开。

### 注意
- 实验功能，务必对照原图；技能会要求 AI 列出残留。
- 框可以粗，但 `exclude` 框只能碰到残留物，不能碰到主体。
- 树这类细长物体要用 `"mode": "color"`。
