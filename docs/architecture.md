# 模块边界与主题实现

## 当前模块分工

界面、设置、查询、统计与安装分工如下。v1.2.1 的拆分规模见 [更新记录](../CHANGELOG.md)，历史行数不作为当前代码规模。

| 模块 | 职责与边界 |
| --- | --- |
| quota_monitor.py | 程序入口、当前 provider 适配、App 协调、布局与渲染；仍需后续逐步拆分 |
| widget_settings.py | 套餐/续订/密钥设置，显式注入配置、保存函数和密钥操作；通过 App 触发重绘/可见性 |
| widget_dialogs.py | 只负责输入与提示；不持有网络、调度、凭据读写权限 |
| widget_tray.py | 托盘线程、图标与生命周期；原生回调只入队，不跨线程调用 Tk |
| widget_windows.py | 圆角、重绘、毛玻璃原生调用；不可用时按已有逻辑降级 |
| widget_style.py | 4 套新设计语言 + 6 套保留经典主题配色、形态常量、字体和菜单名称；不创建界面 |
| widget_canvas_ui.py | 纯 Pillow 2× 超采样高 DPI 多形态渲染器（极简微窗 / 卡片驾驶舱 / 横向贴边条）与命中热区计算；零网络、零后台定时器 |
| widget_themes.py | ThemePainter 组合对象：封装高 DPI 渲染缓存、命中交互与右键菜单配色；不查询、不新增定时器 |
| app_version.py | 应用版本与 UA 的唯一来源，不混用数据格式版本 |
| quota_state.py | GUI/CLI共用的配置校验、新旧状态、窗口过期与券期限计算，不创建界面 |
| quota_radar.py | 公开预告的评分、期限与完成状态；纯函数，不查询账户，不使用历史频率补分 |
| quota_antigravity.py | Antigravity 官方 `agy` CLI `statusLine` 脱敏快照解析与 `gemini-resets.com` 全员重置监测；纯标准库，不碰未公开内部 RPC 或浏览器 Cookie |
| quota_cli.py | 标准库无界面入口、脱敏诊断、一次性查询与 `--agy-statusline` 桥接写入；不启动GUI调度器 |
| quota_install.py | 安装、持久环境预检、清单哈希与失败回滚；PowerShell仅作入口 |
| widget_viewport.py | 工作区边界、滚动容器及DPI变化处理 |
| widget_onboarding.py | 中文快速设置、来源选择与首次使用引导 |
| monitor_runtime.py / harness_stats.py | 原有调度/进程/安全持久化，以及独立日志统计 |

安装清单 `runtime-files.txt` 由安装器与测试共同使用，新增运行模块必须进入清单。发布包也必须包含该清单全部文件。查询模式和 `--version` 不加载 Tk/PIL/pystray；没有新增轮询、动画或驻留进程。

仍存在的结构债：provider 适配和 App 渲染在主文件里，SettingsController 仍依赖 App 的几个明确回调。本次不把接口全部重写，也不声称已经彻底解耦。下一步可先将 provider 适配拆离入口，再提取无副作用的展示数据模型。

## 主题实现

共同底线：同一份数据和查询流程，主题不能改变金额/额度语义；数字和单位优先，错误/旧数据必须明确。采用静态素材缓存与数据变更重绘，不启用常驻蒸汽/齿轮动画。

- **毛玻璃**：新安装默认主题；使用主题配色与窗口半透明，不启用原生 Acrylic 或透明色穿透，避免部分 Windows 合成器下字色丢失与点击区域异常。

- **月之暗面**：石墨黑、月白数字、克制的品牌色。减少每行边框和透明叠字，面向日常常驻。
- **蒸汽算力机**：黄铜边框、黑色仪表盘、额度像压力表；金额仍为数字账本，token 像机械里程表。只做轻拟物，不用复杂动画或背景音。
- **Token 加油站**：额度是油量、余额是燃料预算；品牌像不同加油枪，保留明确名称与单位，不把 token 混成金钱。
- **电子墨水账本**：暖白底、墨黑数字、细线分区，适合长期工作和浅色桌面。

- **月之亮面**：纯白卡片、浅蓝灰背景、蓝色满月，和暖纸白墨水主题区分。

实现选择：沿用 Tk 与同一套卡片布局；Canvas 只绘制抬头装饰，蒸汽指针及油量条复用已有周数据。旧主题 ID 不改。ThemePainter 对主题/宽度/数值/新旧状态缓存，未改变不删建 Canvas 图形；无动画循环、额外网络请求和新依赖。用户透明度保持原设置，不因换皮肤擅自提高不透明度。

测试入口 `tests/render_themes.py OUTPUT_DIR [100|125|150|200]` 使用隔离桌面和固定假数据生成真实 Tk 截图，并检查抬头文字边界。默认不触碰真实账户、缓存或托盘。五套100%预览保存在 `docs/themes/`；高倍缩放及单元/安装测试结果见 PR。界面偏好仍待用户验收，截图通过不等于长期真实桌面稳定性证明。

AI-Agent: Codex

## v1.5 增量

- `quota_signals.py`：无 GUI、无网络的峰谷倒计时、重置券身份摘要与发现时间；观察状态与原 Codex 缓存一起原子保存。
- `quota_update.py`：后台获取正式 Release，校验下载及逐文件清单；独立 CLI 确认接管就绪后 GUI 才退出，成功安装并启动才清理带安装回执的旧版本。失败恢复旧快捷方式和程序，用户数据不迁移、不重写。
- `packaging/cli_entry.py` 与独立 PyInstaller Analysis：查询进程不携带/加载 Tk、Pillow、托盘代码。GUI 的离线依赖探测通过短暂 `--launch-check` 子进程完成，不显示窗口。
- `packaging/installer.iss`：中文按用户安装向导，复用 ZIP 中同一个 `setup.ps1` 校验/提交过程。不提权、不增加自启；普通用户不安装编译器。构建端 Inno 7.1.0 下载具有固定 SHA256 与 Authenticode 检查。

## v1.6 增量

- `harness_stats.py`缓存完整帧且完整JSONL行的压缩偏移及计数；追加时先验证跳过前缀的SHA256，再只解码新增帧。不是只抽样头尾；压缩字节仍须读取校验。跨帧行、无换行EOF、改写、截断与扫描并发变化保守处理，不发布部分成功。
- `CommandInbox`只向自己的隐藏消息窗口PostMessage；窗口WM_CLOSE协议是内部唤醒信号，不是主窗口关闭动作。Tk在主线程分发指令，兼容本机unthreaded Tcl；失败有1秒兜底，无额外常驻线程。卡片隐藏时不布局/检查DPI，恢复时先渲染最新数据。
- 安装器在HKCU登记共享根目录卸载脚本，Setup/ZIP/菜单更新使用同一实现。注册与根回执冲突会拒绝覆盖；更新失败恢复卸载元数据。卸载不递归删除安装根目录，只处理产品版本回执确认的目录；配置默认保留。`-NoRegistration`供便携/隔离安装，不写系统应用入口。

## v1.7 增量

- `quota_network.py`：标准库HTTPS传输、按账户/雷达/更新分组的本机连接设置、同源认证跳转、分段读取及安全错误分类；无新依赖、系统代理写入或端口探测。`widget_network.py`只负责本机设置对话框。
- 雷达保留信源更新时间和每个窗口的查询时间/缺失标记；GUI与CLI共享合并及新旧判断。v1.7.1改读codex-reset.com公开JSON接口；缓存按信源隔离，不用旧站数值比较新站涨跌。
- v1.7.2雷达改为信号生命周期：有效预告/线索、失效、待核验、完成、无预告。过期由本机时钟复核，明确空状态清除旧分数；升级废弃旧频率缓存，跨信号不比较涨跌，不新增轮询或依赖。
- 更新网络任务使用受Job Object管理的独立CLI进程，连DNS阻塞也能由父进程超时/取消终止。安装/回滚协议不变；进度仅在下载中产生，失败原因按检查/下载/校验分类。

## v1.8 增量

- `quota_antigravity.py`：标准库无界面模块，仅读取官方 `agy` CLI `statusLine` 桥接写入的本机脱敏快照，并独立接入 `gemini-resets.com/api/v1/status` 公开只读全员重置监测（不抓取未公开本地进程/浏览器 Cookie，不将历史平均间隔包装成预告）。
- `widget_canvas_ui.py` 与 `widget_themes.py`：以纯 Pillow 2× 超采样渲染取代旧三列 Tk Label 网格，原生支持 3 种物理形态（默认 `micro` 极简微窗、`bento` 卡片驾驶舱、`dock` 横向贴边条）× 10 套主题（默认 `obsidian` 暗夜流体 + `porcelain` / `amber` / `terminal` + 全部 6 套保留经典 Codex 主题），所有信号胶囊自动换行不截断，继续禁用原生 Acrylic 与鼠标穿透色键；headless CLI 与 `--query` 子进程保持零 Tk/PIL 依赖。

AI-Agent: Antigravity (Gemini)
