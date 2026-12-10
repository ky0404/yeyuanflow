# -*- coding: utf-8 -*-
"""桌面入口：双击 exe / python app.py → 起本地服务 → 自动开浏览器。

打包：python build_exe.py   （产物 dist/yeyuanflow.exe，单文件）
"""
import argparse
import os
import sys


def _bootstrap_path():
    """源码运行时把项目根塞进 sys.path；PyInstaller 下不需要。"""
    if getattr(sys, "frozen", False):
        return
    root = os.path.dirname(os.path.abspath(__file__))
    if root not in sys.path:
        sys.path.insert(0, root)


def main(argv=None):
    _bootstrap_path()
    ap = argparse.ArgumentParser(
        prog="yeyuanflow",
        description="烨媛筛流 — AI 中转站可信度检测（全程本机运行）",
    )
    ap.add_argument("--host", default="127.0.0.1", help="监听地址，默认 127.0.0.1（只对本机开放）")
    ap.add_argument("--port", type=int, default=8899, help="起始端口，默认 8899；被占用会自动往后找")
    ap.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    ap.add_argument("--strict-port", action="store_true", help="端口被占用就直接报错，不自动顺延")
    args = ap.parse_args(argv)

    from yeyuanflow import server

    try:
        server.serve(
            host=args.host,
            port=args.port,
            open_browser=not args.no_browser,
            strict_port=args.strict_port,
        )
    except RuntimeError as e:
        print("[启动失败] %s" % e, file=sys.stderr)
        print("换个端口再试：yeyuanflow.exe --port 9000", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
