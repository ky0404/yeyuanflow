@echo off
chcp 936 >nul
setlocal
cd /d "%~dp0"

set "PY=%USERPROFILE%\.dsh\dsh-runtimes\dsh-next-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" goto NOPY

rem ============ 1. 目标站与模型（只问一次，存 config.txt）============
if not exist config.txt goto ASKCFG
for /f "usebackq tokens=1,2 delims=|" %%a in ("config.txt") do set "BASE=%%a" & set "MODEL=%%b"
if not defined BASE goto ASKCFG
if not defined MODEL goto ASKCFG
goto CFGOK

:ASKCFG
echo.
echo === 第一次用，先定两件事。以后想改：删掉 config.txt 重跑 ===
echo.
echo 1^) 检测哪个中转站？填 base URL，带 /v1 结尾。
echo    直接回车 = https://gptzzz.ai/v1  ^(只是演示默认值，不是固定值^)
echo.
set "BASE="
set /p BASE=
if not defined BASE set "BASE=https://gptzzz.ai/v1"
echo.
echo 2^) 用它的哪个模型？填模型 ID。
echo    直接回车 = gpt-6-sol
echo.
set "MODEL="
set /p MODEL=
if not defined MODEL set "MODEL=gpt-6-sol"
>config.txt echo %BASE%^|%MODEL%
echo.
echo 已存到 config.txt。想换站：删掉它重跑。
echo.

:CFGOK

rem ============ 2. API key（只问一次，存 key.txt）============
if exist key.txt goto HAVEKEY
echo === 把 %BASE% 的 API key 粘进来，回车。只存本机 key.txt，不上传 ===
echo.
set "KEY="
set /p KEY=
if not defined KEY goto HAVEKEY
>key.txt <nul set /p "=%KEY%"
echo 已保存。
echo.

:HAVEKEY
set /p KEY=<key.txt

rem ============ 3. 上报令牌（没有就生成）============
if exist token.txt goto HAVETOK
"%PY%" -c "import secrets,pathlib;pathlib.Path('token.txt').write_text(secrets.token_hex(24))"
:HAVETOK
set "PTOK="
set /p PTOK=<token.txt

rem ============ 4. 核验服务没起就拉起来 ============
"%PY%" -c "import socket,sys;s=socket.socket();s.settimeout(0.5);sys.exit(0 if s.connect_ex(('127.0.0.1',8899))==0 else 1)"
if errorlevel 1 goto STARTSRV
echo 核验服务已在 8899，直接复用。
goto RUN

:STARTSRV
echo 核验服务没在跑，另开一个窗口拉起来（那个窗口别关）。
start "烨媛筛流-核验服务" cmd /c call "启动核验服务.cmd"
ping -n 4 127.0.0.1 >nul

:RUN
echo.
echo 目标: %BASE%
echo 模型: %MODEL%
echo 模式: quick（16 项，1-3 分钟）
echo.
"%PY%" run_cli.py --base "%BASE%" --key "%KEY%" --model "%MODEL%" --mode quick --publish http://127.0.0.1:8899 --publish-token "%PTOK%"

if not exist "out\report.html" goto DONE
start "" "%~dp0out\report.html"

:DONE
echo.
echo 流水号在上面。复制它去 http://127.0.0.1:8899 查询框里查。
echo 换站/换模型：删掉 config.txt 重跑。
echo.
if "%YSF_NOPAUSE%"=="1" exit /b 0
pause
exit /b 0

:NOPY
echo.
echo 找不到内置 Python：%PY%
if "%YSF_NOPAUSE%"=="1" exit /b 1
pause
exit /b 1
