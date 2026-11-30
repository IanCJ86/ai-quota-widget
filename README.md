# AI Quota Widget · AI 额度悬浮窗

**Windows AI 账户额度与余额悬浮监控工具。**

支持 Kimi Code、Codex、Antigravity（官方 `agy` CLI 桥接 + 全员重置监测）、GLM Coding Plan 和 DeepSeek 官方 API 余额；额外支持本机 DeepSeek Harness token 统计。

是否适用取决于你使用的**账户与计费服务**，不只是客户端名称。暂不支持所有 AI 软件的自动识别或逐客户端消耗统计。

## 我能用吗？

| 我用什么软件 | 买了什么套餐 / 服务 | 能看到什么 | 怎么连接 |
| --- | --- | --- | --- |
| Kimi Code；或使用同一 Kimi Code 账户的兼容客户端 | Kimi Code 套餐 | 5 小时、每周剩余额度与重置时间 | 本机登录 Kimi Code CLI，工具读取其登录凭据 |
| Codex 桌面端 / CLI | 可使用 Codex 的订阅账户 | 5 小时、每周额度；接口提供时显示自动额度余额及重置券、到期日 | 本机已有可识别的 Codex 登录及 app-server 运行时 |
| Google Antigravity CLI（`agy`） | Free / Plus / Pro / Ultra 订阅 | Gemini 池 5 小时与每周额度、可选第三方模型池（Claude/GPT）、AI 积分及官方全员重置监测 | 右键「Antigravity 设置 → 接入 agy CLI 状态桥接」使用官方文档化 `statusLine` 写入脱敏快照；全员重置监测免凭据可用 |
| Claude Code、OpenCode 等，实际接入 GLM Coding Plan | GLM Coding Plan | 套餐 5 小时、每周剩余额度 | 在设置中保存对应套餐 Key，选择国内 / 国际区域 |
| DeepSeek Harness、OpenCode 等，实际接入 DeepSeek 官方 API | DeepSeek 官方 API 按量账户 | 账户余额、今日支出估算 | 在设置中保存 DeepSeek 官方 API Key |
| 本机 DeepSeek Harness | 同上；本机统计是附加项 | 当天本机 Harness 的 token 用量 | 读取本机 Harness 会话日志 |

同一账户在多个客户端使用时，这里看的是**账户级额度或余额**，不是每个客户端分别用了多少。Claude 原生订阅、Kimi Work 积分、OpenAI API 余额及第三方中转账户目前没有专用适配。

![额度悬浮窗，暗夜流体 · 极简微窗默认形态，演示数据](docs/images/hero.png)

## 安装与开始使用

**Windows 10/11 x64，无需 Python、Node.js 或 Git。**

1. 打开[最新正式版下载页](https://github.com/IanCJ86/ai-quota-widget/releases/latest)，下载名称以 **`Setup.exe`** 结尾的安装包，双击即可安装。
2. 想用便携版？下载 **`windows-x64.zip`**，完整解压后打开 `quota-widget.exe`；也可用包内 `install.cmd` 安装。
3. 在中文“快速设置”中选择需要的账户。已有登录会尝试识别，Key 在本机填写，也可以稍后设置。

只需连接你用的服务，不必安装所有 CLI。已安装用户可右键“检查更新”，有新版时点“更新到…”；下载校验后自动切换，失败恢复旧版，个人配置保留。

安装失败？先看[排错说明](docs/cli-and-install.md)。普通用户选 `Setup.exe` 或 `windows-x64.zip`；`windows-source.zip` 供开发者使用，`quick-install.ps1` 是可选快装脚本。

想让 AI 帮你安装？复制这段：

> 请用中文帮我安装 https://github.com/IanCJ86/ai-quota-widget 最新正式 Release 的 windows-x64 成品包，校验同版 SHA256SUMS.txt 后执行包内 setup.ps1。不要装 Python 或修改源码。保留已有配置，打开软件即可；缺少 Key 由我在快速设置里填写，可以跳过。

<details>
<summary>一条 PowerShell 命令安装</summary>

```powershell
$installer = Join-Path $env:TEMP 'ai-quota-quick-install.ps1'; Invoke-WebRequest -UseBasicParsing 'https://github.com/IanCJ86/ai-quota-widget/releases/latest/download/quick-install.ps1' -OutFile $installer; powershell -NoProfile -ExecutionPolicy Bypass -File $installer
```

脚本下载正式成品包、核对 SHA256 后安装。下载速度取决于 GitHub 网络，不在电脑上重新搭建开发环境。

</details>

## 日常怎么用

- 悬浮显示，托盘也能看剩余额度；双击刷新，顶部一键切换 **形态布局 (`⊞`)** 与 **界面风格 (`◐`)**，右键调整账户、套餐显示名和续订日期。
- 自动定时查询；网络失败保留并标记旧数据，不把历史数字当作新结果。
- 默认跟随电脑网络，不修改系统代理。遇到“请设置代理地址”或连接失败，按[联网设置步骤](docs/cli-and-install.md#连接失败时怎么填)处理；账户、雷达和更新可分别设置。
- 右键浮窗或托盘，选择「检测出口 IP（ipwho.is）」查看这次请求的公网 IP、国家和估算州／地区（同时显示在浮窗底部与托盘图标悬停提示中）。查询遵循「网络设置」中的账户线路。默认手动查询，可在浮窗右键菜单开启每 15 分钟自动检测。ipwho.is 会看到该次查询的出口 IP，应用仅存内存展示，不保存查询结果或写入诊断。
- 点击 **✕** 隐藏到托盘，点击托盘图标恢复；真正退出请用右键菜单。
- DeepSeek 时段：绿色“梁圣”（普通时段）、红色“梁子”（翻倍高峰），显示距下次峰谷切换的时间。Codex 新发现的重置券张数红色保持 24 小时，24 小时内到期的日期也变红；不弹通知。
- 可选 Tibo雷达来自 [codex-reset.com](https://codex-reset.com)：显示有效预告/线索评分、失效及重置完成状态，不显示纯历史频率。评分是第三方判断，不是官方概率或你的个人到账通知。
- 可选 Antigravity 重置监测来自 [gemini-resets.com](https://gemini-resets.com)：仅展示已公告的官方全员/部分重置或发券记录及距今天数，不把历史平均间隔包装成预告；个人额度仅通过官方 `agy` CLI `statusLine` 文档化接口读取，不探测内部进程或浏览器 Cookie，也不支持消费级 `gemini.google.com` 网页额度。
- 卸载：先右键“退出”，再到 Windows“已安装的应用”卸载。默认保留配置和 Key；只有明确选择清除时才删除本工具的数据，不动其他 AI 软件。

**读数说明：** DeepSeek“今日估算”来自余额变化，不是官方账单，也不需要额外网页登录授权。当天已有采样时，关闭后再打开可补算余额下降；首次采样前、跨天及充值抵消的消费不能完整还原。`tok` 只统计本机 Harness。Codex 数据可能是本机快照，存在滞后。自动额度是账户额度余额，与重置券分开；仅在接口提供余额时显示。

## 三种形态 × 十套主题

点击顶部按钮 **`⊞`** 或右键 → **形态布局** 可在 **极简微窗（默认，`234px` 超小巧）**、**卡片驾驶舱（Bento）** 与 **横向贴边条（HUD）** 之间即时切换；点击 **`◐`** 或右键 → **界面风格** 可在 **4 套全新重构风格** 与 **6 套经典主题** 间切换，新安装默认 **暗夜流体 + 极简微窗**，升级保留原选择。

| 暗夜流体（默认） | 瑞士白瓷 | 黑金仪盘 | 极客终端 |
| --- | --- | --- | --- |
| [<img src="docs/images/obsidian.png" width="210" alt="暗夜流体">](docs/images/obsidian.png) | [<img src="docs/images/porcelain.png" width="210" alt="瑞士白瓷">](docs/images/porcelain.png) | [<img src="docs/images/amber.png" width="210" alt="黑金仪盘">](docs/images/amber.png) | [<img src="docs/images/terminal.png" width="210" alt="极客终端">](docs/images/terminal.png) |

保留全部 6 套经典主题（**月之暗面** / **月之亮面** / **蒸汽算力机** / **Token 加油站** / **电子墨水账本** / **毛玻璃**），同样原生适配三种形态布局。

![横向贴边条 HUD 形态，演示数据](docs/images/dock.png)

截图为真实界面配合演示数据，并非个人账单；所有主题均满足 WCAG AA ≥ 4.5:1 对比度要求，且不启用系统原生 Acrylic 或透色鼠标穿透。

## 数据与反馈

工具在本机运行，凭据仅用于对应服务认证；右键保存的 API Key 使用 Windows 账户加密。Kimi 登录续期可能更新本机凭据。雷达不接收账户凭据。

遇到问题，用右键 **“复制脱敏诊断”**，附操作步骤和截图[提交 Issue](https://github.com/IanCJ86/ai-quota-widget/issues)。不要上传 Key、个人配置、原始日志或缓存；截图中不想公开的余额也请遮盖。

[技术说明与排错](docs/cli-and-install.md) · [开发结构](docs/architecture.md) · [更新记录](CHANGELOG.md)

MIT · **临界思潮**（[@IanCJ86](https://github.com/IanCJ86)）。独立开源项目，与上述服务商无官方隶属关系。
