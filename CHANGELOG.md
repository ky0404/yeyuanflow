# 更新日志

格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，版本号遵循语义化版本。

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
