# -*- coding: utf-8 -*-
"""把 dist/yeyuanflow-dir 组装成发给用户下载的 zip。

产物：dist/yeyuanflow-win64.zip
内含：yeyuanflow/yeyuanflow.exe + 使用说明.txt + LICENSE

为什么要两套：
- yeyuanflow.exe（单文件）双击最省事，但 PyInstaller 单文件要先解压到 %TEMP%；
  少数机器 %TEMP% 是 8.3 短名（如 C:\\Users\\ADMINI~1\\...）时会报
  "Could not create temporary directory!"，这时用 zip 版。
"""
import os
import shutil
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def _utf8_stdout():
    """Windows CI 的控制台是 cp1252，打印中文会 UnicodeEncodeError。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


DIST = os.path.join(ROOT, "dist")
SRC_DIR = os.path.join(DIST, "yeyuanflow-dir")
STAGE = os.path.join(ROOT, "build", "stage")
ZIP_PATH = os.path.join(DIST, "yeyuanflow-win64.zip")

USAGE = """烨媛筛流 — AI 中转站可信度检测（Windows 免安装版）

一、启动
  双击 yeyuanflow.exe。会弹一个黑色窗口显示：
      烨媛筛流 已启动： http://127.0.0.1:8899/
  浏览器通常会自动打开这个地址；没打开就手动复制进去。
  那个黑窗口关掉 = 停止服务。全程只在本机 127.0.0.1，不对外监听。

二、怎么用
  1) 中转站地址：填到 /v1 结尾，例如 https://gptzzz.ai/v1
  2) API KEY：你自己的 key。勾「记住」会存在 %USERPROFILE%\\.yeyuanflow\\config.json
  3) 被测模型：填一个 id，或点「拉取」从站点读清单
  4) 检测深度：先跑「快速筛查」（16 项，约 1-2 分钟，几厘钱）
  5) 点「开始检测」→ 结果、证据、报告、核验码都在右边这一页

三、数据去哪了
  - key 只存在本机两个地方：内存 + %USERPROFILE%\\.yeyuanflow\\config.json
  - 检测结果与报告存在 %USERPROFILE%\\.yeyuanflow\\reports\\
  - 除了你自己的中转站，本工具不向任何服务器发数据
  - 「上报并生成核验码」只是把报告算出一个指纹存本地，不上传

四、端口
  默认 8899。被占用会自动往后找 8900、8901……
  想指定：yeyuanflow.exe --port 9000
  不想自动开浏览器：yeyuanflow.exe --no-browser

五、Windows 提示「已保护你的电脑」
  这是没买代码签名证书的正常现象。点「更多信息」→「仍要运行」。
"""


def main():
    _utf8_stdout()
    exe = os.path.join(SRC_DIR, "yeyuanflow-dir.exe")
    if not os.path.isfile(exe):
        raise SystemExit("找不到 %s，先跑 build_exe.py（YF_BUILD_MODE=onedir）" % exe)

    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    pkg = os.path.join(STAGE, "yeyuanflow")
    shutil.copytree(SRC_DIR, pkg)
    os.replace(os.path.join(pkg, "yeyuanflow-dir.exe"), os.path.join(pkg, "yeyuanflow.exe"))

    with open(os.path.join(pkg, "使用说明.txt"), "w", encoding="utf-8", newline="\r\n") as f:
        f.write(USAGE)
    lic = os.path.join(ROOT, "LICENSE")
    if os.path.isfile(lic):
        shutil.copy2(lic, os.path.join(pkg, "LICENSE"))

    if os.path.isfile(ZIP_PATH):
        os.remove(ZIP_PATH)
    n = 0
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for base, _dirs, files in os.walk(STAGE):
            for fn in files:
                fp = os.path.join(base, fn)
                z.write(fp, os.path.relpath(fp, STAGE))
                n += 1
    print("wrote %s  %.2f MB  (%d files)" % (ZIP_PATH, os.path.getsize(ZIP_PATH) / 1048576.0, n))


if __name__ == "__main__":
    main()
