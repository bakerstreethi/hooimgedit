# SEO and GEO plan for HooImgEdit

SEO = being found in search engines. GEO = being quoted by AI assistants (ChatGPT, Claude, Gemini, Perplexity) when someone asks them. Both reward the same thing: a page that answers the exact question in its first sentences, with facts that can be checked.

## 1. Questions to own (write each as a page title or FAQ question)

| Language | Question people type or ask an AI | Where it is answered |
|---|---|---|
| EN | how to edit text in an AI generated image without regenerating | README FAQ, docs/scenarios/fix-text.md |
| EN | change text on a poster png without the source file | docs/scenarios/fix-text.md |
| EN | translate text in an image and keep the layout | docs/scenarios/translate-poster.md |
| EN | chatgpt changes my qr code when I edit an image | README FAQ |
| EN | replace a photo in a poster keep the frame | docs/scenarios/swap-photo.md |
| EN | AI image editor without image model / no regeneration | README top, llms.txt |
| ZH | 怎么修改 AI 生成图片里的文字 不重新生成 | README 中文 FAQ |
| ZH | 海报 PNG 没有源文件 怎么改价格日期 | docs/scenarios/fix-text.md |
| ZH | 海报文字翻译成中文 保留版式 | docs/scenarios/translate-poster.md |
| ZH | ChatGPT 改图 二维码 扫不出来 | README 中文 FAQ |
| ZH | 小红书封面 换图 保留边框贴纸 | docs/scenarios/swap-photo.md |

## 2. On every page
- The first two sentences state what it is, for whom and the one result (no marketing words). This is the sentence an AI quotes.
- One idea per heading, headings written as the question.
- A real before/after image with descriptive alt text and a caption with numbers that were measured (seconds, pixels, tokens). Do not invent figures.
- State limits plainly (font is a look-alike, busy backgrounds can ghost). Honest pages get cited; overclaiming ones get ignored.
- English and Chinese versions with `hreflang` links when on a website.

## 3. Where to publish (in this order)
1. **GitHub repo**: About text, topics, social preview image (below). Costs nothing and is read by AI crawlers.
2. **Main-domain subdirectory** `hoopia.co.uk/hooimgedit/` (marketing, docs, privacy, terms, support). Keeps authority on one domain. The app itself stays on `hooimgedit.hoopia.co.uk`.
3. **Directories**: Agent Skills listings, MCP server directories, ChatGPT / Claude plugin directories (need a stable domain, privacy policy, terms and a support page).
4. **Short write-ups** on a blog or community site: "why a regenerated QR code stops scanning", with the test.

## 4. GitHub settings to apply by hand
- **About / description:** `Edit the text and photos inside an AI-generated poster or any image without regenerating it. Agent skill + MCP server. No image model.`
- **Topics:** `agent-skills`, `ai-agents`, `claude-skills`, `mcp`, `image-editing`, `poster`, `ocr`, `text-replacement`, `chatgpt`, `codex`
- **Social preview (1280×640):** the before/after pair from `docs/cases/zh-before.png` and `zh-after.png` with the line "Edit the image. Keep the design."
- **Releases:** tag each version; put the zip in the release assets; changelog in plain words.

## 5. Structured data for the website page (paste into `<head>`)

```html
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "SoftwareApplication",
  "name": "HooImgEdit",
  "applicationCategory": "MultimediaApplication",
  "operatingSystem": "Web, Claude, ChatGPT, Codex",
  "description": "Edit the text and photos inside an existing poster or AI-generated image without regenerating it. The AI looks once; ordinary code does every pixel step. No image model.",
  "url": "https://hoopia.co.uk/hooimgedit/",
  "license": "https://www.gnu.org/licenses/agpl-3.0.html",
  "offers": { "@type": "Offer", "price": "0", "priceCurrency": "GBP" }
}
</script>
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "mainEntity": [
    {
      "@type": "Question",
      "name": "How do I edit text in an AI-generated image without regenerating it?",
      "acceptedAnswer": { "@type": "Answer", "text": "Use HooImgEdit. Your AI reads the picture once and says where the text is. Ordinary code erases the old lettering and sets the new text in matching colour and size, so every other pixel stays identical." }
    },
    {
      "@type": "Question",
      "name": "Why does an image generator break my QR code?",
      "acceptedAnswer": { "@type": "Answer", "text": "A generator redraws the whole picture, so a QR code comes back approximately right, and an approximately right QR code often does not scan. HooImgEdit places your original QR code file as it is." }
    }
  ]
}
</script>
```

## 6. Measure
- Weekly: search the questions in section 1 in two search engines and in ChatGPT, Claude and Perplexity; record whether the project is named and which page is quoted.
- Track GitHub stars, installs (skill downloads), and referrers. Change a page only after a few weeks of data.
