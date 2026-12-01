@echo off
rem FileSame 启动壳：不带 --cli 就用 pythonw 开窗口，避免黑框一闪。
cd /d "%~dp0"
if /i "%~1"=="--cli" goto cli
start "" pythonw "%~dp0main.py" %*
goto :eof

:cli
python "%~dp0main.py" %*
exit /b %errorlevel%
