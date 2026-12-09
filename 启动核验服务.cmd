@echo off
setlocal
chcp 936 >nul
title 烨媛筛流 - 报告核验服务
cd /d "%~dp0"

set "PY="
set "PYBIN=%USERPROFILE%\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"
if exist "%PYBIN%" set "PY=%PYBIN%"
if defined PY goto have_py
where python >nul 2>nul
if errorlevel 1 goto no_py
set "PY=python"

:have_py
if exist "token.txt" goto have_token
echo [初始化] 正在生成上报令牌...
"%PY%" -c "import secrets,pathlib;pathlib.Path('token.txt').write_text(secrets.token_hex(24))"
if not exist "token.txt" goto token_fail

:have_token
set /p TOK=<token.txt
set "YSF_PUBLISH_TOKEN=%TOK%"
echo ============================================================
echo   烨媛筛流 - 报告核验服务
echo.
echo   浏览器打开:  http://127.0.0.1:8899
echo   上报令牌:    %TOK%
echo   存档目录:    %~dp0data
echo.
echo   关掉这个窗口就是停服务，也可以按 Ctrl+C。
echo ============================================================
echo.
"%PY%" run_server.py --host 127.0.0.1 --port 8899 --data "%~dp0data" --token "%TOK%"
echo.
echo 服务已停止。
pause
exit /b 0

:no_py
echo.
echo [错误] 没找到 Python 3.9 以上版本。装上后再跑本文件。
echo.
pause
exit /b 1

:token_fail
echo.
echo [错误] 令牌生成失败，请检查 Python 是否可用。
echo.
pause
exit /b 1
