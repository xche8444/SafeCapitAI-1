param(
    [ValidateSet("prod", "dev")]
    [string]$Mode = "prod",

    [string[]]$Services = @("db-init", "backend", "data", "frontend"),

    [switch]$NoFrontend,
    [switch]$PruneDangling,
    [switch]$PruneUnused
)

$ErrorActionPreference = "Stop"

$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

if ($NoFrontend) {
    $Services = $Services | Where-Object { $_ -ne "frontend" }
}

$composeArgs = @()
if ($Mode -eq "dev") {
    $composeArgs += @("-f", "docker-compose.dev.yml")
}

Write-Host "Rebuilding Docker services ($Mode): $($Services -join ', ')"
docker compose @composeArgs up -d --build @Services
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

if ($PruneDangling) {
    Write-Host "Pruning dangling images/build cache..."
    docker image prune -f | Out-Host
    docker builder prune -f | Out-Host
}

if ($PruneUnused) {
    Write-Host "Pruning all unused images..."
    docker image prune -a -f | Out-Host
    docker builder prune -a -f | Out-Host
}

Write-Host ""
docker compose @composeArgs ps
