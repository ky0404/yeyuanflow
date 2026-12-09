@echo off
chcp 936 >nul
setlocal
cd /d "%~dp0"

set "PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" goto NOPY

if not defined BASE set "BASE=https://gptzzz.ai/v1"
if not defined MODEL set "MODEL=gpt-6-sol"

if not exist key.txt goto ASKKEY
set /p KEY=<key.txt
goto RUN

:ASKKEY
echo.
echo 第一次用：把中转站的 API key 粘进来（形如 sk-xxxx），回车。
echo 只存在本机 key.txt，不进 git，不上传。
echo.
set "KEY="
set /p KEY=
if not defined KEY goto ASKKEY
>key.txt <nul set /p "=%KEY%"
echo 已保存到 key.txt
echo.

:RUN
set "PTOK="
if exist token.txt set /p PTOK=<token.txt
echo 目标: %BASE%
echo 模型: %MODEL%
echo 模式: quick（16 项，约 1-3 分钟）
echo.
if defined PTOK goto RUNTOK
"%PY%" run_cli.py --base "%BASE%" --key "%KEY%" --model "%MODEL%" --mode quick --publish http://127.0.0.1:8899
goto DONE

:RUNTOK
"%PY%" run_cli.py --base "%BASE%" --key "%KEY%" --model "%MODEL%" --mode quick --publish http://127.0.0.1:8899 --publish-token "%PTOK%"
goto DONE

:DONE
echo.
echo 上面出现 "流水号 YS-..." 就复制它，去网页的查询框里查。
echo 完整报告在 out\ 目录里，浏览器直接打开。
echo.
pause
exit /b 0

:NOPY
echo.
echo 找不到内置 Python：
echo   %PY%
echo 请确认 DSH 装在这台机器上，或把 python 装好再加到 PATH。
echo.
pause
exit /b 1
