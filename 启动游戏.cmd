@echo off
setlocal
chcp 65001 >nul
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYDIR=build\venv\Scripts"
if not exist "%PYDIR%\python.exe" set "PYDIR=.venv\Scripts"
if not exist "%PYDIR%\python.exe" if defined CONDA_PREFIX set "PYDIR=%CONDA_PREFIX%"
if not exist "%PYDIR%\python.exe" goto missing
if not exist "%PYDIR%\pythonw.exe" goto missing
"%PYDIR%\python.exe" -c "import webview, api" || goto missing
start "" "%PYDIR%\pythonw.exe" "%CD%\main.py"
if errorlevel 1 goto failed
popd
exit /b 0

:missing
echo 未找到可用的游戏环境。请检查项目的 build\venv 或 .venv 中是否已安装 pywebview。
goto failed

:failed
echo 启动失败，请查看上方提示。如有崩溃记录，可查看 logs\crash.log。
pause
popd
exit /b 1
