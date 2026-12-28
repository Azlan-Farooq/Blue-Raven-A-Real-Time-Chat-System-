# Start a fresh, isolated local BlueRaven stack; never delete existing data.
[CmdletBinding()]
param([ValidateRange(1,65535)][int]$WebPort = 3000)
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    if (-not (Test-Path -LiteralPath '.env.integration')) {
        $keys = 'JWT_SECRET','GO_SERVICE_TOKEN','CURSOR_SECRET','GO_DB_PASSWORD'
        $lines = foreach ($key in $keys) {
            $bytes = New-Object byte[] 32
            $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
            try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }
            $hex = [BitConverter]::ToString($bytes).Replace('-','').ToLowerInvariant()
            "$key=$hex"
        }
        $lines += "WEB_PORT=$WebPort"
        $lines | Set-Content -Encoding ascii -LiteralPath '.env.integration'
    }
    $compose = @('compose','--env-file','.env.integration','-p','blueraven-integrated','-f','compose.integration.yaml')
    & docker @compose config --quiet
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose configuration failed.' }
    & docker @compose up -d --build --wait --wait-timeout 240
    if ($LASTEXITCODE -ne 0) { throw 'Startup failed. Check Docker Compose logs; your data has not been deleted.' }
    & docker @compose ps
    $portLine = Get-Content -LiteralPath '.env.integration' | Where-Object { $_ -match '^WEB_PORT=\d+$' } | Select-Object -Last 1
    $port = if ($portLine) { ($portLine -split '=',2)[1] } else { '3000' }
    Write-Host "Open http://127.0.0.1:$port"
} finally { Pop-Location }
