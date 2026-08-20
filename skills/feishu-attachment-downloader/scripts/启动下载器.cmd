@echo off
chcp 65001 >nul
cd /d "%~dp0"

where pyw.exe >nul 2>nul
if %errorlevel%==0 (
    start "" pyw.exe "%~dp0feishu_attachment_downloader.pyw"
    exit /b 0
)

where pythonw.exe >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw.exe "%~dp0feishu_attachment_downloader.pyw"
    exit /b 0
)

echo.
echo 没有检测到 Python 3。
echo 请打开 https://www.python.org/downloads/ 安装 Python。
echo 安装时务必勾选 Add python.exe to PATH。
echo.
pause
