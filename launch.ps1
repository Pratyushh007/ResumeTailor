param([switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
$appUrl = 'http://127.0.0.1:8501'
$appHealth = "$appUrl/_stcore/health"
$aiHealth = 'http://127.0.0.1:11434/api/version'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Set up the project environment using README.md first.' }

function Test-ServiceReady($url) {
    try {
        $reply = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
        if ($url -eq $aiHealth) { return [bool](($reply.Content | ConvertFrom-Json).version) }
        return ($reply.Content.Trim() -eq 'ok')
    } catch { return $false }
}

function Wait-ForService($url, $process) {
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        if (Test-ServiceReady $url) { return $true }
        if ($process.HasExited) { return $false }
        Start-Sleep -Milliseconds 350
    }
    return $false
}

$mutex = New-Object Threading.Mutex($false, 'Local\ResumeTailorLauncher')
$acquired = $false
try {
    try { $acquired = $mutex.WaitOne(45000) }
    catch [Threading.AbandonedMutexException] { $acquired = $true }
    if (!$acquired) { throw 'Another launch is still in progress.' }
    if (!(Test-ServiceReady $aiHealth)) {
        $scriptPath = Join-Path $PSScriptRoot 'start-ollama.ps1'
        $aiProcess = Start-Process powershell.exe -ArgumentList @('-NoProfile','-ExecutionPolicy','RemoteSigned','-File',('"' + $scriptPath + '"')) -WindowStyle Hidden -PassThru
        if (!(Wait-ForService $aiHealth $aiProcess)) { Write-Warning 'Ollama is unavailable. Keyword drafting is available.' }
    }
    if (Test-ServiceReady $appHealth) {
        $listener = Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8501 -State Listen
        $owner = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $listener.OwningProcess)
        if (!$owner.CommandLine -or $owner.CommandLine.IndexOf($python, [StringComparison]::OrdinalIgnoreCase) -lt 0 -or $owner.CommandLine -notmatch '\s-m\s+streamlit\s+run\s+app\.py(?:\s|$)') {
            throw 'Port 8501 is serving another application.'
        }
    } else {
        $appProcess = Start-Process -FilePath $python -WorkingDirectory $PSScriptRoot -ArgumentList @('-m','streamlit','run','app.py','--server.headless','true','--server.address','127.0.0.1','--server.port','8501') -WindowStyle Hidden -PassThru
        if (!(Wait-ForService $appHealth $appProcess)) { throw 'Resume Tailor could not start on port 8501.' }
    }
    if (!$NoBrowser) { Start-Process $appUrl }
    Write-Output "Resume Tailor is ready at $appUrl"
} finally {
    if ($acquired) { $mutex.ReleaseMutex() }
    $mutex.Dispose()
}
