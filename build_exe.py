# -*- coding: utf-8 -*-
"""打包单文件 exe：python build_exe.py

产物：dist/yeyuanflow.exe（Windows，双击即用，自带 Python 运行时）
CI 与本地用的是同一份脚本，避免"CI 能打、本地不能打"的分叉。
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

def _utf8_stdout():
    """Windows CI 的控制台是 cp1252，打印中文会 UnicodeEncodeError。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass




def main():
    _utf8_stdout()
    os.chdir(ROOT)
    sep = ";" if os.name == "nt" else ":"
    icon = os.path.join(ROOT, "assets", "icon.ico")
    mode = os.environ.get("YF_BUILD_MODE", "onefile")
    out_name = "yeyuanflow" if mode == "onefile" else "yeyuanflow-dir"
    args = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onefile" if mode == "onefile" else "--onedir",
        "--name", out_name,
        "--add-data", os.path.join(ROOT, "yeyuanflow", "web") + sep + "yeyuanflow/web",
        "--distpath", "dist",
        "--workpath", "build",
        "--specpath", "build",
        "--hidden-import", "yeyuanflow.server",
        "--hidden-import", "yeyuanflow.checks",
        "--hidden-import", "yeyuanflow.extra",
        "--hidden-import", "yeyuanflow.report",
        "app.py",
    ]
    if os.path.isfile(icon):
        args[args.index("--distpath"):args.index("--distpath")] = ["--icon", icon]

    print(" ".join(args))
    rc = subprocess.call(args)
    if rc != 0:
        return rc

    exe = os.path.join(ROOT, "dist", out_name + (".exe" if mode == "onefile" else ""))
    if mode != "onefile":
        exe = os.path.join(ROOT, "dist", out_name, "yeyuanflow-dir.exe")
    if not os.path.isfile(exe):
        exe = os.path.join(ROOT, "dist", out_name)
    print("\nartifact: %s  %.2f MB" % (exe, os.path.getsize(exe) / 1048576.0))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
