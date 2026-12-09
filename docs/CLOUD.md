# 云端核验服务

只托管报告、只核验指纹，**不在云端跑检测**。密钥永远留在检测方本机，这是本项目的硬边界。

## 为什么是这个形态

「在线检测」听起来方便，但你得把中转站的 key 交给一台别人的服务器——等于把被审计的对象请进审计现场。而报告托管没有这个问题：报告里本来就只有结论，没有 key。

核验服务解决的是一件事：**客户凭什么相信这份报告没被改过。**

## 防篡改原理

```
流水号 = YS-<发布日期>-<sha256(端点+模型+日期+总分+逐项状态)[0:8]>
```

1. 本地生成报告时算出编号，写进 `report.json` 与 HTML；
2. 上报时服务端**自己再算一遍**，与报告自带的编号比对，不一致直接 `409 fingerprint_mismatch` 拒收；
3. 客户拿到编号，可以调 `/api/verify/<编号>`，服务端返回 `intact: true/false`。

改动任何一条结论（哪怕只是把 `fail` 改成 `pass`），编号就变；改了内容又保留旧编号，服务端拒收。所以编号本身就是内容摘要。

## 启动

只读模式（不给任何人上报权限，只对外提供核验）：

```bash
python run_server.py --port 8899 --data ./data
```

可上报模式：

```bash
YSF_PUBLISH_TOKEN=$(openssl rand -hex 24) \
python run_server.py --port 8899 --data ./data
```

未设令牌时服务端进入**只读模式**，`POST /api/publish` 一律 `403`。这是刻意的默认值：宁可你手动开，也不要默认对外开口子。

## 接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/publish` | 上报 report.json，需 `Authorization: Bearer <token>` |
| GET | `/r/<流水号>` | 渲染报告页（含平铺水印与编号） |
| GET | `/api/verify/<流水号>` | 机器可读核验：`ok` / `intact` / `recomputed` / 结论摘要 |
| GET | `/api/report/<流水号>.json` | 原始 JSON，供第三方复算指纹 |
| GET | `/healthz` | 健康检查 |
| GET | `/` | 按编号查报告的首页 |

`POST /api/publish` 成功返回：

```json
{"ok": true, "id": "YS-20261210-D5B075B4",
 "url": "/r/YS-20261210-D5B075B4",
 "verify": "/api/verify/YS-20261210-D5B075B4"}
```

## 上传报告

CLI 跑完直接上报：

```bash
python run_cli.py --base https://api.example.com/v1 --key-env RELAY_KEY \
  --model gpt-6-sol --mode full --out out \
  --publish https://yeyuanflow.com --publish-token "$YSF_PUBLISH_TOKEN"
```

已有报告补传：

```bash
python -c "from yeyuanflow import publish; print(publish.report_file('out/report.json','https://yeyuanflow.com'))"
```

## 极限与限流

- 单份报告上限 **8MB**（`MAX_BODY`）；
- 单 IP 每分钟 10 次、每小时 60 次上报（`PUBLISH_PER_MINUTE` / `PUBLISH_PER_HOUR`），超了返回 `429`；
- 流水号必须匹配 `^YS-\d{8}-[0-9A-F]{8}$`，路径穿越（`../`）在正则处就被挡掉。

## 部署

### systemd

```ini
[Unit]
Description=YeyuanFlow report verification
After=network.target

[Service]
WorkingDirectory=/opt/yeyuanflow
Environment=YSF_PUBLISH_TOKEN=换成你的令牌
ExecStart=/usr/bin/python3 run_server.py --host 127.0.0.1 --port 8899 --data /var/lib/yeyuanflow/data --quiet
Restart=always
User=yeyuanflow
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/var/lib/yeyuanflow

[Install]
WantedBy=multi-user.target
```

### nginx

```nginx
server {
  server_name yeyuanflow.com;
  client_max_body_size 9m;

  location / {
    proxy_pass http://127.0.0.1:8899;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
  }
}
```

### Docker

```bash
docker build -t yeyuanflow .
docker run -d -p 8899:8899 -e YSF_PUBLISH_TOKEN=你的令牌 -v ysf-data:/app/data yeyuanflow
```

## 备份

存档就是 `data/reports/*.json`，一个文件一份报告，直接 `tar` 打包即可。文件名即流水号，丢了目录也能从编号反推。

## 计费怎么接

本服务不内置账号体系（避免为一个验证功能引入一堆依赖）。两种接法：

1. **按次给令牌**：每个客户一个 `YSF_PUBLISH_TOKEN` 子账号，你在网关上按令牌计数；
2. **前置网关**：`/api/publish` 前面挂一层带账号的网关，核验页 `/r/*` 保持公开。

第二种更省事：核验页必须公开（客户要能点开看），上报口才需要鉴权。
