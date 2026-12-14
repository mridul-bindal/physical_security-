param([switch]$BackendOnly, [switch]$Preview, [string]$Python)
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if (-not $Python) { $Python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe" }
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw "Python executable not found. Run .\setup.ps1 or pass an installed -Python executable path."
}
$Python = (Resolve-Path -LiteralPath $Python).Path

$frontend = $null
try {
    if (-not $BackendOnly) {
        $frontendRoot = Join-Path $PSScriptRoot "frontend"
        $vite = "node_modules\vite\bin\vite.js"
        if (-not (Test-Path -LiteralPath (Join-Path $frontendRoot $vite))) {
            throw "Frontend dependencies are missing. Run npm.cmd --prefix frontend ci."
        }
        if ($Preview -and -not (Test-Path -LiteralPath (Join-Path $frontendRoot "dist\index.html"))) {
            throw "Build the frontend with npm.cmd --prefix frontend run build first."
        }
        $node = (Get-Command node.exe -ErrorAction Stop).Source
        $viteArgs = @($vite)
        if ($Preview) { $viteArgs += "preview" }
        $frontend = Start-Process -FilePath $node -ArgumentList $viteArgs -WorkingDirectory $frontendRoot -WindowStyle Hidden -PassThru
        if ($frontend.WaitForExit(700)) {
            throw "Vite could not start. Check that port 5173 is available."
        }
        Write-Host "Dashboard: http://localhost:5173"
    }
    & $python -m backend.app
    exit $LASTEXITCODE
} finally {
    if ($frontend -and -not $frontend.HasExited) { Stop-Process -InputObject $frontend }
}
