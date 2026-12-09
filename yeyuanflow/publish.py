# -*- coding: utf-8 -*-
"""把本地报告上报到核验服务（纯标准库）。

    from yeyuanflow import publish
    r = publish.report_file("out/report.json", "https://yeyuanflow.com", token)
    print(r["url"])

服务端会重算流水号，与报告自带编号不一致时拒收（409），所以「传上去再改」
这条路走不通。
"""
import json
import os
import urllib.error
import urllib.request

UA = "YeyuanFlow-publish/2.1"


class PublishError(RuntimeError):
    pass


def report_bytes(raw, server, token, timeout=60):
    """raw 是 report.json 的字节内容。"""
    url = server.rstrip("/") + "/api/publish"
    req = urllib.request.Request(
        url, data=raw, method="POST",
        headers={"Content-Type": "application/json; charset=utf-8",
                 "Authorization": "Bearer " + (token or ""),
                 "User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as f:
            return json.loads(f.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body)
        except Exception:
            detail = {"raw": body[:300]}
        raise PublishError("上报失败 HTTP %s: %s" % (e.code, json.dumps(detail, ensure_ascii=False)))
    except urllib.error.URLError as e:
        raise PublishError("连不上 %s：%s" % (url, e.reason))


def report_file(path, server, token=None, timeout=60):
    token = token if token is not None else os.environ.get("YSF_PUBLISH_TOKEN", "")
    if not token:
        raise PublishError("缺少上报令牌（--publish-token 或环境变量 YSF_PUBLISH_TOKEN）")
    with open(path, "rb") as f:
        raw = f.read()
    return report_bytes(raw, server, token, timeout=timeout)
