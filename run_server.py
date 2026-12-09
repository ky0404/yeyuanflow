# -*- coding: utf-8 -*-
"""启动报告托管与核验服务：python run_server.py --port 8899 --token SECRET"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from yeyuanflow import serve

if __name__ == "__main__":
    raise SystemExit(serve.main())
