<p align="center"><img src="docs/banner.svg" alt="HooImgEdit — 修改内容，保留设计" width="100%"></p>

<p align="center">
  <a href="https://render.com/deploy?repo=https://github.com/bakerstreethi/hooimgedit"><img src="https://render.com/images/deploy-to-render-button.svg" alt="Deploy to Render" height="34"></a>
  &nbsp;
  <img alt="License" src="https://img.shields.io/badge/license-AGPL--3.0-7950d1">
  <img alt="Python" src="https://img.shields.io/badge/python-3.10%2B-4b2fa0">
  <img alt="MCP" src="https://img.shields.io/badge/MCP-remote%20server-172135">
  <img alt="Status" src="https://img.shields.io/badge/status-experimental-e0a800">
</p>

<p align="center"><a href="README.md">English</a> · <b>中文</b> · <a href="docs/quickstart.md">各平台快速上手</a> · <a href="docs/prompts.md">可复制的提示词</a> · <a href="docs/guide.zh-CN.md">参考手册</a></p>

---

AI 生图做的海报很漂亮，但文字是烧进像素里的：改一个错字就得整张重新生成，设计还会走样。

**HooImgEdit 把一张做好的海报变成可编辑的页面。** 文字点一下就能打字，照片区域可以换图。你的 AI 只需要看一眼海报，其余全部是你自己服务器上的普通程序在做，之后的每次修改都不再消耗 AI token。

![工作原理](docs/flow.svg)

## 三分钟试用

1. **部署你自己的一份**（免费）：点上面的 **Deploy to Render** 按钮，用 GitHub 登录，确认蓝图，等构建完成。会得到形如 `https://hooimgedit-xxxx.onrender.com` 的地址。打开 `/healthz`，看到 `{"ok": true}` 就说明服务活着。
2. **接入你的 AI**：添加自定义 MCP 连接器，地址 `https://你的地址/mcp`（各平台步骤见下表）。
3. **发一张海报，并说**“用 HooImgEdit 让我能编辑这张海报”。打开它返回的链接，点一行文字，直接打字。

不想用 Render？任何能跑 Docker 镜像的地方都行：`docker build -t hooimgedit . && docker run -p 8080:8080 -v hoo:/data hooimgedit`。只想本机使用、不建服务，见[参考手册](docs/guide.zh-CN.md)。

## 接入你的 AI 平台

| 平台 | 在哪里添加 | 图片怎么交给编辑器 | 我们的测试状态 |
|---|---|---|---|
| **Claude**（网页、桌面、手机） | 设置 → 连接器 → 添加自定义连接器 → `https://你的地址/mcp` | 在 设置 → 功能 → 允许访问的网站 里加入你的域名，Claude 就能从沙箱直接上传；否则你在编辑器里再选一次同一张图 | 连接器能加载、工具能调用、编辑器能在浏览器打开；沙箱直传正在验证 |
| **ChatGPT** | 设置 → 应用/连接器 → 开发者模式 → 添加 MCP 服务器地址 | 聊天里的图片作为文件参数传入（`openai/fileParams`）。有反馈称手机 App 可能只传不完整的引用，此时退回“在编辑器里选图” | 按 OpenAI 文档实现，**我们还没测过** |
| **Gemini** | 设置 → 已连接的应用 → 添加自定义应用，填 MCP 地址（Google 目前标注仅英文、个人账号） | 退回“在编辑器里选图” | **我们还没测过** |
| **Claude Code、Codex、Cursor、Gemini CLI** | `claude mcp add --transport http hooimgedit https://你的地址/mcp`（其他客户端：在 MCP 设置里填同一个地址） | 助手有命令行，可以直接用 `curl` 把图传给服务 | 与 Claude 的流程一致，未单独测试 |

如果连接器表单没有请求头输入框，请在服务器设置 `HOOIMGEDIT_API_KEY`，并把 `https://你的地址/mcp/<你的密钥>` 作为地址。服务在连接时会返回一段简短的使用说明，所以没有“技能”功能的平台也知道怎么调用。仍然需要帮助的平台，可以粘贴 [docs/prompts.md](docs/prompts.md) 里的提示词。

## 编辑器里能做什么

- **点文字就打字。** 原来的颜色、字号、位置从像素中量出来，旧文字在后面被干净地抹掉。
- **点照片区域换图**，或把图片拖入、粘贴、从相册选进图片托盘。不规则、撕边、圆角形状都保留边缘。
- **一键替换整个背景**，文字和图位仍可编辑。
- **用圆形手柄移动和缩放**，可改字号、颜色、字体、行距，最后**导出 PNG**。
- **手机可用：** 单列布局、底部标签、触控手柄；界面支持中文和 English。
- **默认私密：** 文档保存在你自己的服务器上，图片不经过模型。

## 成本

助手只发一次很短的请求（坐标和当前文字），根据海报文字多少，大约几百到两千多 token，而不是每改一次就重新生成一张图。实测对比见 [docs/case-study-menu.md](docs/case-study-menu.md)。

## 坦白的局限

- **实验阶段（v0.1）。** 不承诺无损还原源文件。文字识别、抠图、字体匹配都是近似的，发布前请检查。
- **坐标由 AI 写。** 框画得粗，图层就粗；服务只检查格式，不检查准确度。
- **Render 免费实例闲置 15 分钟会休眠，重启后磁盘清空。** 编辑器链接和上传的图都会消失。想保留内容，请用付费实例或带持久磁盘的自有服务器。
- **还没有账号、配额和 OAuth。** 公开的实例务必设置 `HOOIMGEDIT_API_KEY`。
- **聊天内嵌显示**（MCP Apps）已实现，但并非所有客户端都会显示；链接始终可用。
- 内置视觉模型（让用户不经聊天平台、直接在编辑器里上传）是计划中的功能，尚未实现。

## 文档

| | |
|---|---|
| [各平台快速上手](docs/quickstart.md) | 分步接入、安装提示词 |
| [可复制的提示词](docs/prompts.md) | 给没有技能功能的聊天平台 |
| [托管服务](docs/hosted.md) | 接口、环境变量、安全规则 |
| [参考手册](docs/guide.zh-CN.md) | 命令行、本地编辑器、stdio MCP、清单字段 |
| [架构](docs/architecture.md) | 图层是怎么生成的 |
| [开源方案](docs/open-source-strategy.md) | 哪些开源、哪些保密、许可证选项 |
| [给 AI 助手的技能](skills/hooimgedit/SKILL.md) | 助手遵循的操作说明 |

## 开发

```bash
git clone https://github.com/bakerstreethi/hooimgedit.git && cd hooimgedit
python3 -m venv .venv && source .venv/bin/activate && pip install -e ".[cutout]"
python -m unittest discover tests      # 40+ 个测试
hooimgedit serve-remote --port 8080    # 在本机跑托管服务
```

## 许可证与归属

源代码：**AGPL-3.0**（见 [LICENSE](LICENSE) 和 [NOTICE.md](NOTICE.md)）：可自由使用、研究、修改和自建；如果把修改后的版本作为在线服务提供，必须公开你的修改。此前的版本是 MIT，对已获得的人仍然是 MIT。需要 AGPL 之外的用法可申请商业授权：请提 issue 联系。`examples/` 里的演示海报由本项目生成，已贡献到公共领域。依赖库保留各自的许可证。见[开源方案](docs/open-source-strategy.md)和 [TRADEMARK.md](TRADEMARK.md)。
