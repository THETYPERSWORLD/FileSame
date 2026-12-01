@echo off
rem FileSame build: PyInstaller onedir（文件夹形式）
rem 产物默认输出到工作区外，避免继承工作区的 Low 完整性标签（ISSUES.md I-002）
setlocal
cd /d "%~dp0"
set "DIST=%~1"
if "%DIST%"=="" set "DIST=E:\WorkData\DevRelease"
echo Building into "%DIST%\FileSame"
python -m PyInstaller --noconfirm --clean --distpath "%DIST%" filesame.spec
if errorlevel 1 (
    echo Build failed.
    exit /b 1
)
echo Built "%DIST%\FileSame\FileSame.exe"