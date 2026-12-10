# 烨媛筛流 · AI 中转站可信度检测器

**一句话**：给一个 API 中转站（relay / proxy / 聚合网关）的地址和 key，烨媛筛流 用 62 个探针把它"体检"一遍，输出一份能截图给同事看的 HTML 报告 —— 判断它是不是真模型、有没有偷换降级、有没有藏系统提示词、参数是否被吞、计费是否对得上。

> 纯 Python 标准库，无第三方依赖；本地运行，key 不出本机；不写入远端、不上报任何数据。

![面板](docs/img/panel-result.png)

---

## 下载就能用（Windows）

去 [Releases](https://github.com/ky0404/yeyuanflow/releases/latest) 下 `yeyuanflow.exe`，双击。

1. 弹出黑窗口显示 `http://127.0.0.1:8899/`，浏览器自动打开
2. 填中转站地址（到 `/v1` 结尾，如 `https://gptzzz.ai/v1`）→ 填你的 key → 填模型 id
3. 点「开始检测」，等 1–2 分钟

结果、62 项逐条证据、HTML 报告、核验码 **全在同一个页面**，不用切命令行。

| 空态 | 出结果 | 核验码 | 手机 |
|---|---|---|---|
| ![空态](docs/img/panel-empty.png) | ![结果](docs/img/panel-result.png) | ![核验](docs/img/panel-verify.png) | ![移动](docs/img/panel-mobile.png) |

- key 只落两处：内存 + `%USERPROFILE%\.yeyuanflow\config.json`，不发给任何第三方
- 换端口：`yeyuanflow.exe --port 9000`；不开浏览器：`--no-browser`
- 单文件版报 `Could not create temporary directory!`（少数机器 `%TEMP%` 是 8.3 短名，或临时目录不可写）→ 下载 `yeyuanflow-win64.zip` 解压运行，不占用临时目录
- 提示「已保护你的电脑」→ 更多信息 → 仍要运行（未买代码签名证书的正常现象）

自己打包：`pip install pyinstaller pillow && python build_exe.py`（产物 `dist/yeyuanflow.exe`，约 9 MB）

---

## 为什么需要它

中转站便宜，但便宜的代价藏在你看不见的地方。以下都是可以用技术手段查出来的：

| 现象 | 客观表现 | 烨媛筛流 的探针 |
|---|---|---|
| 号池逆向（订阅账号转售） | 假模型名返回 `The 'X' model is not supported when using Codex with a ChatGPT account.` | A7 |
| 换模型降级 | 请求 `gpt-6.2-astra` 实际回 `gpt-6.1-terra` 的能力水平 | B8 / D4 |
| 偷加系统提示词 | `prompt_tokens` 里多出一笔与你输入无关的固定开销 | C1 / C2 / C5 |
| 参数被吞 | `max_tokens=16` 却返回 600+ token，且不报错 | E1 / C8 |
| 计费注水 | usage 与实际字符数严重不符 | E6 / G4 |
| 型号分层是营销 | 四个档位答案完全相同、延迟差几倍 | B8 |
| 假思考签名 | 两次相同请求返回同一段签名 | S1 |

这些结论**不需要**看它的源码，也不需要它配合。

---

## 特色

- **62 个探针 / 8 个维度**：连通性、身份一致性、注入、智力、参数、稳定性、计费、隐私。权重按"越难伪造越高"分配。
- **三档运行模式**：`quick` 16 项约 1 分钟、`standard` 47 项、`full` 62 项。被排除的项**不计入分母**，权重自动归一化，不会因为少跑几项就虚高或虚低。
- **被动审计（P1）**：不额外发一个请求，把整场会话里已经收到的响应捞回来做一致性核对 —— 零成本、零额外计费。
- **自带对照物**：仓库内含 `mockrelay.py`，能模拟"良性中转站"和"恶意中转站"两种行为。**先用它校准，再去测真站**，避免把工具自己的 bug 当成对方的罪证。
- **带流水号和水印的报告**：编号是报告内容的摘要（`YS-日期-8位`），改一个字编号就变，可以贴进合同附件。
- **可选中转成短链核验**：跑完直接上报到自建核验服务，客户凭编号在线核对报告是否被改过（见 [`docs/CLOUD.md`](docs/CLOUD.md)）。
- **零依赖**：只用标准库，Python 3.9+ 即可跑，不需要 pip install 任何东西。

---

## 从源码跑（进阶）

```bash
git clone https://github.com/ky0404/yeyuanflow.git
cd yeyuanflow

# 1) 先自测：确认工具本身是好的（不需要任何 key）
python mockrelay.py --port 8811            # 良性对照，另开一个终端
python run_cli.py --base http://127.0.0.1:8811 --model gpt-6-sol --mode quick --out out_mock

# 2) 再测真站
python run_cli.py --base https://your-relay.example/v1 --key sk-xxx --model gpt-6-sol --mode quick --out out_site
```

打开 `out_site/report.html` 即可。

图形界面（和 exe 是同一个东西，只是用 Python 起）：

```bash
python app.py                # 默认 http://127.0.0.1:8899，自动开浏览器
```

### 常用参数

| 参数 | 说明 |
|---|---|
| `--base` | 站点地址，含 `/v1`（如 `https://api.example.com/v1`） |
| `--key` | API key；留空则测匿名可见部分 |
| `--key-env` | 从环境变量读 key（如 `--key-env RELAY_KEY`），避免 key 进 shell 历史 |
| `--model` | 主测模型 id |
| `--tiers` | 逗号分隔的多个档位，用于 B8 档位同后端判定 |
| `--mode` | `quick` / `standard` / `full` |
| `--only` | 只跑指定项，如 `--only A7,E1,S1` |
| `--cats` | 只跑指定维度，如 `--cats identity,billing` |
| `--out` | 输出目录 |

---

## 三档模式

| 模式 | 项数 | 大致耗时 | 适合 |
|---|---|---|---|
| `quick` | 16 | ~1 分钟 | 第一次接触一个站，先看有没有硬伤 |
| `standard` | 47 | 3–6 分钟 | 决定要不要长期用 |
| `full` | 62 | 8–15 分钟 | 写报告、对比多个站、排查疑难 |

模式只是筛选器：`quick` 挑的是"能一票否决"的项（号池指纹、参数吞掉、假模型、隐藏注入），不是随机抽样。

---

## 评分怎么算

```
维度得分 = Σ(项得分 × 项权重) / Σ(项权重)        # 跳过(skip)的项不计入分母
总分     = Σ(维度得分 × 维度权重)
```

| 维度 | 权重 | 对应问题 |
|---|---|---|
| identity 身份一致性 | 30% | 它给你的到底是不是它说的那个模型 |
| inject 注入与污染 | 18% | 有没有在你和目标模型之间插一层 |
| iq 智力与推理 | 16% | 能力有没有被削 |
| params 参数契约 | 10% | 你传的参数还算不算数 |
| stability 稳定性 | 10% | 能不能稳定跑完一个任务 |
| connect 连通性 | 10% | 端点、TLS、网关、错误结构 |
| billing 计费 | 4% | 账对不对得上 |
| privacy 隐私 | 2% | 它暴露了什么、能看到什么 |

判定等级：`可信` ≥88 · `基本可信` 72–88 · `有疑点` 55–72 · `高风险` 有高危或 <55 · `不可信` 检出致命项。

> 评分是**启发式加权**，不是判决书。它回答"这次采样里有哪些可观测的异常"，不回答"这家公司是否可信"。单次结果有噪声，建议换时段复测 2–3 次。

---

## 报告长什么样

单文件 HTML，含：

- 综合得分仪表盘 + 判定等级
- 分项条形图 + 八维雷达图
- 每项检查的通过/可疑/失败、耗时、证据原文（截断的原始响应）
- 底部可下载完整 JSON，便于二次处理或做多站对比
- 页眉带**流水号**（`YS-20261210-640724D1`），整页铺淡色斜向水印

---

## 云端核验（可选）

报告默认只在你本机。如果要把结论拿给别人看（客户、同事、招标附件），别人凭什么信这份 HTML 没被改过？

```bash
# 服务端（自建，一个进程，无依赖）
YSF_PUBLISH_TOKEN=你的令牌 python run_server.py --port 8899 --data ./data

# 客户端：跑完顺手上报
python run_cli.py --base https://api.example.com/v1 --key-env RELAY_KEY \
  --model gpt-6-sol --mode full --out out \
  --publish https://yeyuanflow.com --publish-token "$YSF_PUBLISH_TOKEN"
```

拿到编号后，任何人都可以查：

```bash
curl https://yeyuanflow.com/api/verify/YS-20261210-D5B075B4
# {"ok":true,"intact":true,"overall":56.9,"verdict":"不可信","critical":3,...}
```

服务端收到报告后会**重算流水号**，与报告自称的编号不符就 `409` 拒收——所以"传上去再改"这条路走不通。核验页公开，上报口需要令牌，未配令牌时服务端自动进只读模式。

**核验服务不跑检测**。检测永远在你自己机器上，key 不出门。部署见 [`docs/CLOUD.md`](docs/CLOUD.md)。

本机起一个核验服务：`python run_server.py --port 8899`（首次运行自动生成上报令牌，存 `token.txt`，之后复用），关窗口就停。

---

## 免费与付费

本地检测永久免费、不限次数、62 项全开，报告带流水号与水印——**出付费版不会从这部分拿走任何一行**。

付费只买三件事：**替你跑、替你存、给你背书**。云端核验短链、永久存档与历史对比、团队共享与 API 配额、私有化部署支持。

不做「免费 3 次」这种限制。代码在用户机器上，任何次数限制一行就能绕过；做了只会显得可笑，还让人怀疑核心被阉过。限制天然落在服务端——那台机器是部署方在跑。

一句话：代码全给你，随便用；要我替你跑、替你存、给你背书，那个收费。

联系方式和可选的价目表见 [`docs/PRICING.md`](docs/PRICING.md)。把 `shop.example.json` 复制成 `shop.json`，填 `email` / `xianyu` / `wechat` 就会显示在首页；`plans` 留空则完全不显示价格（`shop.json` 不进 git）。

---

## 实测样本

见 [`docs/SAMPLES.md`](docs/SAMPLES.md)：一个真实中转站的完整检测记录（85.5 分 / 不可信 / 2 项致命），包含原始证据与解读。样本只描述可观测技术行为，不对站点经营做任何判断。

---

## 局限（先说清楚）

1. **只能测"行为"，测不了"意图"**。中转站要在架构上转发你的明文，这一点无法用检测消除；本工具能做的是判断"它有没有额外做手脚"。
2. **测不出计费倍率**。倍率改在计费层，API 侧不可见。唯一可靠办法是记录充值前余额 → 跑固定 token 量 → 再查余额自算单价（G2 已按此实现，但需要站点开放余额查询）。
3. **单次采样有噪声**。网络抖动会被误判为稳定性问题，建议复测。
4. **不适用于**：判断站点是否合法经营、是否会被封号、是否能长期存活。这些超出技术观测范围。

---

## 与同类项目的关系

本项目的设计受过若干公开的中转站检测思路启发，全部实现为本仓库独立编写，未复制任何第三方代码。详见 [`CREDITS.md`](CREDITS.md)。若你认为本项目侵犯了你的权利，请见 [`TRADEMARK.md`](TRADEMARK.md) 与 `SECURITY.md` 中的联系方式。

## 许可

[Functional Source License 1.1（FSL-1.1-Apache-2.0）](LICENSE) —— **源码开放，但不是 OSI 开源许可**。

| 你能做 | 你不能做 |
| --- | --- |
| 阅读、修改、自用、内部部署 | 把本项目做成替代品对外售卖（Competing Use） |
| 非商业教学、研究 | 用「烨媛筛流 / YeyuanFlow」命名你的分支或服务 |
| 附带保留 LICENSE 与 NOTICE 再分发 | 去掉版权声明后另行分发 |

每个版本发布满**两年后自动转为 Apache License 2.0**。想做竞争性商用，请先联系作者取得书面授权。商标政策见 [`TRADEMARK.md`](TRADEMARK.md)。

报告带**内容指纹流水号**（`YS-日期-8位哈希`）与平铺水印，改动任何一条结论编号即失效——交付给客户时可用编号核对真伪。

## 免责

本工具用于**检测你自己有权限使用的 API 端点**。请遵守目标站点的服务条款与当地法律。作者不对使用本工具产生的任何后果负责。
