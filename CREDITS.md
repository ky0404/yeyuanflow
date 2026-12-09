# 致谢与来源声明

## 设计来源

RelayScope 的**全部代码为本仓库原创编写**。在设计阶段，我们公开阅读过若干同类工具与公开文档，用于确认"这个领域里哪些问题值得检测"。我们**只吸收了通用工程思想**，没有复制任何一行代码、函数名结构、注释或数据结构。

具体而言，以下两个思路来自公开讨论，属于通用工程模式，本仓库独立实现：

1. **检查分层：主动 / 被动**。一部分检查（协议规范、响应字段一致性）不需要额外发起请求，直接复用同一场会话中已收到的响应即可。本项目的实现见 `relayscope/extra.py` 中的 `P1`：`Client` 把每次请求的路径、状态、响应头、JSON 与耗时记入 `history`，`P1` 在最后统一核对。
2. **分档运行模式**（quick / standard / full），被排除的检查不计入评分分母，权重重新归一化。本项目的实现见 `relayscope/checks.py` 中的 `MODES` / `QUICK_SET` / `in_mode()`。

除此之外还有一点值得说明：我们刻意**没有**照搬"越难伪造权重越高"的具体权重表 —— 本项目的 8 个维度权重（`relayscope/core.py` 的 `CATEGORIES`）与 62 项检查的单项权重，是根据我们自己的实测数据（见 `docs/SAMPLES.md`）反复校准得出的，与任何第三方项目的数值无关。

## 参考的公开规范

- OpenAI Chat Completions / Responses API 的公开请求与响应字段约定
- Anthropic Messages API 的公开字段约定
- RFC 7230/7231（HTTP 语义）、RFC 8446（TLS 1.3）
- Apache License 2.0 文本取自 <https://www.apache.org/licenses/LICENSE-2.0.txt>

## 特别说明：与 veridrop 等项目的关系

本项目与 [veridrop](https://github.com/canarybyte/veridrop) 等公开的中转站检测项目**没有代码关系，也没有隶属、授权、背书关系**。veridrop 采用 AGPL-3.0 许可；本项目为避免许可传染，在实现阶段执行了 clean-room 纪律：只阅读其公开 README 与设计描述，不阅读其源代码实现，全部探针依据 API 报文格式独立编写。

如果你的项目被我们遗漏致谢，或你认为上述描述与事实不符，请开 issue，我们会核实后修正。

## 第三方商标

"OpenAI"、"ChatGPT"、"GPT"、"Anthropic"、"Claude"、"Gemini"、"DeepSeek" 等名称是其各自所有者的商标。本项目在检测逻辑中提及这些名称，仅用于**识别协议格式与模型标识**，不表示任何关联、赞助或背书。
