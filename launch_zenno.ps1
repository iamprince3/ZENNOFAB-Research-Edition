param(
    [int]$Port = 8000,
    [switch]$Rebuild,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RepoRoot

$VersionFile = Join-Path $RepoRoot "zenno\version.py"
$AuthoritativeVersion = "unknown"
if (Test-Path $VersionFile) {
    $verMatch = Select-String -Path $VersionFile -Pattern 'ZENNO_VERSION\s*=\s*"([^"]+)"' | Select-Object -First 1
    if ($verMatch -and $verMatch.Matches.Count -gt 0) {
        $AuthoritativeVersion = $verMatch.Matches[0].Groups[1].Value
    }
}

$TargetUrl = "http://127.0.0.1:$Port"
$HealthUrl = "$TargetUrl/api/health"

function Test-ZennoHealth {
    param([string]$Url)
    try {
        $req = [System.Net.HttpWebRequest]::Create($Url)
        $req.Method = "GET"
        $req.Proxy = $null
        $req.Timeout = 1500
        $req.ReadWriteTimeout = 1500
        $resp = $req.GetResponse()
        try {
            $reader = New-Object System.IO.StreamReader($resp.GetResponseStream(), [System.Text.Encoding]::UTF8)
            $body = $reader.ReadToEnd()
            return $body | ConvertFrom-Json
        } finally {
            $resp.Close()
        }
    } catch {
        return $null
    }
}

# 1. Reuse already-running healthy ZENNOFAB instance instead of launching duplicates
$existing = Test-ZennoHealth -Url $HealthUrl
if ($null -ne $existing -and ($existing.product -eq "ZENNOFAB" -or $existing.product -eq "ZENNO")) {
    $ver = if ($existing.zenno_version) { $existing.zenno_version } elseif ($existing.version) { $existing.version } else { $AuthoritativeVersion }
    Write-Host "ZENNOFAB $ver is already running cleanly at $TargetUrl" -ForegroundColor Green
    if (-not $existing.frontend_built) {
        Write-Warning "Existing ZENNOFAB instance reports frontend bundle missing. Run with -Rebuild after stopping the running instance."
    }
    if (-not $NoBrowser) {
        Start-Process $TargetUrl
    }
    exit 0
}

# 2. Detect non-ZENNO port conflicts safely without killing unrelated processes
$listeners = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listeners) {
    Start-Sleep -Milliseconds 400
    $retryHealth = Test-ZennoHealth -Url $HealthUrl
    if ($null -ne $retryHealth -and ($retryHealth.product -eq "ZENNOFAB" -or $retryHealth.product -eq "ZENNO")) {
        $ver = if ($retryHealth.zenno_version) { $retryHealth.zenno_version } elseif ($retryHealth.version) { $retryHealth.version } else { $AuthoritativeVersion }
        Write-Host "ZENNOFAB $ver is already running cleanly at $TargetUrl" -ForegroundColor Green
        if (-not $NoBrowser) { Start-Process $TargetUrl }
        exit 0
    }
    $ownerPid = ($listeners | Select-Object -First 1).OwningProcess
    $ownerProc = Get-Process -Id $ownerPid -ErrorAction SilentlyContinue
    $ownerName = if ($ownerProc) { $ownerProc.ProcessName } else { "unknown process" }
    Write-Error "Port $Port is occupied by '$ownerName' (PID $ownerPid), which did not respond as ZENNO. Stop that process cleanly or launch on another port (e.g. .\launch_zenno.ps1 -Port 8010)."
    exit 1
}

# 3. Verify Python and production frontend bundle
$pythonCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pythonCmd) {
    Write-Error "Python interpreter not found on PATH. Activate your verified Python environment and retry."
    exit 1
}

$DistIndex = Join-Path $RepoRoot "frontend\dist\index.html"
$DistAudio = Join-Path $RepoRoot "frontend\dist\audio\zenno-intro-20s.wav"
if ($Rebuild -or -not (Test-Path $DistIndex) -or -not (Test-Path $DistAudio)) {
    Write-Host "Building ZENNO $AuthoritativeVersion offline frontend bundle..." -ForegroundColor Cyan
}

$argsList = @("-m", "zenno", "--host", "127.0.0.1", "--port", "$Port")
if ($Rebuild -or -not (Test-Path $DistIndex) -or -not (Test-Path $DistAudio)) {
    $argsList += "--rebuild"
}

Write-Host "Starting ZENNOFAB $AuthoritativeVersion Energy Engineering Decision Assurance Platform on $TargetUrl ..." -ForegroundColor Cyan
if (-not $NoBrowser) {
    Start-Job -ScriptBlock {
        param($u, $h)
        for ($i = 0; $i -lt 50; $i++) {
            Start-Sleep -Milliseconds 300
            try {
                $r = [System.Net.HttpWebRequest]::Create($h)
                $r.Proxy = $null
                $r.Timeout = 1000
                $res = $r.GetResponse()
                $res.Close()
                Start-Process $u
                break
            } catch {}
        }
    } -ArgumentList $TargetUrl, $HealthUrl | Out-Null
}

& python @argsList
exit $LASTEXITCODE
