# -*- coding: utf-8 -*-
"""Build a single-file distributable: dist/yeyuanflow.pyz"""
import os, shutil, zipapp, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
STAGE = os.path.join(ROOT, "build", "stage")
DIST = os.path.join(ROOT, "dist")

ENTRY = '''# -*- coding: utf-8 -*-
import sys
from yeyuanflow.__main__ import main
if __name__ == "__main__":
    main()
'''


def main():
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(STAGE)
    os.makedirs(DIST, exist_ok=True)
    shutil.copytree(os.path.join(ROOT, "yeyuanflow"), os.path.join(STAGE, "yeyuanflow"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    with open(os.path.join(STAGE, "__main__.py"), "w", encoding="utf-8") as f:
        f.write(ENTRY)
    out = os.path.join(DIST, "yeyuanflow.pyz")
    if os.path.exists(out):
        os.remove(out)
    zipapp.create_archive(STAGE, out, interpreter="/usr/bin/env python3")
    size = os.path.getsize(out)
    print("built %s (%.1f KB)" % (out, size / 1024.0))
    print("run: python dist/yeyuanflow.pyz")


if __name__ == "__main__":
    main()
