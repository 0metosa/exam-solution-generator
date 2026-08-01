$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $projectRoot

# Windows PowerShell commonly uses GBK. Force UTF-8 so startup messages that
# contain Chinese text or emoji cannot terminate Python with UnicodeEncodeError.
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"

Start-Process powershell.exe -WindowStyle Hidden -ArgumentList @(
    "-NoProfile",
    "-Command",
    "Start-Sleep -Seconds 2; Start-Process 'http://localhost:8000'"
)

python run_local.py

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "启动失败，错误代码：$LASTEXITCODE" -ForegroundColor Red
    Write-Host "请保留此窗口并查看上方错误信息。"
    Read-Host "按 Enter 键关闭窗口"
}
