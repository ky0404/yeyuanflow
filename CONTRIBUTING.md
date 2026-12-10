# 参与贡献

感谢你愿意让这个工具更准。下面是几条让 PR 能顺利合入的约定。

## 最重要的一条：先跑对照

新增或修改任何探针，必须先用仓库自带的 mock 做双向校准：

```bash
python mockrelay.py --port 8811          # 良性
python mockrelay.py --port 8812 --evil   # 恶意

python run_cli.py --base http://127.0.0.1:8811 --model gpt-6-sol --mode full --out out_benign
python run_cli.py --base http://127.0.0.1:8812 --model gpt-6-sol --mode full --out out_evil
```

- 良性对照必须 **0 critical**，总分 ≥ 95；
- 你的新探针必须在恶意对照里**有效命中**，在良性对照里**不误报**。

做不到这两点，说明探针的判据还不稳。把两份 `report.json` 贴进 PR 描述。

## 新增检查的写法

在 `yeyuanflow/checks.py` 里用装饰器注册（新领域探针也可以放到 `yeyuanflow/extra.py`）：

```python
@check("X1", "检查项名称", "identity", weight=1.2, slow=False)
def x1(ctx, r):
    resp = ctx.client.chat(ctx.model, [{"role": "user", "content": "..."}])
    if resp.error:
        r.status, r.score = "skip", 1.0      # 测不了就 skip，不要判 fail
        r.add(True, "端点不可用，跳过", brief(resp), severity="info")
        return r
    ...
    r.status = "pass" if r.score >= 0.85 else ("warn" if r.score >= 0.5 else "fail")
    return r
```

约定：

1. **权重按"越难伪造越高"**，范围 0.3–2.5。不要给"可能有问题"的软线索高权重。
2. **能 skip 就不要 fail**。对方没提供可测的东西（例如不返回签名），不是罪证。
3. **证据要留原文**。`r.add(..., evidence=...)` 里放截断后的原始响应，报告里会显示。
4. **不要为了让分数好看而调阈值**。判据要以"真站/假站的行为差异"为依据。
5. **一次请求能测完的，不要发两次**。被动的、可复用的观察优先（参考 `P1`）。

## 涉及真实站点的贡献

- 不要提交他人的 API key、cookie、余额截图。
- 提交实测样本时，去掉站点域名与账号信息，只保留响应字段与判定过程，放进 `docs/SAMPLES.md`。
- 不要提交"某站是骗子"这类结论。我们只记录可观测行为。

## 代码风格

- Python 3.9+，只用标准库（PR 引入第三方依赖会被拒，除非有极强理由）。
- 4 空格缩进，单行不超过 110 字符。
- 中文注释可以直接写，代码标识符用英文。
- 提交前跑：

```bash
python -m compileall -q yeyuanflow run_cli.py run_server.py mockrelay.py app.py build_exe.py tools
python tests/test_offline.py
```

## 提交信息

用 `类型: 简述` 的形式：

```
feat: 新增 X1 检查（识别 xx 行为）
fix: 修正 F6 在空 choices 时越界
docs: 补充 SCORING 的偏差说明
```

## 许可

你提交的代码将以 [Apache License 2.0](LICENSE) 授权。提交即表示你确认自己有权这样做，且同意项目在 [TRADEMARK.md](TRADEMARK.md) 的框架下使用你的贡献。
