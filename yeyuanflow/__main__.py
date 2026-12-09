# -*- coding: utf-8 -*-
import argparse
from .server import serve


def main():
    ap = argparse.ArgumentParser(prog="yeyuanflow", description="本机中转站检测工具")
    ap.add_argument("--port", type=int, default=8899)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    serve(a.host, a.port, not a.no_browser)


if __name__ == "__main__":
    main()
