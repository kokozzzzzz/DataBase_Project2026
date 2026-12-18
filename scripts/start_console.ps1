param([string]$Python = "python", [int]$Port = 18080)
$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath (Join-Path $projectRoot "frontend/dist/index.html"))) {
    throw "缺少前端构建文件。请先运行 pnpm --dir frontend install --frozen-lockfile 和 pnpm --dir frontend run build。"
}
& $Python -c "import fastapi, uvicorn"
if ($LASTEXITCODE -ne 0) { throw "当前Python缺少网页依赖，请先安装 requirements-web.txt。" }
try { $consoleHealth = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 2 } catch { $consoleHealth = $null }
if ($consoleHealth.status -eq "ok" -and $consoleHealth.mode -in @("read-only", "business-writes")) {
    Write-Host "工作台已经运行：http://127.0.0.1:$Port"
    return
}
Write-Host "打开 http://127.0.0.1:$Port ；按Ctrl+C停止。"
& $Python -m uvicorn app.web.main:app --host 127.0.0.1 --port $Port
