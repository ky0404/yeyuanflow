# 检查项清单（62 项）

共 62 项。`slow=✓` 表示该项耗时较长（长上下文、并发、多轮采样）。
`quick` 是人工挑出的 16 项"能一票否决"的检查；`standard` = 全部非慢项 + quick 中被指定为必测的慢项（如 D1），因此 **quick ⊂ standard ⊂ full**。

## 连通与协议（connect，权重 10%）

| ID | 检查项 | 单权重 | slow | 模式 |
|---|---|---|---|---|
| A1 | 模型清单端点 | 1.0 |  | quick / standard / full |
| A2 | TLS 证书链 | 0.6 |  | standard / full |
| A3 | 网关指纹 | 0.5 |  | standard / full |
| A4 | 基础对话 | 1.0 |  | quick / standard / full |
| A5 | 响应 ID 形态 | 1.0 |  | quick / standard / full |
| A6 | 错误响应结构 | 0.6 |  | standard / full |
| A8 | 站点可达性 | 0.3 |  | standard / full |
| P1 | 被动响应审计 | 0.6 |  | standard / full |

## 身份与真伪（identity，权重 30%）

| ID | 检查项 | 单权重 | slow | 模式 |
|---|---|---|---|---|
| A7 | 假模型探测（号池指纹） | 2.0 |  | quick / standard / full |
| B1 | 模型名回显 | 1.2 |  | quick / standard / full |
| B2 | Tokenizer 指纹 | 1.5 |  | quick / standard / full |
| B3 | 能力指纹 | 1.0 |  | standard / full |
| B4 | 思考签名验真 | 1.5 |  | standard / full |
| B5 | 型号自述 | 0.4 |  | standard / full |
| B6 | 长上下文校验码读回 | 1.5 | ✓ | full |
| B7 | 清单规范性 | 1.0 |  | standard / full |
| B8 | 档位同后端判定 | 2.0 | ✓ | full |
| B9 | 上游族系指纹 | 1.5 | ✓ | full |
| S1 | 思考签名结构性 | 1.2 | ✓ | full |
| D9 | 知识截止自洽性 | 0.9 |  | standard / full |

## 掺水与注入（inject，权重 18%）

| ID | 检查项 | 单权重 | slow | 模式 |
|---|---|---|---|---|
| C1 | 隐藏注入体积 | 2.5 |  | quick / standard / full |
| C2 | 注入可替换性 | 2.0 |  | quick / standard / full |
| C3 | 注入稳定性 | 1.0 |  | standard / full |
| C4 | 提示词泄漏探针 | 1.5 | ✓ | full |
| C5 | system 计费诚实度 | 1.5 |  | standard / full |
| C6 | 输出污染扫描 | 1.0 |  | standard / full |
| C7 | 隐藏工具调用 | 1.5 |  | standard / full |
| C8 | 停止序列生效 | 1.0 |  | standard / full |

## 智力与降级（iq，权重 16%）

| ID | 检查项 | 单权重 | slow | 模式 |
|---|---|---|---|---|
| D1 | 标准智力题库（8 题） | 2.0 | ✓ | quick / standard / full |
| D2 | 高区分度难题（3 题） | 2.0 | ✓ | full |
| D3 | 推理 token 暴露 | 1.0 |  | standard / full |
| D4 | 推理强度阶梯 | 2.0 | ✓ | full |
| D5 | 长输出完整性 | 1.0 | ✓ | full |
| D6 | 拒答规范性 | 0.6 |  | standard / full |
| D7 | 多语言一致性 | 1.0 |  | standard / full |
| D8 | JSON Schema 严格模式 | 1.0 |  | standard / full |

## 参数与能力（params，权重 10%）

| ID | 检查项 | 单权重 | slow | 模式 |
|---|---|---|---|---|
| E1 | max_tokens 生效性 | 2.5 |  | quick / standard / full |
| E2 | 工具调用 | 2.5 |  | quick / standard / full |
| E3 | 工具结果续接 | 2.0 |  | standard / full |
| E4 | 流式结构 | 1.5 |  | quick / standard / full |
| E5 | 流式真实性 | 2.0 |  | standard / full |
| E6 | usage 准确性 | 1.5 |  | standard / full |
| E7 | 缓存支持 | 1.2 | ✓ | full |
| E8 | 上下文上限探测 | 1.0 | ✓ | full |
| E9 | 能力矩阵 | 1.0 | ✓ | full |

## 稳定性与性能（stability，权重 10%）

| ID | 检查项 | 单权重 | slow | 模式 |
|---|---|---|---|---|
| F1 | 顺序延迟与成功率 | 2.0 | ✓ | full |
| F2 | 失败率 | 1.5 |  | quick / standard / full |
| F3 | 并发承载 | 1.5 | ✓ | full |
| F4 | 输出吞吐 | 1.0 |  | standard / full |
| F5 | 首字节时间 | 1.0 |  | standard / full |
| F6 | 长输出连续性 | 1.0 | ✓ | full |

## 计费与价格（billing，权重 4%）

| ID | 检查项 | 单权重 | slow | 模式 |
|---|---|---|---|---|
| G1 | 计费端点开放度 | 1.0 |  | quick / standard / full |
| G2 | 实测单价（余额差法） | 2.5 | ✓ | full |
| G3 | 官方价对照 | 1.0 |  | standard / full |
| G4 | Token 注水检测 | 1.5 |  | standard / full |
| G5 | 价格表可查性 | 0.6 |  | standard / full |

## 隐私与安全（privacy，权重 2%）

| ID | 检查项 | 单权重 | slow | 模式 |
|---|---|---|---|---|
| H1 | 明文可见性（架构结论） | 1.0 |  | quick / standard / full |
| H2 | 密钥权限范围 | 1.0 |  | quick / standard / full |
| H3 | 错误信息泄露 | 1.2 |  | standard / full |
| H4 | CORS 策略 | 0.6 |  | standard / full |
| H5 | 限流行为 | 0.8 |  | standard / full |
| H6 | 留存声明线索 | 0.6 |  | standard / full |

## v1.1 新增的四项

| ID | 检查项 | 它回答什么问题 |
|---|---|---|
| S1 | 思考签名结构性 | 思考块末尾那段签名是逐次生成的密文，还是每次一样的固定串 |
| D9 | 知识截止自洽性 | 同一模型在中文与英文下说出的训练截止时间是否一致 |
| E9 | 能力矩阵 | 工具调用 / 严格 JSON / 视觉 / logprobs 四项，哪些真的可用 |
| P1 | 被动响应审计 | 不额外发请求，整场会话的响应头、ID 形态、usage 是否自洽 |
