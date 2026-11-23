$ErrorActionPreference = 'Stop'
$runtimeRoot = Join-Path $env:LOCALAPPDATA 'ResumeTailor'
$portableOllama = Join-Path $runtimeRoot 'ollama/ollama.exe'

if (Test-Path -LiteralPath $portableOllama -PathType Leaf) {
    $ollama = $portableOllama
    $env:OLLAMA_MODELS = Join-Path $runtimeRoot 'ollama-models'
} else {
    $ollama = (Get-Command ollama -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source
    if (!$ollama) { throw 'Ollama is not installed. See the Ollama setup instructions in README.md.' }
}

$env:OLLAMA_HOST = '127.0.0.1:11434'
$env:OLLAMA_NO_CLOUD = '1'
& $ollama serve
exit $LASTEXITCODE
