# 更新日志

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循语义化版本。

## [2.4.3] - 2026-12-10

同一个端口不再允许两个实例抢。

### 修复

- **禁止多实例共占一个端口**：Windows 的 `SO_REUSEADDR` 允许两个进程绑同一个端口，
  双击两次就会各起一个，浏览器请求随机落到旧进程，表现成「界面一会儿新一会儿旧、
  按钮时灵时不灵」。现在关掉地址复用；第二个实例探测到端口上跑的是自己，直接把浏览器
  指向已有实例后退出，不再抢端口也不再开新窗口。

### 说明

- 配置与报告存在 `%USERPROFILE%\.yeyuanflow\`（写不进去时退到程序目录 `data\`），
  删程序不会连带删报告。

## [2.4.2] - 2026-12-10

数据目录写不进去时不再直接报错，自己换地方。

### 修复

- **数据目录自动降级**：启动时依次试 `%YEYUANFLOW_HOME%` → `%LOCALAPPDATA%\yeyuanflow` →
  `~/.yeyuanflow` → 程序同目录 `data/` → `%TEMP%\yeyuanflow`，用真实写文件验证而不是只看
  `makedirs` 是否成功。有些加固过的机器会拦住陌生 exe 往家目录写，以前会直接导致
  「存档失败：[Errno 13] Permission denied」，现在自动退到下一个可写目录，配置和存档都能落地。
- **存档失败的提示可操作**：真的一处都写不进去时，文案里带上目录路径，并说明两条出路
  （安全软件加信任 / 设 `YEYUANFLOW_HOME`），不再只甩一个 errno。
- `GET /api/health` 增加 `home` 字段，排障时一眼看到现在用的是哪个目录。

## [2.4.1] - 2026-12-10

修「复制按钮假装成功」，并补上端到端回归测试。

### 修复

- **复制流水号不再谎报成功**：原来 `navigator.clipboard.writeText()` 的 Promise 没人接，
  写失败也照样弹「已复制」，剪贴板里其实什么都没有。现在三级降级 —— 异步剪贴板 →
  `execCommand('copy')` 兜底 → 都不行就自动选中流水号并提示「按 Ctrl+C」，
  只有真的写进去才提示成功。
- **表单报错后焦点落到出错的字段**：原来只滚动，不聚焦，键盘用户不知道该改哪一格。
- **`[hidden]` 被 `display:flex` 压掉**：`.pill` 这类组件让 `hidden` 属性失效，
  导致「有新版本」胶囊、停止按钮等在该藏的时候藏不住。全局补 `[hidden]{display:none!important}`。
- **深色系统下选浅色不生效**：`@media (prefers-color-scheme: dark)` 的 `:root` 选择器
  会盖掉用户的显式选择，改成 `:root:not([data-theme])`。

### 新增

- `tests/e2e_ui.py`：53 条端到端断言（首屏/主题/表单校验/拉取模型/完整检测/复制三级降级/
  核验/报告/键盘/响应式/无障碍/离线），自带假上游 `tests/mock_upstream.py`，不花钱、可反复跑。
- `docs/TESTING.md`：上线前怎么验、验什么、哪几条是硬门槛。

## [2.4.0] - 2026-12-10

主题能选、更新能查、弹窗像正经软件。这一版只解决「用起来顺不顺手」。

### 新增

- **主题三档**：`跟随系统 / 浅色 / 深色`，右上角一键循环，选择存 `localStorage`，
  首屏前用内联脚本定好，深色系统下不再闪一帧白。系统切深浅时「跟随系统」会实时跟着变。
- **版本更新提示**：面板启动后问一次 `GET /api/update?current=<版本>`，服务端匿名读
  GitHub Releases（`api.github.com`，缓存 6 小时，断网/限流一律静默）。有新版本时右上角出现
  `↑ 新版本 x.y.z`，点开告诉你去哪下载、覆盖哪个文件、配置不会丢。**不会自己替换 exe**。
- 原生控件的 `color-scheme` 随主题走，深色下滚动条、输入框不再刺眼。

### 修复

- `[hidden]` 被组件里的 `display` 压掉：`.pill` / `.state` 这类设了 `display` 的元素，
  `hidden` 属性不生效，未发布的「有新版本」胶囊会一直挂在那儿。补 `[hidden]{display:none!important}`。
- 「怎么用」弹窗此前没有任何样式，用的是浏览器默认边框。补 `dialog.helpdlg` 全套：
  宽 560px 上限、圆角、阴影、模糊背景、`code` 内联码样式、按钮行。

## [2.3.1] - 2026-12-10

### 修复

- Windows CI 上打包失败：`build_exe.py` 末尾 `print` 中文触发
  `UnicodeEncodeError: 'charmap' codec can't encode characters in position 2-4`（控制台是 cp1252）。
  exe 本身已构建成功，倒在打印那一行。三个脚本统一 `_utf8_stdout()` 重设输出编码，构建日志改全 ASCII。

## [2.3.0] - 2026-12-10

从「命令行工具」变成「下载就能用的桌面产品」：一个 exe，一个页面。

### 新增

- **Windows 免安装版**：`dist/yeyuanflow.exe`（单文件，约 9 MB，自带 Python 运行时），
  双击 → 起本地服务 → 自动开浏览器。打包脚本 `build_exe.py`，CI 在打 tag 时自动出包并挂 Release
  （`.github/workflows/release.yml`）。
- **单页面板**：`web/{index.html,style.css,app.js}` 重写。左边填地址/key/模型/深度，
  右边同一页出总分、7 维条形、关键问题、62 项逐条明细、报告/JSON 下载、核验码与核验入口。
  三断点（1440 / 900 / 390）与深色模式适配。
- `POST /api/config`、`POST /api/publish`、`GET /api/verify` 三个端点；`GET /api/progress` 增加
  `live`（最近 24 条）、`by_category`、`percent`、`elapsed`，前端据此画实时进度。
- 本地存档与核验：跑完点「上报并生成核验码」把报告按内容算出指纹存 `%USERPROFILE%\.yeyuanflow\reports\<serial>.json`，
  任何人拿编号在页面「报告核验」里输入即可确认未被改动。离线可用，不依赖云端。
- 应用图标 `assets/icon.ico`（`tools/make_icon.py` 生成，无第三方素材）。
- `yeyuanflow-win64.zip`（目录版）：单文件版在 `%TEMP%` 为 8.3 短名的机器上会报
  `Could not create temporary directory!`，此包是退路。

### 变更

- 入口统一为 `app.py`（`--host/--port/--no-browser/--strict-port`）；`run_server.py` 保留做核验服务。
- 端口占用默认自动顺延 20 个，不再一上来就报错。
- 修 `Handler.version_string()` 里的中文版本号导致 `UnicodeEncodeError`（latin-1）——此前所有请求实际 500。
- 移除 `start.cmd`、`开始检测.cmd`、`启动核验服务.cmd`、`run_gui.py`：被 `app.py` + exe 取代。

## [2.2.0] - 2026-12-10

对外可卖版本：首页能挂价目和联系方式，不用改代码就能改价。

### 新增

- `shop.json` 驱动的联系块：首页渲染 `email` / `xianyu` / `wechat`；
  `plans` 为空时**整块不渲染**，页面上不出现任何价格（定价待定，不做预设）。
- `shop.example.json` 模板（plans 默认空），`shop.json` 加入 `.gitignore`。
- `docs/PRICING.md`：渠道取舍（邮箱/闲鱼/微信/手机号各自定位）、收款主体、交付凭证话术；不含任何定价建议。
- `开始检测.cmd`：一键跑 quick 检测并上报；首次运行交互式输入 key，存本机 `key.txt`（已 gitignore）。
  绕开 `python` 指向 Microsoft Store 占位程序（`WindowsApps\python.exe`，运行不输出、退出码 0）的问题，
  直接调用内置解释器绝对路径。
- `启动核验服务.cmd` 改为 GBK + CRLF（cmd.exe 按系统代码页解析，UTF-8 会让带括号的块整段解析失败）；
  `.gitattributes` 固定 `*.cmd`/`*.bat` 为 CRLF。

### 变更

- `--version` 输出 2.2.0。

## [2.1.0] - 2026-12-10

云端核验版本：报告可以从"本机 HTML"变成"别人能验证的短链"。

### 新增

- `yeyuanflow/serve.py`：报告托管与核验服务（`run_server.py` 启动）。`POST /api/publish` 收报告、
  `GET /r/<流水号>` 渲染带水印的报告页、`GET /api/verify/<流水号>` 返回机器可读核验结果、
  `GET /api/report/<流水号>.json` 供第三方复算指纹。
- **服务端重算指纹**：上报时用报告内容重新算一遍流水号，与报告自称的编号不符即 `409` 拒收，
  改内容再改编号也追不上。
- `yeyuanflow/publish.py` + `run_cli.py --publish / --publish-token`：跑完直接上报。
- 服务端限流（单 IP 每分钟 10 次、每小时 60 次）、单份 8MB 上限、流水号正则校验（挡路径穿越）。
- 未配 `YSF_PUBLISH_TOKEN` 时服务端进入**只读模式**，上报口 `403`。
- `tests/test_server.py` 10 项：上报/核验/水印/篡改拒收/错令牌/未知编号/路径穿越/只读模式。
- `Dockerfile` 与 `docs/CLOUD.md`（systemd、nginx、Docker、备份、计费接法）。
- `report.json` 增加 `serial` 与 `tool` 字段，报告文件自带编号与版本，便于离线复算。
- CI 增加 `server`（3.9/3.12）与 `publish-e2e`（含篡改必须被拒）两个 job。

### 变更

- `--version` 输出 2.1.0。

## [2.0.0] - 2026-12-10

改名与许可变更版本。

### 变更

- 项目更名为 **烨媛筛流（YeyuanFlow）**，包名 `relayscope` → `yeyuanflow`，CLI 与 zipapp 同名。
- 许可由 Apache-2.0 改为 **FSL-1.1-Apache-2.0**（Functional Source License）：源码开放、禁止竞争性商用，各版本发布满两年后自动转为 Apache-2.0。NOTICE 与 TRADEMARK.md 同步改写。
- `--version` 输出 2.0.0。

### 新增

- **报告流水号**：`YS-<日期>-<8位哈希>`，由端点、模型、日期、总分与逐项状态计算 sha256 得出；重算同一批结果得到同一个号，改动任一结论编号即变。
- **平铺水印**：SVG pattern 覆盖全页，含品牌名与流水号；打印成 PDF 时每页均带，截图外传可追溯。
- 报告页脚与元信息区显示流水号，便于客户核对报告真伪。

## [1.1.0] - 2026-12-10

开源发布版。

### 新增

- **三档运行模式** `--mode quick|standard|full`：16 / 47 / 62 项。`quick ⊂ standard ⊂ full`，被排除的项不计入评分分母。
- **S1 思考签名结构性**：检查思考块末尾的签名是逐次生成的密文还是固定串；两次相同请求返回同一签名即判致命。
- **D9 知识截止自洽性**：同一模型在中文与英文下说出的训练截止时间是否一致，不一致说明两次请求落到不同后端。
- **E9 能力矩阵**：工具调用 / 严格 JSON Schema / 视觉 / logprobs，四项能力一次测完，输出矩阵。
- **P1 被动响应审计**：不额外发请求，复用整场会话已收到的响应，核对 Server 头、响应 ID 形态、usage 完整性。
- **报告雷达图**：8 维度 SVG 雷达，纯内联，无外部依赖。
- `--key-env` 参数：从环境变量读 key，避免 key 落进 shell 历史。
- 离线测试 `tests/test_offline.py`（12 项，不联网）。
- GitHub Actions CI（3.9 / 3.11 / 3.12 + mock 端到端对照）。

### 修复

- **F6**：`choices` 为空数组时 `IndexError`，改为容错取文本（`_delta_text`）。
- 流式解析对 `data:` 行已返回 `str` 的实现做双兼容。

### 变更

- `standard` 模式的定义从"全部非慢项"改为"全部非慢项 + quick 里被指定为必测的慢项"，保证 quick 是其子集。
- 评分分母在维度内全部 skip 时记 n/a，不再按 0 计。

## [1.0.0] - 2026-12-09

首个可用版本。

- 56 项检查，8 个维度加权评分。
- 命令行 `run_cli.py` 与本地 Web UI `run_gui.py`。
- 单文件 HTML 报告（仪表盘 + 分项条形图 + 证据原文 + JSON 导出）。
- `mockrelay.py` 良性/恶意双模式对照服务器。
- PyInstaller 打包与 zipapp 单文件分发。
